# Fase 3: Reportería avanzada con Jaspersoft (25 %)

**Autor:** Juan Sebastián Segura · **Fecha:** 29-nov-2026

## Resumen

| Requisito | Respuesta | Evidencia |
|---|---|---|
| Plantilla JRXML "Indicadores de Costos de Operación Marítima" | JRXML **6.x** (XSD clásico), A4 horizontal, estilos reutilizables, banda sin datos | `reports/costos_operacion_maritima.jrxml` |
| Agrupar por `puerto_origen` y `estado_actual` | Grupos anidados `grp_puerto_origen` → `grp_estado` con `ORDER BY puerto_origen, estado_actual` | `evidencias/fase3_jrxml.txt` |
| `$V{TOTAL_COSTO}` y promedio de peso | `Sum(costo_usd)` y `Average(peso_kg)` con `resetType="Group"` en `grp_puerto_origen`; totales generales con variables propias | PDF real + verificador |
| `$P{EstadoFiltro}` | `java.util.Collection` con `$X{IN, estado_actual, EstadoFiltro}`; por defecto EN TRANSITO + ADUANA; input control multiselección en el servidor | `evidencias/fase3_validacion.txt` |
| Integración REST segura | Backend intermedio → `rest_v2/reports` (síncrono) o `rest_v2/reportExecutions` (asíncrono), con usuario de servicio y HTTPS | Sección 5, ADR-015 |

Para reproducirlo (Docker encendido, sin instalar Java ni Maven):

```powershell
python tareas.py db-up db-ddl
python tareas.py db-sql --archivo 05_vista_reporte.sql
python tareas.py jrxml                          # compila con JasperReports 6.21 y revisa requisitos
python tareas.py reporte-pdf                    # PDF real + verificación contra el CSV (BD v1.0.0, sin hotfix)
python tareas.py reporte-pdf --estados ADUANA   # prueba del filtro
```

El PDF queda en `entregables/reporte_costos_maritimos.pdf` (la última ejecución es la que queda en disco).

> **Versión de los datos.** Esta fase se validó sobre la BD de **v1.0.0** (sin redirección). Desde **v1.0.1** (hotfix de la Fase 4, `sql/06_hotfix_tumaco.sql`) la BD tiene OP-002 y OP-004 en TUMACO con +12 %, y el PDF versionado en `entregables/` es el de v1.0.1. Para reproducir cada versión: con hotfix, `python tareas.py db-sql --archivo 06_hotfix_tumaco.sql` y `python tareas.py reporte-pdf --hotfix`; sin hotfix, `python tareas.py db-sql --archivo 07_revertir_hotfix_tumaco.sql` y `python tareas.py reporte-pdf`. El verificador recibe `--hotfix` para saber qué valores esperar.

## 1. Fuente de datos: vista `vw_reporte_costos_maritimos`

`sql/05_vista_reporte.sql` une `operacion` con `puerto` (nombre del origen), `estado_operacion` (código en MAYÚSCULAS), `tipo_carga` y `transportista`. Expone exactamente las 9 columnas que usa el reporte: `puerto_origen, estado_actual, id_operacion, contenedor_num, tipo_carga, peso_kg, costo_usd, fecha_arribo, nombre_transportista`.

- Se puede re-ejecutar (`CREATE OR REPLACE VIEW`) y los alias coinciden con los `$F{}` del JRXML.
- `costo_usd` y `peso_kg` son `NUMERIC` → `java.math.BigDecimal` en Jasper (dinero exacto, nunca `Double`).
- Crea `rol_reporte_lectura` (sin login), que solo tiene `SELECT` sobre la vista: es el rol que usaría el data source del servidor.
- OP-2026-006 no aparece porque nunca entró a la capa curada (cuarentena de la Fase 2).
- **Supuesto (costura ETL → BD del reporte):** en esta prueba la BD se siembra con `sql/02_datos.sql`, cuyos valores son la salida curada de la ETL (5 operaciones, textos en MAYÚSCULAS, `NUMERIC(12,2)`), escritos como `INSERT … ON CONFLICT DO NOTHING` para que la demo sea reproducible sin AWS. No hay todavía un *loader* automático del Parquet a PostgreSQL. En producción sería un paso más del pipeline: `COPY` desde el Parquet curado (psycopg) a una tabla de *staging* y `MERGE` a `operacion`, o leer el Parquet directamente con Athena JDBC (ADR-012, opción 3). Así la regla de negocio tendría una sola fuente de verdad: la ETL.
- ¿Por qué una vista y no los JOIN dentro del JRXML, o Athena? Ver [ADR-012](../adr/012-fuente-reporte-vista-postgresql.md).

