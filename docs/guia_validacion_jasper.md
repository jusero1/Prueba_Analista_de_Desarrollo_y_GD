# Guía para validar la Fase 3 (Jaspersoft) sin experiencia previa

El evaluador advirtió que Claude suele equivocarse con Jaspersoft. Por eso la validación **no depende de que Claude tenga razón**: hay dos verificadores automáticos escritos con independencia del reporte y una revisión manual guiada. Si los tres pasan, el reporte cumple.

---

## 1. Los conceptos en 10 minutos (con el vocabulario del enunciado)

| Concepto | Qué es | En esta prueba |
|---|---|---|
| **JRXML** | Archivo XML con el diseño del reporte. Se *compila* a `.jasper` y se *llena* con datos | `reports/costos_operacion_maritima.jrxml` |
| **queryString** | La consulta SQL que trae los datos | `SELECT … FROM vw_reporte_costos_maritimos WHERE $X{IN,…} ORDER BY puerto_origen, estado_actual` |
| **Field** `$F{x}` | Una columna de la consulta | `$F{costo_usd}`, `$F{peso_kg}`… El nombre debe coincidir **exactamente** con el alias SQL |
| **Parameter** `$P{x}` | Valor que entra desde afuera (usuario, servidor, API) | `$P{EstadoFiltro}` |
| **Variable** `$V{x}` | Cálculo que Jasper va acumulando fila a fila | `$V{TOTAL_COSTO}` (suma) y promedio de peso |
| **Group** | Corte de control: cada vez que cambia la expresión, cierra y abre grupo | `grp_puerto_origen` y adentro `grp_estado` |
| **Band** | Franja horizontal del diseño. Orden: title → pageHeader → columnHeader → *groupHeader* → detail → *groupFooter* → columnFooter → pageFooter → summary | Totales por puerto en el pie del grupo |
| **calculation** | Qué hace la variable: Sum, Average, Count… | Sum para costo, Average para peso |
| **resetType / resetGroup** | **Cuándo vuelve a cero** la variable | `Group` + `grp_puerto_origen` → un total por puerto. Si queda `Report`, acumula todo el reporte (error clásico) |
| **evaluationTime** | **Cuándo se imprime** un campo | Si pones el total en el *encabezado* del grupo, necesita `evaluationTime="Group"`; si no, imprime `null` o un valor parcial |
| **`$X{IN, columna, param}`** | Filtro parametrizado para listas: genera `columna IN (?, ?)` de forma segura | `$X{IN, estado_actual, EstadoFiltro}` |
| **`$P!{x}`** | Pega el texto literal dentro del SQL | **Prohibido aquí**: abre la puerta a inyección SQL |
| **Input control** | El desplegable que ve el usuario en JasperReports Server. **No vive en el JRXML**: es un recurso del servidor vinculado al parámetro | Lista con EN TRANSITO y ADUANA |

**Una frase para la entrevista:** *"Las variables se reinician por grupo con resetType y se imprimen en el momento correcto con evaluationTime; el filtro va con $X{IN} porque es parametrizado y admite selección múltiple."*

---

## 2. Validación automática — capa 1: estructura y requisitos
```powershell
python tareas.py jrxml
```
Compila el JRXML con la librería oficial JasperReports 6.21 (si Maven no está instalado lo hace dentro de Docker) y verifica cada requisito del enunciado:

- Compila (formato 6.x, expresiones Java válidas, elementos dentro de sus bandas).
- `$X{IN, estado_actual, EstadoFiltro}` presente y ningún `$P!{`.
- `ORDER BY puerto_origen, estado_actual` (sin orden, los grupos se fragmentan y un puerto aparece dos veces).
- Campos declarados; `costo_usd` como `java.math.BigDecimal`.
- Grupos `grp_puerto_origen` → `grp_estado` en ese orden.
- `TOTAL_COSTO`: Sum de `costo_usd`, BigDecimal, reinicio por `grp_puerto_origen`.
- Promedio: Average de `peso_kg`, reinicio por `grp_puerto_origen`.
- `EstadoFiltro`: Collection/List, visible para el usuario, valor por defecto EN TRANSITO + ADUANA.
- Totales en encabezado de grupo con `evaluationTime="Group"`.
- Las variables se muestran en algún campo; título presente.

Debe terminar en `Resumen: 0 falla(s)`. Los avisos se leen y se decide.

> Este verificador se probó con un reporte correcto (0 fallas) y con uno con 4 errores sembrados (`$P!{}`, sin ORDER BY, resetType=Report, sin evaluationTime): detectó los 4.

## 3. Validación automática — capa 2: los números
```powershell
python tareas.py db-up db-ddl
python tareas.py db-sql --archivo 05_vista_reporte.sql
python tareas.py reporte-pdf                       # filtro por defecto
python tareas.py reporte-pdf --estados "ADUANA"     # prueba del filtro
```
Llena el reporte con PostgreSQL, exporta el PDF real (`entregables/reporte_costos_maritimos.pdf`) y un `.txt` con todo lo impreso. Luego `scripts/verificar_reporte.py` calcula los valores esperados **directamente desde el CSV original** (no desde el JRXML ni desde la base) y comprueba:
- que cada puerto filtrado aparezca con su total y su promedio correctos;
- que dentro del bloque de cada puerto no haya cifras de otro puerto (detecta totales acumulados o mal ubicados);
- que no se imprima `null`;
- que los puertos y estados excluidos por el filtro **no** aparezcan.