## 2. Diseño del reporte

### Maqueta del layout (A4 horizontal)

```text
+--------------------------------------------------------------------------------------------+
| TITLE   Indicadores de Costos de Operación Marítima                                        |
|         Roldán Logistics · Costo y peso por puerto de origen y estado de la operación      |
|         Filtro aplicado (estado): EN TRANSITO, ADUANA        Fecha de generación: dd/MM/yyyy HH:mm |
+--------------------------------------------------------------------------------------------+
| COLUMN HEADER  Operación | Contenedor | Tipo de carga | Fecha arribo | Transportista | Peso (kg) | Costo (USD) |
+--------------------------------------------------------------------------------------------+
| grp_puerto_origen HEADER   Puerto de origen: HOUSTON                        1 operación (*) |
|   grp_estado HEADER          Estado: ADUANA                                                 |
|     DETAIL                   OP-2026-003 | CMAU4567890 | PELIGROSO (QUIMICOS) | ... | 12,000.75 kg | USD 3,400.00 |
|   grp_estado FOOTER          Subtotal ADUANA (1)      Promedio peso / Costo: 12,000.75 kg   USD 3,400.00 |
| grp_puerto_origen FOOTER   Total puerto HOUSTON  Promedio peso / Total costo: $V{PROMEDIO_PESO}  $V{TOTAL_COSTO} |
|  ... (MANZANILLO, SHANGHAI) ...                                                            |
+--------------------------------------------------------------------------------------------+
| SUMMARY   Total general (3 operaciones)    Promedio peso / Total costo: 16,566.92 kg  USD 7,390.00 |
+--------------------------------------------------------------------------------------------+
| PAGE FOOTER   Indicadores ... · Fuente: vw_reporte_costos_maritimos        Página 1 de 1   |
+--------------------------------------------------------------------------------------------+
| NO DATA   (sustituye todo si no hay filas) título + filtro + "No hay operaciones que cumplan el filtro" |
(*) evaluationTime="Group": el conteo se pinta cuando el grupo termina.
```

### Decisiones del JRXML

| Elemento | Cómo está | Por qué |
|---|---|---|
| Consulta | `SELECT … FROM vw_reporte_costos_maritimos WHERE $X{IN, estado_actual, EstadoFiltro} ORDER BY puerto_origen, estado_actual, id_operacion` | Los grupos son **cortes de control**: Jasper abre un grupo nuevo cada vez que cambia la expresión. Sin `ORDER BY`, un puerto aparecería varias veces |
| Grupos | `grp_puerto_origen` (`$F{puerto_origen}`) y, dentro, `grp_estado` (`$F{estado_actual}`), ambos con encabezado y pie, y `keepTogether`. El de puerto repite su encabezado en cada página | Responde a "agrupar visualmente por puerto y estado" |
| `$V{TOTAL_COSTO}` | `BigDecimal`, `calculation="Sum"` de `$F{costo_usd}`, `resetType="Group" resetGroup="grp_puerto_origen"` | `resetType` define **cuándo vuelve a cero**. Con `Report` acumularía de un puerto al siguiente |
| `$V{PROMEDIO_PESO}` | `Average` de `$F{peso_kg}`, mismo reinicio | Promedio por puerto |
| Subtotales por estado | `TOTAL_COSTO_ESTADO`, `PROMEDIO_PESO_ESTADO`, `CANT_OPERACIONES_ESTADO` (reinicio en `grp_estado`) | Lectura gerencial dentro de cada puerto |
| Totales generales | `TOTAL_COSTO_GENERAL` y `PROMEDIO_PESO_GENERAL` con reinicio por reporte, en el *summary* | Una variable por grupo en el *summary* solo muestra el último puerto. El promedio general se calcula sobre **todas las filas**, no como promedio de promedios |
| `evaluationTime` | Conteo de operaciones en el **encabezado** del puerto con `evaluationTime="Group"`. "Página X de **Y**" con `evaluationTime="Report"` | `evaluationTime` define **cuándo se pinta** el campo. En un encabezado, el valor aún no está completo |
| Formatos | Moneda `'USD '#,##0.00`, peso `#,##0.00 kg`, fechas `dd/MM/yyyy`. La fecha de generación usa la zona del servidor (`REPORT_TIME_ZONE`; en la demo, `TZ=America/Bogota` en el contenedor) | Dos decimales, separador de miles, unidad visible. Se descartó `¤` (símbolo según `REPORT_LOCALE`): en un servidor con locale es_CO imprimiría "$", que en Colombia es el peso, ambiguo para un reporte en dólares |
| Estilos | `Base` (por defecto), `Titulo`, `Subtitulo`, `EncabezadoColumna`, `GrupoPuerto`, `GrupoEstado`, `Detalle` (filas alternas con `conditionalStyle`), `Subtotal`, `TotalPuerto`, `TotalGeneral`, `Nota` | Cambiar la identidad visual en un solo lugar |
| Filtro visible | El subtítulo imprime los estados recibidos | El PDF exportado deja constancia del filtro con que se generó |
| Sin datos | `whenNoDataType="NoDataSection"` + banda `noData` | Un PDF vacío confunde; este explica que el filtro no devolvió filas (probado: `evidencias/fase3_nodata.txt`) |

Formato **6.x** (XSD clásico), no el formato 7 (`<element kind=…>`): ver [ADR-014](../adr/014-formato-jrxml-6x.md) y la sección 6.

## 3. Parámetro `$P{EstadoFiltro}` e input control

```xml
<parameter name="EstadoFiltro" class="java.util.Collection" nestedType="java.lang.String" isForPrompting="true">
    <defaultValueExpression><![CDATA[java.util.Arrays.asList("EN TRANSITO", "ADUANA")]]></defaultValueExpression>
</parameter>
```

- `$X{IN, estado_actual, EstadoFiltro}` genera `estado_actual IN (?, ?)` con parámetros enlazados. No hay `$P!{}` (sustitución literal, que abriría la puerta a la inyección SQL). Así se permite elegir **uno o los dos** estados ([ADR-013](../adr/013-parametro-estadofiltro-collection.md)).
- **El desplegable no vive en el JRXML.** En JasperReports Server se crea, dentro de la *Report Unit* `/reports/logistica/costos_operacion_maritima`, un **input control** con ID `EstadoFiltro` (debe coincidir con el nombre del parámetro), con estas características:
  - tipo *Multi-select List of Values*;
  - lista de valores `EN TRANSITO` y `ADUANA` (etiqueta = valor, sin tildes, igual que en la BD);
  - **obligatorio** (*Mandatory*), visible, con ambos marcados por defecto.
- Hay un riesgo conocido: con una colección vacía o nula, `$X{IN}` **no filtra** y devuelve todos los estados. Se cubre en tres capas: el valor por defecto del JRXML, el control obligatorio en el servidor y la lista blanca en el backend (sección 5).
- Publicación: desde Jaspersoft Studio (*Repository Explorer → Publish*) o por REST (`PUT /jasperserver/rest_v2/resources/reports/logistica/costos_operacion_maritima` con el JRXML, la referencia al data source y el input control).

## 4. Validación (tres capas, independientes de quien escribió el JRXML)

Valores esperados, **calculados a mano desde el CSV** (sin OP-2026-006, que está en cuarentena):

| Filtro | Puerto | Operaciones | TOTAL_COSTO | Promedio peso |
|---|---|---|---|---|
| EN TRANSITO + ADUANA | HOUSTON | OP-003 (ADUANA) | 3,400.00 | 12,000.75 |
| | MANZANILLO | OP-005 (EN TRANSITO) | 1,890.00 | 19,500.00 |
| | SHANGHAI | OP-002 (EN TRANSITO) | 2,100.00 | 18,200.00 |
| | **Total general** | 3 | **7,390.00** | (12,000.75 + 19,500 + 18,200) / 3 = **16,566.92** |
| Solo ADUANA | HOUSTON | OP-003 | 3,400.00 | 12,000.75 |
| **Con hotfix (v1.0.1)**, EN TRANSITO + ADUANA | SHANGHAI | OP-002 (EN TRANSITO), redirigida a TUMACO | **2,352.00** (2,100.00 × 1.12) | 18,200.00 |
| | **Total general** | 3 | **7,642.00** | 16,566.92 (el peso no cambia) |