Si la base tiene aplicada la redirección a Tumaco, agrega `--hotfix`.

## 4. Valores esperados (para revisar a ojo el PDF)
Calculados del CSV, sin OP-2026-006 (cuarentena):

| Filtro | Puerto origen | Operaciones | TOTAL_COSTO (USD) | Promedio peso (kg) |
|---|---|---|---|---|
| EN TRANSITO + ADUANA (por defecto) | HOUSTON | OP-003 (ADUANA) | 3.400,00 | 12.000,75 |
| | MANZANILLO | OP-005 (EN TRANSITO) | 1.890,00 | 19.500,00 |
| | SHANGHAI | OP-002 (EN TRANSITO) | 2.100,00 | 18.200,00 |
| | **Total general** | 3 | **7.390,00** | 16.566,92 |
| Solo ADUANA | HOUSTON | OP-003 | 3.400,00 | 12.000,75 |
| Solo EN TRANSITO | MANZANILLO, SHANGHAI | OP-005, OP-002 | 1.890,00 / 2.100,00 | 19.500,00 / 18.200,00 |
| Por defecto **con hotfix** | SHANGHAI | OP-002 → destino TUMACO | **2.352,00** | 18.200,00 |

ROTTERDAM no debe aparecer nunca con el filtro por defecto: sus operaciones están ENTREGADO y RETRASADO.

Fíjate en esto: con estos datos cada puerto tiene **una sola** operación filtrada, así que total y detalle coinciden. Por eso un error de acumulación no se ve a simple vista; el verificador del paso 3 sí lo detecta revisando bloque por bloque.

## 5. Revisión manual del PDF (5 min, lista de chequeo)
- [ ] Título "Indicadores de Costos de Operación Marítima", fecha de generación y filtro aplicado visibles.
- [ ] Cada puerto aparece **una sola vez** (si aparece dos veces → falta ORDER BY).
- [ ] Dentro de cada puerto, los estados aparecen agrupados.
- [ ] Total y promedio al pie de cada puerto, coherentes con la tabla del punto 4.
- [ ] Montos con 2 decimales y separador de miles; peso con unidad.
- [ ] Ninguna celda muestra `null` ni texto cortado (`...`).
- [ ] "Página X de Y" en el pie.
- [ ] Con `--estados "ADUANA"` solo sale HOUSTON.

## 6. Errores típicos de Claude con Jaspersoft y quién los atrapa
| Error | Síntoma | Lo detecta |
|---|---|---|
| Escribir formato JasperReports 7 (`<element kind=…>`) | No compila en 6.x | Capa 1 |
| `resetType="Report"` en TOTAL_COSTO | Totales que crecen de un puerto a otro | Capas 1 y 2 |
| Total en encabezado sin `evaluationTime="Group"` | `null` o valor parcial | Capas 1 y 2 |
| Falta `ORDER BY` | Puerto repetido | Capa 1 y revisión manual |
| `$P!{EstadoFiltro}` o concatenar SQL | Inyección SQL; falla con listas | Capa 1 |
| `EstadoFiltro` como String | No permite selección múltiple | Capa 1 |
| Sin valor por defecto | `$X{IN}` con lista vacía devuelve **todos** los estados | Capa 1 (aviso) y capa 2 |
| `Double` para dinero | Redondeos raros | Capa 1 |
| Alias SQL ≠ nombre del field | Error al llenar el reporte | Capa 2 (no genera PDF) |
| Promedio general = promedio de promedios | Total general de peso incorrecto | Revisión con la tabla del punto 4 |
| Decir que el JRXML crea el desplegable | Error conceptual en la entrevista | Esta guía (sección 1) |
| Acentos: "EN TRÁNSITO" vs "EN TRANSITO" | El filtro no devuelve nada | Capa 2 |

## 7. Opcional: verlo en Jaspersoft Studio
No es necesario para entregar. Si sobra tiempo: instala Jaspersoft Studio Community Edition (gratuito), abre el JRXML y en *Preview* crea un *Data Adapter* JDBC a `localhost:5432/logistica`. Si instalas la versión 7, en *Preferences → Jaspersoft Studio → Compatibility* fija la versión 6.x antes de guardar, para que no convierta el archivo al formato nuevo.

## 8. Preguntas probables y respuesta corta
- **¿Por qué `$X{IN}` y no `$P!{}`?** `$X{IN}` genera una consulta parametrizada con lista; `$P!{}` pega texto en el SQL y permite inyección.
- **¿Qué pasa si EstadoFiltro llega vacío?** `$X{IN}` con colección vacía o nula no filtra (devuelve todo). Por eso hay valor por defecto, control obligatorio en el servidor y lista blanca en el backend.
- **¿resetType vs evaluationTime?** El primero define cuándo la variable vuelve a cero; el segundo, cuándo se pinta el campo.
- **¿Cómo se publica?** Desde Studio (Repository Explorer) o por REST (`PUT /rest_v2/resources/...`), y se crea el input control ligado a `EstadoFiltro`.
- **¿Cómo lo consume una app?** El backend llama `GET /jasperserver/rest_v2/reports/reports/logistica/costos_operacion_maritima.pdf?EstadoFiltro=EN%20TRANSITO&EstadoFiltro=ADUANA` con un usuario de servicio de solo ejecución por HTTPS (detalle en `docs/seguridad.md`, sección 5).