ROTTERDAM no aparece porque sus operaciones están ENTREGADO y RETRASADO. OP-004 (ROTTERDAM, RETRASADO) también se redirige en v1.0.1 (1,650.00 → 1,848.00), pero el filtro por defecto no la incluye; el control con los 4 estados está en `evidencias/fase4_reporte_hotfix.txt` (ROTTERDAM = 3,348.00). Las tablas de arriba son las de **v1.0.0** (sin hotfix), que es el estado en que se validó esta fase.

| Capa | Comando | Resultado real |
|---|---|---|
| 1. Estructura y requisitos (JasperReports 6.21.3) | `python tareas.py jrxml` | `Resumen: 0 falla(s), 0 aviso(s)` (`evidencias/fase3_jrxml.txt`) |
| 2. Números (`scripts/verificar_reporte.py` recalcula desde el CSV y revisa el texto del PDF bloque por bloque) | `python tareas.py reporte-pdf` y `--estados ADUANA` | `Resultado: CORRECTO` en ambos (`evidencias/fase3_validacion.txt`). Los valores impresos coinciden con la tabla de arriba |
| 2a. Verificador aislado | `python tareas.py verificar-reporte` | `Resultado: CORRECTO` (`evidencias/fase3_verificar.txt`) |
| 2b. Sin datos | `python tareas.py reporte-pdf --estados DESCONOCIDO` | Se imprime la banda `noData`, `Resultado: CORRECTO` (`evidencias/fase3_nodata.txt`) |
| 3. Revisión manual del PDF | Lista de chequeo de `docs/guia_validacion_jasper.md` §5 | **8/8 en verde** sobre el PDF versionado (v1.0.1, generado el 29-nov a las 18:29 hora de Bogotá): título, fecha y filtro visibles; cada puerto una sola vez; estados agrupados; total y promedio por puerto coherentes; montos `USD #,##0.00` y peso en kg; sin `null` ni texto cortado; "Página 1 de 1"; con `--estados ADUANA` solo sale HOUSTON (`evidencias/fase3_validacion.txt`) |

Las capas 1 y 2 se ejecutaron sobre la BD de v1.0.0, sin `--hotfix`. Después del hotfix de la Fase 4 se repitió la capa 2 con `python tareas.py reporte-pdf --hotfix` (SHANGHAI = 2,352.00, `Resultado: CORRECTO`, `evidencias/fase4_reporte_hotfix.txt`); ese es el PDF versionado.

## 5. Integración segura con la REST API de JasperReports Server

### Arquitectura

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuario (navegador)
    participant A as Backend de la app (API propia)
    participant S as Gestor de secretos
    participant J as JasperReports Server (red privada)
    participant DB as PostgreSQL (vista, solo lectura)
    U->>A: GET /api/reportes/costos-maritimos?estado=ADUANA (sesión OIDC/JWT)
    A->>A: Autoriza al usuario y valida estado contra la lista blanca
    A->>A: Busca en caché (reporte + filtro ordenado)
    A->>S: Lee credencial del usuario de servicio (al iniciar, con rotación)
    A->>J: HTTPS GET /jasperserver/rest_v2/reports/reports/logistica/costos_operacion_maritima.pdf?EstadoFiltro=ADUANA
    J->>DB: SELECT ... WHERE estado_actual IN (?) ORDER BY puerto_origen, estado_actual
    DB-->>J: filas
    J-->>A: 200 application/pdf
    A->>A: Auditoría (usuario, filtro, duración, tamaño) y guarda en caché
    A-->>U: PDF (Content-Disposition attachment, Cache-Control private)
```

| Aspecto | Decisión |
|---|---|
| **Nunca credenciales en el navegador** | El navegador solo habla con el backend propio. JasperReports Server queda en una red privada (security group o firewall) y solo acepta conexiones del backend |
| **Usuario de servicio** | Usuario dedicado (p. ej. `svc_app_reportes`) con un rol de **solo ejecución** sobre la carpeta `/reports/logistica`: sin permisos de administración, de escritura en el repositorio ni de otros reportes. Su clave está en AWS Secrets Manager o SSM y se rota. El data source usa `rol_reporte_lectura` (solo `SELECT` sobre la vista) |
| **Transporte** | HTTPS/TLS 1.2+ de extremo a extremo, con verificación de certificado (`verify=True`) |
| **Autenticación hacia Jasper** | Basic sobre HTTPS por petición, o `POST /rest_v2/login` y reutilizar la cookie `JSESSIONID` (menos logins). Con SSO corporativo: **token pre-autenticado** de vida corta (autenticación externa de JasperReports Server) que el backend emite por usuario, para que Jasper aplique permisos por persona y no solo por servicio |
| **Entrada** | Lista blanca `{EN TRANSITO, ADUANA}` en el backend; parámetro repetido para la multiselección (`EstadoFiltro=ADUANA&EstadoFiltro=EN%20TRANSITO`); en el JRXML, `$X{IN}` parametrizado |
| **Reportes pesados** | `POST /rest_v2/reportExecutions` con `async: true` → `requestId`; *polling* a `GET …/reportExecutions/{requestId}/status` hasta `ready`; descarga en `GET …/reportExecutions/{requestId}/exports/{exportId}/outputResource`. La ejecución vive en la sesión de Jasper: se reutiliza la misma cookie. El usuario ve "en proceso" en vez de esperar con la conexión abierta |
| **Errores y *timeouts*** | *Timeout* de conexión de 5 s y de lectura de 60 s en modo síncrono (por encima de eso se usa el modo asíncrono). 401/403 → alerta de configuración (credencial vencida o permiso). 404 → ruta del reporte mal publicada. 400 → parámetro inválido. 5xx → reintento con *backoff*, máximo 2. Al usuario solo se le muestra un mensaje genérico; el detalle va al log |
| **Caché** | En el backend, clave = reporte + filtro ordenado, TTL de 5 a 15 min (los costos no cambian cada segundo). Se invalida cuando la ETL publica una carga nueva. Hacia el navegador, `Cache-Control: private` |
| **Auditoría** | Quién pidió qué reporte, con qué filtro, cuándo, cuánto tardó y el código de respuesta. Además, el *audit log* propio de Jasper (si la edición lo trae) y límites de tasa por usuario |
| **Alternativa embebida** | **Visualize.js** (edición comercial de JasperReports Server): el reporte se ve interactivo dentro de la página. Se autentica con un token SSO pre-autenticado de vida corta (nunca usuario y clave en JavaScript), con CORS restringido al dominio de la app |

### Ejemplo de llamada (`curl`, desde el servidor del backend; variables de entorno, sin valores reales)

```bash
# JASPER_URL=https://reportes.interno.example   JASPER_USER / JASPER_PASSWORD desde el gestor de secretos
curl --fail --silent --show-error --max-time 60 \
     -u "${JASPER_USER}:${JASPER_PASSWORD}" \
     -G "${JASPER_URL}/jasperserver/rest_v2/reports/reports/logistica/costos_operacion_maritima.pdf" \
     --data-urlencode "EstadoFiltro=ADUANA" \
     --data-urlencode "EstadoFiltro=EN TRANSITO" \
     -o costos_maritimos.pdf
```

El primer `reports` de la ruta es el servicio REST y el segundo es la carpeta del repositorio (`/reports/logistica/...`).

### Snippet del backend (Python `requests`)

```python
import os
import requests

ESTADOS_PERMITIDOS = {"EN TRANSITO", "ADUANA"}           # lista blanca
RUTA = "/jasperserver/rest_v2/reports/reports/logistica/costos_operacion_maritima.pdf"

_sesion = requests.Session()
_sesion.auth = (os.environ["JASPER_USER"], os.environ["JASPER_PASSWORD"])  # inyectadas desde el gestor de secretos


def pdf_costos_maritimos(estados: list[str]) -> bytes:
    """Llamada síncrona para reportes livianos; los pesados van por rest_v2/reportExecutions."""
    pedidos = {e.strip().upper() for e in estados} or ESTADOS_PERMITIDOS
    if not pedidos <= ESTADOS_PERMITIDOS:
        raise ValueError("Estado no permitido")           # nunca se reenvía texto libre a Jasper
    resp = _sesion.get(
        os.environ["JASPER_URL"] + RUTA,
        params=[("EstadoFiltro", e) for e in sorted(pedidos)],  # parámetro repetido = multiselección
        timeout=(5, 60),                                    # (conexión, lectura) en segundos
    )                                                       # verify=True por defecto: TLS verificado
    resp.raise_for_status()
    if resp.headers.get("Content-Type", "").split(";")[0] != "application/pdf":
        raise RuntimeError("JasperReports Server no devolvió un PDF")
    return resp.content
```

## 6. Compatibilidad: JasperReports 7 frente a 6.x

- JasperReports 7 cambió el formato del JRXML: ya no usa el XSD `http://jasperreports.sourceforge.net/jasperreports` y pasa a elementos genéricos (`<element kind="textField">`). Un JRXML en formato 7 **no compila** en una librería 6.x.
- Este reporte está en formato **6.x** y compila con JasperReports 6.21.3 (`python tareas.py jrxml`). Jaspersoft Studio 7 lo puede abrir y convertir, pero después de guardarlo en formato 7 ya no sirve en 6.x. Por eso el archivo fuente se mantiene con un Studio 6.x (o se edita como XML) mientras el servidor sea 6.x; cualquier conversión se valida de nuevo con `python tareas.py jrxml` antes de publicarla.
- **Supuesto a confirmar con el evaluador:** la versión de su JasperReports Server o Studio. Si fuera 7, basta convertir el archivo con Studio y validar cambiando `jasperreports.version` en `scripts/validar_jrxml/pom.xml`.

## 7. Equivalencias con Power BI Report Builder (paginado)

| Jaspersoft | Power BI Report Builder |
|---|---|
| Grupos `grp_puerto_origen` → `grp_estado` | Grupos de filas anidados del *tablix* (encabezado y pie de grupo) |
| `$V{TOTAL_COSTO}` (Sum, reinicio por grupo) / `Average` | `=Sum(Fields!costo_usd.Value, "grp_puerto_origen")` / `=Avg(...)` con ámbito de grupo |
| `$P{EstadoFiltro}` (Collection) + `$X{IN}` | Parámetro **multivalor** + `WHERE estado_actual IN (@EstadoFiltro)` |
| Input control en JasperReports Server | Valores disponibles y predeterminados del parámetro |
| REST `rest_v2/reports` / `reportExecutions` | API REST `ExportToFile` + consulta de estado (asíncrona). Requiere capacidad **Premium/Fabric o Embedded** |

## Preguntas probables del evaluador

1. **¿Por qué `$X{IN}` y no `$P!{}`?**
   `$X{IN}` genera `estado_actual IN (?, ?)` con parámetros enlazados y admite una lista (multiselección). `$P!{}` pega el texto tal cual en el SQL, lo que permite inyección y además falla con listas.
2. **¿Qué pasa si `EstadoFiltro` llega vacío?**
   `$X{IN}` con una colección vacía o nula no filtra y devuelve todos los estados. Por eso hay tres barreras: valor por defecto en el JRXML (EN TRANSITO + ADUANA), input control obligatorio en el servidor y lista blanca en el backend.
3. **¿Diferencia entre `resetType` y `evaluationTime`?**
   `resetType`/`resetGroup` dice cuándo la variable vuelve a cero (por puerto → un total por puerto). `evaluationTime` dice cuándo se pinta el campo: un total en el encabezado del grupo necesita `evaluationTime="Group"`, porque en ese momento todavía no se han leído las filas. Lo uso en el conteo del encabezado y en "Página X de Y".
4. **¿El JRXML crea el desplegable del filtro? ¿Cómo se publica?**
   No. El JRXML solo declara el parámetro. El desplegable es un *input control* de JasperReports Server ligado por nombre a `EstadoFiltro` (multiselección, obligatorio, valores EN TRANSITO y ADUANA). Se publica desde Studio (*Repository Explorer*) o por REST (`PUT /rest_v2/resources/...`).
5. **¿Cómo lo consume una aplicación externa de forma segura?**
   El navegador nunca llama a Jasper. El backend autentica al usuario, valida el filtro y llama a `GET /jasperserver/rest_v2/reports/reports/logistica/costos_operacion_maritima.pdf?EstadoFiltro=EN%20TRANSITO&EstadoFiltro=ADUANA` por HTTPS, con un usuario de servicio de solo ejecución cuya clave está en un gestor de secretos. Para reportes pesados usa `reportExecutions` asíncrono; para reportes embebidos, Visualize.js con token SSO.
