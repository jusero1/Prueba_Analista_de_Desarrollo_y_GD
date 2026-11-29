---
title: "Prueba Técnica Avanzada"
subtitle: "Analista de Desarrollo y Gobierno de Datos — Roldán Logistics"
author: "Juan Sebastián Segura"
date: "29 de noviembre de 2026"
lang: es
titlepage: true
titlepage-rule-color: "1F3864"
toc-own-page: true
listings-break-lines: true
table-use-row-colors: false
papersize: a4
geometry: "margin=2.2cm"
include-before:
  - \lstset{basicstyle=\footnotesize\ttfamily}
header-includes:
  - \usepackage{etoolbox}
  - \AtBeginEnvironment{longtable}{\footnotesize}
  - \DeclareUnicodeCharacter{2192}{\ensuremath{\rightarrow}}
  - \DeclareUnicodeCharacter{2194}{\ensuremath{\leftrightarrow}}
  - \DeclareUnicodeCharacter{2260}{\ensuremath{\neq}}
  - \DeclareUnicodeCharacter{2265}{\ensuremath{\geq}}
  - \DeclareUnicodeCharacter{2264}{\ensuremath{\leq}}
  - \DeclareUnicodeCharacter{2208}{\ensuremath{\in}}
  - \DeclareUnicodeCharacter{2248}{\ensuremath{\approx}}
---

# Resumen ejecutivo

Se construyó una solución completa y ejecutable para el flujo de operaciones logísticas de Roldán, desde el
CSV de origen hasta el reporte gerencial, con gobierno de datos en cada paso.

- **Modelo de datos (Fase 1).** Modelo relacional en 3NF con catálogos e `historial_estado` para trazabilidad,
  implementado en PostgreSQL 16 con restricciones (PK, FK, CHECK, `NUMERIC(12,2)`) que impiden por sí mismas
  el ingreso del registro inválido OP-2026-006. La demostración ACID se ejecutó de verdad: confirmación,
  reversión por fallo en el segundo paso y una segunda sesión concurrente que evidencia el bloqueo y MVCC.
  Talend Open Studio está retirado desde el 31-ene-2024, por lo que se recomienda migrar a Python con un
  orquestador.
- **Pipeline (Fase 2).** ETL modular en Python (pandas, `Decimal` con `ROUND_HALF_UP`) que limpia,
  estandariza, valida y separa en cuarentena con motivos acumulados: de 6 registros, 5 válidos y 1 en
  cuarentena. Carga Parquet (Snappy, particionado Hive, `decimal(12,2)`) en Amazon S3 **real**, idempotente
  (dos ejecuciones dejan 2 objetos con el mismo ETag) y con un usuario IAM de mínimo privilegio que no puede
  borrar. 20 pruebas automatizadas en verde. La optimización SQL se midió con 1 M de filas sintéticas.
- **Reporte (Fase 3).** Plantilla JRXML (JasperReports 6.x) con grupos por puerto y estado, `TOTAL_COSTO` y
  promedio de peso por puerto y filtro multiselección `EstadoFiltro`. Compila sin fallas, genera un PDF real
  desde PostgreSQL y un verificador independiente compara cada cifra con el CSV. La integración REST pasa por
  un backend propio con usuario de servicio, nunca desde el navegador.
- **Gobierno del cambio (Fase 4).** Git Flow ligero con el hotfix Buenaventura→Tumaco ejecutado en el
  historial real (`v1.0.0` → `v1.0.1` y back-merge), regla configurable por *feature flag*, script SQL
  auditado, idempotente y reversible, y una gestión Scrum con roles correctos (la Daily informa; el PO decide).

Todas las decisiones no triviales están registradas en 18 ADR, y todas las cifras de este documento provienen
de ejecuciones reales guardadas en `docs/entrega/evidencias/`.

# Supuestos y hallazgos del enunciado

| Hallazgo | Decisión | Dónde |
|---|---|---|
| La Fase 2 pide validar "calificaciones entre 0 y 100", pero el CSV no tiene calificaciones | Validación de rangos **configurable** (`config/pipeline.yaml`) aplicada a `peso_kg` (> 0 y ≤ 32 500) y `costo_usd` (≥ 0); el supuesto se declara | Fase 2, ADR-006 |
| OP-2026-006 es un registro trampa: peso -500, transportista TR-99 "Desconocidos", contacto `"NULL"`, estado "Desconocido", costo 0 | Va a **cuarentena** con todos sus motivos y el registro original; no se borra en silencio. La BD también lo rechaza (FK y CHECK) | Fases 1 y 2, ADR-003 |
| `"NULL"` llega como texto, no como nulo | Se normaliza a nulo real al leer (`"NULL"` y `""`) | Fase 2 |
| `estado_actual` viene como "En Transito" y el reporte filtra por `'EN TRANSITO'` | La ETL estandariza los textos a MAYÚSCULAS (sin tocar los IDs); por eso el filtro del reporte funciona | Fases 2 y 3 |
| Redirección Buenaventura→Tumaco con +12 % | Solo aplica a OP-2026-002 (2100.00 → 2352.00) y OP-2026-004 (1650.00 → 1848.00); excluye ENTREGADO (OP-001) y la cuarentena (OP-006) | Fase 4, ADR-004 y ADR-017 |
| Talend Open Studio fue retirado por Qlik el 31-ene-2024 | Riesgo sin parches de seguridad → plan de migración a Python + orquestador | Fase 1, ADR-011 |
| JasperReports 7 cambió el formato del JRXML (incompatible con 6.x) | Se entrega en formato 6.x; la versión del servidor del evaluador queda por confirmar | Fase 3, ADR-014 |
| Ningún contenedor tiene un dígito de control ISO 6346 válido | Se valida el formato (`^[A-Z]{3}[UJZ][0-9]{7}$`), no el dígito de control | Fase 1 |
| La BD del reporte no se alimenta automáticamente desde el Parquet | Se siembra con la salida curada de la ETL; en producción, `COPY` desde el Parquet o Athena | Fase 3 |
| La cuenta AWS prevista estaba bajo una SCP que denegaba S3 | Se usó la cuenta de gestión con dos identidades separadas (preparación y ETL de mínimo privilegio) | Fase 2 |
| Aprobación del PO y respuestas del negocio para el hotfix | Simuladas para ejecutar el flujo de punta a punta; en un caso real el despliegue las espera | Fase 4 |

# Fase 1: Arquitectura de datos, modelado y calidad (20 %)


## Resumen

| Requisito | Respuesta | Evidencia |
|---|---|---|
| Diagrama ER en 3NF | 7 catálogos + `operacion` + `historial_estado`, con PK, FK y cardinalidades (sección 1) | `sql/01_ddl.sql` |
| Justificar la eliminación de redundancia | 1NF → 2NF → 3NF con filas reales del CSV (sección 2) | — |
| DDL y carga | PostgreSQL 16; `NUMERIC(12,2)` para dinero; CHECK, NOT NULL, FK `ON DELETE RESTRICT`, índices de FK; carga **re-ejecutable** de las 5 operaciones válidas | `sql/02_datos.sql`, `evidencias/fase1_ddl.txt` (2 ejecuciones) |
| ACID en una operación crítica | Transacción `FOR UPDATE` + `UPDATE` + `INSERT` **ejecutada de verdad**: caso COMMIT y caso con fallo en el 2.º paso → ROLLBACK | `sql/03_demo_acid.sql`, `evidencias/fase1_acid.txt` |
| Talend Open Studio | Retirado el 31-ene-2024 → riesgos, plan de migración y alternativa en Python (sección 5) | ADR-011 |

Para reproducirlo (menos de 2 minutos, Docker encendido):

```powershell
python tareas.py db-up
python tareas.py db-ddl     # 01_ddl.sql + 02_datos.sql (se puede repetir)
python tareas.py db-acid    # 03_demo_acid.sql (se puede repetir)
```

## Modelo entidad-relación (3NF)

```mermaid
erDiagram
    TRANSPORTISTA    ||--o{ OPERACION        : "realiza"
    PUERTO           ||--o{ OPERACION        : "es origen de"
    PUERTO           ||--o{ OPERACION        : "es destino de"
    TIPO_CARGA       ||--o{ OPERACION        : "clasifica"
    CONTENEDOR       ||--o{ OPERACION        : "se usa en"
    COORDINADOR      ||--o{ OPERACION        : "coordina"
    BODEGA           ||--o{ OPERACION        : "recibe"
    ESTADO_OPERACION ||--o{ OPERACION        : "estado actual"
    OPERACION        ||--|{ HISTORIAL_ESTADO : "registra"
    ESTADO_OPERACION ||--o{ HISTORIAL_ESTADO : "evento de"

    TRANSPORTISTA {
        varchar id_transportista PK "TR-09"
        varchar nombre "NOT NULL"
        varchar contacto_email "nullable, CHECK formato"
    }
    PUERTO {
        char codigo_unlocode PK "NLRTM, COBUN"
        varchar nombre UK
        char pais_iso2
    }
    TIPO_CARGA {
        smallint id_tipo_carga PK
        varchar nombre UK
        boolean es_peligrosa
        boolean requiere_frio
    }
    CONTENEDOR {
        char contenedor_num PK "CHECK ISO 6346"
        char codigo_propietario "generada: MRKU"
    }
    COORDINADOR {
        smallint id_coordinador PK
        varchar nombre UK
    }
    BODEGA {
        smallint id_bodega PK
        varchar nombre UK
    }
    ESTADO_OPERACION {
        smallint id_estado PK "1..4"
        varchar codigo UK "MAYUSCULAS"
        boolean es_final
    }
    OPERACION {
        varchar id_operacion PK "OP-2026-001"
        char contenedor_num FK
        smallint id_tipo_carga FK
        numeric peso_kg "NUMERIC(10,2) CHECK > 0"
        char puerto_origen FK
        char puerto_destino FK "CHECK <> origen"
        varchar id_transportista FK
        date fecha_arribo
        smallint id_estado_actual FK
        smallint id_coordinador FK
        smallint id_bodega_destino FK
        numeric costo_usd "NUMERIC(12,2) CHECK >= 0"
    }
    HISTORIAL_ESTADO {
        bigint id_historial PK
        varchar id_operacion FK
        smallint id_estado FK
        timestamptz fecha_evento
        varchar usuario
        text observacion
    }
```

**Cardinalidades.** Cada catálogo se relaciona 1 a 0..N con `operacion` (un transportista puede existir sin operaciones; una operación tiene exactamente un transportista, un origen, un destino, etc.). `operacion` se relaciona 1 a 1..N con `historial_estado`: toda operación nace con al menos su evento inicial. Ese "al menos uno" lo garantizan la carga (`02_datos.sql`) y la transacción de cambio de estado, no una restricción de la BD: una FK no puede exigir que existan filas hijas. Si hiciera falta forzarlo en la BD, se usaría un *constraint trigger* `DEFERRABLE INITIALLY DEFERRED` que valide al `COMMIT`. `puerto` tiene **dos** relaciones con `operacion` (origen y destino). `contenedor` es 1 a N porque el mismo contenedor físico se reutiliza en viajes distintos.

**Lo que necesita la Fase 3:** el reporte sale de un `JOIN` de `operacion` con `puerto` (nombre del origen) y `estado_operacion` (código en MAYÚSCULAS), más `costo_usd` y `peso_kg`. La vista `sql/05_vista_reporte.sql` se apoyará en esto sin cambiar el modelo.

## Normalización con los datos reales

**Punto de partida:** una tabla plana de 14 columnas con llave `id_operacion`.

**1NF (valores atómicos, sin grupos repetidos, con llave).** El CSV ya casi cumple: una operación por fila y una sola celda por dato. Ajustes: `"NULL"` (texto) en el contacto de OP-2026-006 se interpreta como nulo real, y `id_operacion` pasa a ser la PK. `Peligroso (Quimicos)` se trata como un valor atómico del catálogo (supuesto 5).

**2NF (sin dependencias parciales).** Con una PK simple no puede haber dependencias parciales en `operacion`. El riesgo aparece al guardar la **trazabilidad**: si la tabla tuviera una fila por `(id_operacion, estado)`, `peso_kg`, `costo_usd` o `contenedor_num` dependerían solo de `id_operacion` (una parte de la llave) y se repetirían en cada cambio de estado. Por eso el historial va en su propia tabla y solo guarda lo que depende del evento (`id_estado`, `fecha_evento`, `usuario`, `observacion`).

**3NF (sin dependencias transitivas).** En el CSV hay atributos que dependen de otro atributo no clave y no de la operación. En sentido estricto, la dependencia transitiva que viola 3NF es la primera fila (transportista → nombre, contacto). Las demás filas son decisiones de **diseño de dominio** que van más allá de 3NF: catálogos para evitar variantes de texto y para poder agregar atributos (país, UN/LOCODE, `es_final`) sin tocar `operacion`:

| Dependencia transitiva en el CSV | Filas que lo muestran | Anomalía que provoca | Solución |
|---|---|---|---|
| `id_operacion -> id_transportista -> nombre, contacto` | `TR-09 / Logistica del Pacifico S.A. / soporte@logpacific.com` se repite en OP-001, OP-003 y OP-004 | **Actualización:** cambiar el correo obliga a editar 3 filas (y si se olvida una, hay dos verdades). **Borrado:** al eliminar OP-002 y OP-005 se pierde el contacto de TR-02. **Inserción:** no se puede registrar un transportista sin operación | Tabla `transportista` |
| `nombre de puerto -> país, código` | `Rotterdam` (OP-001, OP-004), `Buenaventura` (OP-001, 002, 004) | Errores de escritura ("Buenaventura" / "B/ventura") y la redirección a Tumaco de la Fase 4 tendría que editar texto libre | Tabla `puerto` (UN/LOCODE) |
| `contenedor_num -> propietario` (prefijo) | `MRKU...` en OP-001 y OP-004 | El contenedor es un activo físico que se reutiliza | Tabla `contenedor` |
| Nombres de tipo de carga, bodega, coordinador y estado | `Carlos Mendoza` ×3, `Bodega Principal Cali` ×2, `En Transito` ×2 | Variantes ortográficas ("En Transito" / "EN TRANSITO") rompen filtros y agrupaciones | Catálogos con `UNIQUE` |

Resultado: en `operacion` cada atributo no clave depende **de la llave, de toda la llave y nada más que de la llave**. El CSV plano se reconstruye con `JOIN` (la última consulta de `02_datos.sql` lo hace y devuelve las 5 filas).

**Redundancia controlada (decisión consciente).** `operacion.id_estado_actual` es igual al último evento de `historial_estado`. Se conserva porque el reporte y la operación diaria consultan "estado actual" todo el tiempo; su coherencia la garantiza la transacción de la sección 4 (ADR-008).

## Supuestos declarados

1. **Coordinador como atributo de la operación.** En las 6 filas cada transportista aparece siempre con el mismo coordinador (TR-09 y TR-99 con Carlos Mendoza; TR-02 con Ana María Gómez), pero 6 filas no prueban una dependencia funcional: las dependencias se sacan de las reglas del negocio, no de una muestra. El coordinador es un empleado de Roldán asignado a cada operación. Si se colgara del transportista, no se podría reasignar una sola operación.
2. **OP-2026-006 no entra a la capa curada.** Tiene peso -500, estado `Desconocido` (no está en el catálogo) y el transportista TR-99, que no existe en el maestro. La ETL de la Fase 2 la manda a cuarentena con sus motivos. `02_datos.sql` comprueba que la BD también la rechaza (FK por TR-99 y CHECK por el peso), por si alguien se saltara la ETL.
3. **Textos en MAYÚSCULAS**, como salen de la ETL de la Fase 2. Los correos se dejan en minúsculas.
4. **Puertos enriquecidos** con UN/LOCODE y país, que el CSV no trae. `Manzanillo` se toma como el de México (MXZLO), no el de Panamá; hay que confirmarlo con Operaciones. Se incluye `TUMACO` (COTCO) para la Fase 4.
5. **ISO 6346:** se valida el formato (`^[A-Z]{3}[UJZ][0-9]{7}$`), pero **no el dígito de control**. Lo calculé para las 6 filas y **ninguno cuadra** (por ejemplo, MRKU9876543 debería terminar en 9), así que los datos son ficticios. En producción el dígito de control sería una alerta de calidad en la ETL.
6. **Evento inicial del historial:** el CSV solo dice el estado actual, no cuándo se alcanzó. Se registra un evento por operación con la fecha fija de la carga (`2026-11-29 00:00 -05`, usuario `carga_inicial`). Al ser fija, la carga es idempotente.
7. **Límites de negocio fuera de la BD:** el peso máximo (32 500 kg) y el costo máximo cambian según la política, así que se validan en la ETL (`config/pipeline.yaml`). La BD solo impone invariantes que nunca cambian: peso > 0, costo ≥ 0 y origen ≠ destino (ADR-009).

**Restricciones clave del DDL:** `NUMERIC(12,2)` para `costo_usd` (exacto, igual que `decimal(12,2)` en el Parquet de la Fase 2); CHECK con nombre (`ck_operacion_peso_positivo`, etc.) para que los errores se lean bien; `ON DELETE RESTRICT` en todas las FK, porque nada con historial se borra en cascada; índices en todas las FK, porque PostgreSQL no los crea solo; `UNIQUE (id_operacion, fecha_evento, id_estado)` en el historial, que evita eventos duplicados y además sirve de índice para "historial de una operación".

**Re-ejecución:** el DDL usa `IF NOT EXISTS` y la carga usa `ON CONFLICT DO NOTHING`. En la 2.ª ejecución todos los INSERT en tablas reales devuelven `INSERT 0 0` (el `INSERT 0 5` es la tabla temporal de *staging*) y los conteos siguen iguales (5 operaciones y 5 eventos). No se usa `DROP ... CASCADE` porque borraría el historial y la vista de la Fase 3.

## ACID: actualizar el estado y registrar la trazabilidad

```sql
BEGIN;                                                   -- READ COMMITTED
SELECT ... FROM operacion WHERE id_operacion = 'OP-2026-002' FOR UPDATE;   -- bloqueo de fila
UPDATE operacion SET id_estado_actual = <ADUANA>
 WHERE id_operacion = 'OP-2026-002' AND id_estado_actual = <EN TRANSITO>;   -- paso 1
INSERT INTO historial_estado (id_operacion, id_estado, usuario, observacion)
VALUES ('OP-2026-002', <ADUANA>, 'demo_acid', 'Arribo a Buenaventura...');  -- paso 2
COMMIT;
```

| Propiedad | Cómo la garantiza PostgreSQL | En este escenario |
|---|---|---|
| **Atomicidad** | Cada fila nueva lleva el id de su transacción. Al hacer ROLLBACK (o si se cae la conexión), esa transacción queda marcada como abortada y sus versiones se vuelven invisibles | O cambian el estado y el historial, o no cambia ninguno. Nunca queda un estado sin su traza |
| **Consistencia** | Las restricciones (PK, FK, CHECK, NOT NULL, UNIQUE) se revisan en cada sentencia. Si una falla, la transacción entera falla | No se puede pasar a un estado inexistente, poner un peso negativo ni registrar un evento de una operación que no existe |
| **Aislamiento** | **MVCC:** cada transacción lee una foto confirmada, así que los lectores no bloquean a los escritores. **`SELECT ... FOR UPDATE`:** dos escritores sobre la misma fila se ponen en fila. Niveles: `READ COMMITTED` (por defecto, foto por sentencia), `REPEATABLE READ` (foto por transacción) y `SERIALIZABLE` (SSI; puede abortar con error 40001 y hay que reintentar) | Si dos usuarios cambian a la vez el estado de OP-002, el segundo espera y luego ve el estado ya cambiado (la condición `AND id_estado_actual = ...` evita la "actualización perdida"). `READ COMMITTED` + `FOR UPDATE` basta; usaría `SERIALIZABLE` si hubiera reglas entre varias filas |
| **Durabilidad** | **WAL** (*write-ahead log*): el cambio se escribe en el log y se hace `fsync` **antes** de responder al COMMIT. Si el servidor se cae, al arrancar se vuelve a aplicar el WAL. Para perder el disco: réplicas y PITR | Cuando el COMMIT responde, el cambio sobrevive a un corte de energía. `synchronous_commit = off` cambiaría durabilidad por velocidad: no lo usaría para esto |

### ¿Qué ocurre si falla el segundo paso? (caso 2, ejecutado)

El `INSERT` viola la FK (estado 99, que no existe en el catálogo). PostgreSQL marca la transacción como **abortada**: rechaza cualquier sentencia posterior y, **aunque la aplicación envíe `COMMIT`, responde `ROLLBACK`**. El `UPDATE` del paso 1 desaparece. Salida real (`evidencias/fase1_acid.txt`):

```text
--- ANTES ---
 OP-2026-005  | EN TRANSITO   |                 1
UPDATE 1
--- Dentro de la transacción (sesión A, sin COMMIT): ya se ve ADUANA ---
 OP-2026-005  | ADUANA        |                 1
--- Aislamiento (sesión B concurrente): MVCC -> lee la versión confirmada, sin bloquearse ---
 EN TRANSITO
--- Aislamiento (sesión B): intentar modificar la misma fila -> bloqueada por FOR UPDATE ---
 ERROR:  could not obtain lock on row in relation "operacion"
ERROR:  insert or update on table "historial_estado" violates foreign key constraint "historial_estado_id_estado_fkey"
DETAIL:  Key (id_estado)=(99) is not present in table "estado_operacion".
ERROR:  current transaction is aborted, commands ignored until end of transaction block
ROLLBACK                      <- respuesta del servidor al COMMIT
--- DESPUÉS: el UPDATE del paso 1 se revirtió; el historial no cambió ---
 OP-2026-005  | EN TRANSITO   |                 1
```

Y el caso 1 (COMMIT), para comparar: OP-2026-002 pasa de `EN TRANSITO | 1 evento` a `ADUANA | 2 eventos`. En la aplicación, el error se captura, se registra en el log y se reintenta **solo** si es transitorio (`40001` serialización, `40P01` *deadlock*). Si no es transitorio, se devuelve el error al usuario.

### "En paralelo": precisión importante

- **Dentro de una transacción los dos pasos son secuenciales** y van por la misma conexión. Lo que importa no es que corran a la vez, sino que el resto del sistema los vea como **una sola unidad**. Si se lanzaran "en paralelo" por dos conexiones serían dos transacciones distintas y se perdería la atomicidad.
- **El paralelismo real es entre transacciones** (varios usuarios o procesos), y lo resuelven MVCC y los bloqueos. La demo lo muestra con una segunda sesión real (`dblink`): esa sesión lee el valor confirmado sin esperar y no puede bloquear la fila.
- **Si el segundo paso es un sistema externo** (publicar en S3, una cola, una API o un correo), **no hay ACID entre los dos sistemas**. Las opciones son:
  - **Transactional Outbox:** en la misma transacción se inserta un registro en una tabla `outbox`, y un proceso aparte lo publica después del COMMIT (entrega *al menos una vez*, así que el consumidor debe ser idempotente).
  - **Saga:** una secuencia de transacciones locales con **compensaciones**. Es lo que hace el bloque final de la demo: devuelve OP-002 a `EN TRANSITO` con otro evento trazado, en lugar de borrar.
  - El 2PC (`PREPARE TRANSACTION`) existe, pero bloquea si el coordinador se cae y viene deshabilitado por defecto. No lo recomiendo.

### Alternativa: trigger de trazabilidad (caso 3)

Un trigger `AFTER UPDATE OF id_estado_actual` inserta el evento automáticamente, así que la traza queda aunque alguien olvide el `INSERT` (por ejemplo, un `UPDATE` manual en producción). La demo lo crea, lo prueba y hace `ROLLBACK`. Así también se ve que **en PostgreSQL el DDL es transaccional**: tras el ROLLBACK no queda ni el trigger ni el cambio. A cambio, el trigger oculta lógica y no conoce el motivo del cambio ni el usuario real de la aplicación (habría que pasarlos con `SET LOCAL app.usuario`). Decisión: el `INSERT` explícito en la transacción es el camino principal y el trigger es una red de seguridad recomendada si hay varios escritores (ADR-010).

## Talend Open Studio: recomendaciones

**Hecho clave:** Qlik (que compró Talend en 2023) **retiró Talend Open Studio el 31-ene-2024**. Desde entonces no hay versiones nuevas, parches de seguridad ni soporte. La continuidad oficial es Qlik Talend Cloud, que es de pago.

**Riesgos si estas tablas viven hoy en un entorno TOS:** vulnerabilidades sin corregir en el runtime Java y sus librerías; conectores que se rompen cuando cambian las APIs (AWS SDK, drivers JDBC); credenciales guardadas en texto plano en los *contexts* de los jobs; lógica de calidad escondida en `tMap`/`tFilterRow` y no en la BD (es típico encontrar la tabla plana del CSV sin PK, sin FK y con `"NULL"` como texto); poco control de versiones (los jobs son XML generado y es difícil revisarlos en un PR), y dependencia de una sola persona que "sabe cómo corre".

**Recomendaciones, en orden:**
1. **Contener:** inventariar los jobs (qué leen, qué escriben, cuándo corren y quién depende de ellos), exportarlos a Git tal como están y sacar los secretos de los *contexts* hacia un gestor de secretos.
2. **Proteger los datos en la BD:** llevar las tablas planas al modelo 3NF de la sección 1 con PK, FK y CHECK. Antes de crear las restricciones, perfilar los datos para encontrar duplicados y huérfanos (si no, el `ALTER TABLE` falla). Así la calidad no depende de que el job esté bien hecho.
3. **Migrar por partes (*strangler*):** reescribir un job a la vez en código, ejecutar el job viejo y el nuevo **en paralelo** y conciliar resultados (conteos por estado, suma de `costo_usd`, operaciones en cuarentena). Solo cuando cuadren varios días seguidos, apagar el job de Talend.
4. **Gobierno:** CI con tests, linaje documentado, alertas cuando un job falle, y retirar TOS por completo cuando termine la migración.

**Equivalencias para la migración** (lo que ya hace la Fase 2): `tFileInputDelimited` → `etl.extract.leer_csv`; `tMap` / `tFilterRow` / `tSchemaComplianceCheck` → `etl.transform.transformar`; flujo *reject* → cuarentena con `motivo_rechazo`; `tS3Put` → `etl.load.cargar_parquet_s3`; `tDBOutput` → `COPY` con psycopg en una transacción; planificador de TAC → orquestador.

| Alternativa | Tipo | Costo / licencia | Versionable y testeable | Escala | Cuándo usarla |
|---|---|---|---|---|---|
| **Python (pandas → polars) + orquestador (Prefect / Airflow-MWAA / cron + EventBridge)** | Código | Sin licencia; solo infraestructura | **Alta**: Git, pytest, moto, ruff, PRs | Media (un nodo); con polars o DuckDB llega a decenas de GB | **Recomendada**: el volumen es pequeño, el equipo puede mantenerlo y ya está construida y probada en la Fase 2 |
| AWS Glue (PySpark) + Step Functions | Nube, serverless | Pago por DPU-hora; arranque de ~1 min | Media (scripts en Git; tests locales más difíciles) | Alta | Si el volumen crece a cientos de GB o se necesita Glue Catalog / Athena |
| AWS Lambda + disparador de S3 / EventBridge | Nube, por eventos | Muy bajo; capa gratuita | Alta | Baja (15 min y 10 GB de memoria como máximo) | Archivos pequeños y frecuentes; buena forma de "disparar" el mismo código Python |
| dbt (sobre PostgreSQL / Redshift / Athena) | SQL versionado | dbt Core sin licencia | Alta (tests, linaje, docs) | La del motor | Complemento para la "T" dentro del *warehouse*; no extrae ni carga |
| Qlik Talend Cloud | Low-code comercial | Licencia por suscripción | Media | Alta | Si la organización exige herramienta visual con soporte del fabricante |
| Talaxie (fork comunitario de TOS) / Apache Hop (derivado de Kettle/Pentaho PDI, no de Talend) | Low-code libre | Sin licencia | Baja-media | Media | Puente temporal para equipos sin perfil de programación; comunidad pequeña |

**Recomendación:** **Python + orquestador**, con el mismo código de `src/etl` de la Fase 2, que ya tiene configuración en YAML, cuarentena, idempotencia y 20 tests. Para pocos archivos al día basta un disparador (EventBridge/cron); Prefect o Airflow se justifican cuando haya dependencias entre varios flujos. Si el volumen crece, el mismo diseño pasa a Glue sin cambiar el modelo de datos (ADR-011).

# Fase 2: Ingeniería de datos con Python y AWS (30 %)


## Resumen

| Requisito | Respuesta | Evidencia |
|---|---|---|
| Leer el CSV local | `etl.extract.leer_csv`: lee todo como texto y convierte `"NULL"`, `""`, `N/A` en nulos reales | 6 filas × 14 columnas |
| Transformación básica | trim, MAYÚSCULAS en las columnas de texto (los IDs no se tocan), tipos (`datetime64`, `float`, `Decimal`), validación de obligatorios, rangos, estados, ISO 6346, email y duplicados | 5 válidos, 1 en cuarentena |
| "Calificaciones entre 0 y 100" | **Supuesto declarado:** el CSV no tiene esa columna, así que se aplica la misma validación de rangos, **configurable**, a `peso_kg` y `costo_usd` (ADR-006) | `config/pipeline.yaml -> validacion.rangos` |
| Conexión a AWS y carga a S3 en formato optimizado | Parquet + Snappy, particionado Hive `anio_arribo=/mes_arribo=`, `costo_usd` como `decimal(12,2)`, idempotente, sin credenciales en el código | `evidencias/fase2_etl_local.txt` (moto) y `evidencias/fase2_s3.txt` (**AWS real**, sección 6) |
| Optimización SQL del historial | Medición con `EXPLAIN (ANALYZE, BUFFERS)` sobre **1 M de filas sintéticas** (`generate_series`), medidas de verdad en PostgreSQL 16, antes y después de cada técnica | `sql/04_optimizacion.sql`, `evidencias/fase2_explain.txt` |

Para reproducirlo en menos de 5 minutos:

```powershell
python tareas.py setup        # venv + dependencias
python tareas.py test lint    # 20 golden tests + ruff
python tareas.py etl-local    # pipeline completo contra S3 simulado (moto), dos ejecuciones
python tareas.py db-up
python tareas.py db-sql --archivo 04_optimizacion.sql   # benchmark de optimización (~25 s)
```

## Supuestos declarados

1. **Calificaciones 0–100:** la columna no existe. Se aplica la intención del requisito (validar rangos) a las métricas reales: `peso_kg` en (0, 32 500] kg (peso bruto máximo aproximado de un contenedor de 40') y `costo_usd` en [0, 100 000]. Los límites son parámetros del YAML y deben validarse con Operaciones.
2. **`"NULL"` es texto, no un nulo:** se normaliza al leer. El contacto nulo **no** es motivo de rechazo porque no es obligatorio.
3. **TR-99 "Transportes Desconocidos"** no se rechaza por sí solo, porque el CSV no trae un catálogo maestro. En PostgreSQL (Fase 1) lo detecta la FK a `transportista`. OP-006 se rechaza por el peso negativo y el estado `DESCONOCIDO`.
4. **Costo 0 es válido** (`min_inclusivo: true`): puede tratarse de una operación bonificada.
5. **Duplicados de `id_operacion`:** se conserva la primera ocurrencia y las demás van a cuarentena.
6. **Cada carga es una foto completa** de los meses que trae: re-ejecutar reemplaza esas particiones y no toca las demás.

## Flujo del pipeline

```mermaid
flowchart TB
    A["CSV crudo<br/>data/raw/operaciones_logisticas.csv"] --> B["extract.leer_csv<br/>dtype=str, NULL → nulo"]
    C["config/pipeline.yaml<br/>reglas, rangos, flags, destino"] -.-> D
    C -.-> E
    B --> D["transform.transformar<br/>trim, MAYÚSCULAS, tipos,<br/>validaciones, duplicados"]
    D -->|"válidos (5)"| E["reglas.aplicar_redireccion<br/>feature flag + auditoría"]
    D -->|"rechazados (1) + motivo_rechazo"| G["load.cargar_parquet_s3"]
    E --> F["load.cargar_parquet_s3"]
    F --> H[("s3://bucket/curated/operaciones/<br/>anio_arribo=2026/mes_arribo=8/<br/>part-0000.parquet")]
    G --> I[("s3://bucket/quarantine/operaciones/<br/>lote=sha256/part-0000.parquet")]
    H -.-> J["Athena / Glue Catalog<br/>PostgreSQL · Jaspersoft (Fase 3)"]
```

Módulos (`src/etl/`), con el contrato que verifican los tests:

| Módulo | Función | Responsabilidad |
|---|---|---|
| `config.py` | `cargar_config(ruta)` | YAML + expansión de `${S3_BUCKET}` desde el entorno |
| `extract.py` | `leer_csv(ruta, valores_nulos)` | Lectura como texto. No convierte tipos, para poder reportar los errores como motivos y no como excepciones |
| `transform.py` | `transformar(df, config)` | Funciones puras: limpieza, tipado, validación y separación en `validos` / `rechazados` |
| `reglas.py` | `aplicar_redireccion(df, regla)` | Regla de negocio pura, idempotente y reversible |
| `load.py` | `cargar_parquet_s3(...)` | Parquet en memoria → `put_object` con llaves deterministas |
| `pipeline.py` | `ejecutar(ruta, config, s3_client)` | Orquesta y devuelve el resumen (conteos, llaves, motivos) |
| `__main__.py` | `python -m etl [--local] [--hotfix]` | CLI. `--local` ejecuta **dos veces** contra moto y compara llaves y ETags |

### Reglas de calidad (todas en `config/pipeline.yaml`)

| Regla | Columna(s) | Motivo registrado (ejemplo) |
|---|---|---|
| Obligatorios | 9 columnas de `limpieza.columnas_obligatorias` | `peso_kg obligatorio nulo` |
| Formato | `fecha_arribo` (`AAAA-MM-DD`), `peso_kg`, `costo_usd` | `costo_usd con formato inválido ('abc')` |
| Rango | `peso_kg`, `costo_usd` | `peso_kg fuera de rango (-500.0; permitido > 0 y <= 32500)` |
| Dominio | `estado_actual` ∈ {EN TRANSITO, ADUANA, RETRASADO, ENTREGADO} | `estado_actual no válido ('DESCONOCIDO')` |
| Patrón | `contenedor_num` ISO 6346, `contacto_transportista` email | `contenedor_num no cumple ISO 6346 (...)` |
| Unicidad | `id_operacion` | `id_operacion duplicado (se conserva la primera ocurrencia)` |

Los motivos se **acumulan** (`"; "`) y nombran la columna. OP-006 queda así: `peso_kg fuera de rango (-500.0; permitido > 0 y <= 32500); estado_actual no válido ('DESCONOCIDO')`.

La estandarización a MAYÚSCULAS es lo que hace funcionar el filtro del reporte de la Fase 3 (`'EN TRANSITO'`): el CSV trae `En Transito`.

## Decisiones

| Decisión | Por qué | Alternativa descartada | ADR |
|---|---|---|---|
| **boto3 + pyarrow** | Control de llaves y esquema, `moto` nativo, solo exige `s3:PutObject` | awswrangler: registra en Glue en una línea, pero necesita `DeleteObject` + Glue y es más pesado | 001 |
| **Parquet + Snappy** | Columnar, tipado (el dinero conserva `decimal(12,2)`), Athena cobra por byte escaneado | CSV/JSON (sin tipos, caro de consultar); ZSTD (más CPU, sin beneficio a este volumen) | 002 |
| **Particiones `anio_arribo=/mes_arribo=`** | El reporte filtra por periodo; Athena poda particiones | Partición por día (miles de archivos pequeños) o por puerto (cardinalidad cambiante) | 002 |
| **Idempotencia por llave determinista** | `part-0000.parquet` fijo por partición: re-ejecutar sobrescribe y no duplica. Cuarentena por `lote=<sha256 del CSV>` | Llaves con timestamp/UUID (duplican); borrar y reescribir (exige `DeleteObject`) | 002 |
| **Cuarentena con motivos** | Nada se borra en silencio; el registro original es auditable y reprocesable | Filtrar en silencio, hacer fallar el lote, "corregir" con `abs()` | 003 |
| **Regla de redirección configurable** | Feature flag en YAML; calcula desde `*_original`, por lo que nunca hay recargo doble y apagarla revierte | `if` hardcodeado o `UPDATE` directo (sin auditoría ni reversión) | 004 |
| **`Decimal` + `ROUND_HALF_UP`** | Exacto para dinero; `Decimal(str(0.12))` evita el error binario | `float64`; `round()` de Python (HALF_EVEN) | 005 |
| **Rangos configurables** | Resuelve la inconsistencia "calificaciones 0–100" sin inventar datos | Ignorar el requisito o fabricar una columna | 006 |

Otros detalles de diseño que conviene poder explicar:
- Las **columnas de partición no se repiten dentro del archivo** (convención Hive). Si se repitieran, Glue/Athena reportarían columnas duplicadas.
- Las **columnas de auditoría** (`puerto_destino_original`, `costo_usd_original`, `regla_aplicada`) se escriben siempre, con el flag encendido o apagado, para que el esquema Parquet no cambie entre ejecuciones.
- Las **marcas de tiempo** se escriben en milisegundos (`coerce_timestamps="ms"`), compatibles con Athena.
- **Logging** con `logging` (INFO para el flujo y WARNING por cada registro en cuarentena). Fuera del resumen final JSON del CLI no hay `print`.

## Evidencia local (S3 simulado con moto)

`python tareas.py etl-local` (salida completa en `evidencias/fase2_etl_local.txt`):

```text
INFO etl.extract: CSV leído: data/raw/operaciones_logisticas.csv (6 filas, 14 columnas)
INFO etl.transform: Transformación: 5 válidos, 1 a cuarentena
WARNING etl.transform: Cuarentena OP-2026-006: peso_kg fuera de rango (-500.0; permitido > 0 y <= 32500); estado_actual no válido ('DESCONOCIDO')
INFO etl.reglas: Regla bloqueo_buenaventura_2026 inactiva (feature flag apagado): sin cambios
INFO etl.load: Escrito s3://bucket-demo-local/curated/operaciones/anio_arribo=2026/mes_arribo=8/part-0000.parquet (5 filas, 11528 bytes)
INFO etl.load: Escrito s3://bucket-demo-local/quarantine/operaciones/lote=6ae241aa32e9/part-0000.parquet (1 filas, 9829 bytes)
INFO etl.pipeline: Fin del pipeline: 6 leídos, 5 válidos, 1 en cuarentena, 0 redirigidos
INFO etl: Prueba de idempotencia: segunda ejecución con los mismos datos
INFO etl: Idempotencia: 2 objetos tras la 1.a ejecución, 2 tras la 2.a, ETags iguales=True
```

Con la regla activa (`python -m etl --local --hotfix`, en `evidencias/fase2_etl_local_hotfix.txt`) se redirigen **2** operaciones. El Parquet releído desde S3 (`evidencias/fase2_esquema_parquet.txt`) confirma el esquema y los valores:

```text
costo_usd: decimal128(12, 2)      fecha_arribo: timestamp[ms]      compresion=SNAPPY
id_operacion estado_actual puerto_destino costo_usd puerto_destino_original costo_usd_original regla_aplicada
 OP-2026-001     ENTREGADO   BUENAVENTURA   1500.00            BUENAVENTURA            1500.00            NaN
 OP-2026-002   EN TRANSITO         TUMACO   2352.00            BUENAVENTURA            2100.00 bloqueo_buenaventura_2026
 OP-2026-003        ADUANA      CARTAGENA   3400.00               CARTAGENA            3400.00            NaN
 OP-2026-004     RETRASADO         TUMACO   1848.00            BUENAVENTURA            1650.00 bloqueo_buenaventura_2026
 OP-2026-005   EN TRANSITO      CARTAGENA   1890.00               CARTAGENA            1890.00            NaN
```

**Tests:** 20/20 en verde (`python tareas.py test`). Cubren lectura y nulos, separación 5/1, motivos acumulados, mayúsculas sin alterar IDs, tipos (`Decimal("1500.00")`), particiones, duplicados, no mutación de la entrada, redirección (solo OP-002 y OP-004), auditoría, idempotencia de la regla y de la carga, y el pipeline completo con el flag apagado y encendido. `ruff check` y `ruff format --check` limpios (incluye las reglas de seguridad `S`/bandit).

## Seguridad de la conexión a AWS

- **Sin credenciales en el código ni en el YAML:** `boto3.client("s3")` usa la cadena estándar de credenciales (perfil `AWS_PROFILE`, rol IAM o SSO). El bucket llega por `${S3_BUCKET}` desde `.env`, que no se versiona. Si falta, el pipeline falla temprano con un mensaje claro.
- **Bucket endurecido** (`scripts/aws_preparar.py`): bloqueo total de acceso público, ACL deshabilitadas, cifrado por defecto SSE-S3, versionado, política que rechaza conexiones sin TLS, ciclo de vida (la cuarentena expira a los 90 días) y etiquetas de gobierno.
- **IAM de mínimo privilegio** para el usuario `etl-logistica` (`infra/aws/politica_iam_etl.json`):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    { "Sid": "EscribirYLeerDatosDelPipeline", "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject"],
      "Resource": ["arn:aws:s3:::BUCKET_NAME/curated/operaciones/*",
                   "arn:aws:s3:::BUCKET_NAME/quarantine/operaciones/*"] },
    { "Sid": "ListarSoloPrefijosDelPipeline", "Effect": "Allow",
      "Action": "s3:ListBucket", "Resource": "arn:aws:s3:::BUCKET_NAME",
      "Condition": {"StringLike": {"s3:prefix": ["curated/operaciones*", "quarantine/operaciones*"]}} }
  ]
}
```

  Para **cargar**, el pipeline solo necesita `s3:PutObject` sobre esos dos prefijos. `GetObject` y `ListBucket` existen únicamente para `aws-verificar` y podrían ir en una identidad de lectura aparte. **No** hay `DeleteObject`: el diseño idempotente no lo necesita y por eso un error del pipeline no puede borrar datos.
- En CI/CD se usaría **OIDC** de GitHub Actions hacia un rol IAM (`infra/aws/oidc_github_trust_policy.json`), con cero secretos guardados en GitHub.

## Ejecución contra AWS real

> **Estado: ejecutado el 29-nov-2026 a las 17:21** en `us-east-1`, bucket `roldan-prueba-logistica-8b9219`. Evidencia completa (IDs de cuenta enmascarados) en `docs/entrega/evidencias/fase2_s3.txt`.

**Supuesto declarado (gobierno de cuentas).** La cuenta de trabajo prevista era miembro de una AWS Organization con una *Service Control Policy* que denegaba `s3:CreateBucket`. Una SCP limita la cuenta completa (incluido su root) y prevalece sobre cualquier `Allow` de IAM, así que agregar `AmazonS3FullAccess` al usuario no lo resolvía. Se usó temporalmente la **cuenta de gestión** de la organización, a la que las SCP no aplican, con dos identidades separadas:
- `admin-prueba`: solo prepara la infraestructura (política inline limitada a `roldan-prueba-logistica-*` y al usuario `etl-logistica`).
- `etl-logistica`: sin consola; solo `ListBucket`/`PutObject`/`GetObject` sobre `curated/operaciones/` y `quarantine/operaciones/` (`politica_iam_etl.generada.json`).

En producción la carga iría en una cuenta miembro de una OU de cargas de trabajo, con la SCP ajustada para permitir S3 en los buckets del lago; la cuenta de gestión queda solo para gobierno y facturación.

**Resultado (extracto literal de `fase2_s3.txt`):**

```
Destino: s3://roldan-prueba-logistica-8b9219 con perfil etl-logistica
INFO etl.load: Escrito s3://.../curated/operaciones/anio_arribo=2026/mes_arribo=8/part-0000.parquet (5 filas, 11528 bytes)
INFO etl.load: Escrito s3://.../quarantine/operaciones/lote=6ae241aa32e9/part-0000.parquet (1 filas, 9829 bytes)
INFO etl.pipeline: Fin del pipeline: 6 leídos, 5 válidos, 1 en cuarentena, 0 redirigidos        (ejecuciones 1 y 2, exit=0)

### aws-verificar (relee el Parquet desde S3)
curated/operaciones: 5 filas   -   quarantine/operaciones: 1 filas          exit=0

### Objetos visibles tras dos ejecuciones: exactamente 2
curated/.../part-0000.parquet      11528  "c25eafdb48d5ec8b5a5e88ff48410d38"
quarantine/.../part-0000.parquet    9829  "1afa2f98a61bfb9dbe83bdb1e94fce80"

### Versiones: la 2.a ejecución dejó una versión no actual con el MISMO ETag (mismos bytes)
curated/...     True   "c25eafdb..."   |   curated/...     False  "c25eafdb..."
quarantine/...  True   "1afa2f98..."   |   quarantine/...  False  "1afa2f98..."

Cifrado del objeto: AES256 (SSE-S3)
etl-logistica intenta DeleteObject -> AccessDenied (no tiene s3:DeleteObject)
```

| Criterio | Resultado |
|---|---|
| Conteos 6 / 5 / 1 en las dos ejecuciones | Sí |
| Exactamente 2 objetos visibles tras dos ejecuciones (sin duplicados) | Sí |
| Mismo ETag entre ejecuciones (salida determinista) | Sí |
| Parquet releído desde S3 con 5 y 1 filas | Sí |
| Bucket: bloqueo público ×4, SSE-S3, versionado, ACL off, `DenegarSinTLS`, ciclo de vida, etiquetas | Sí (leído con `s3api get-*`) |
| Usuario del ETL no puede borrar | Sí `AccessDenied` |

Comandos usados (reproducibles):

```powershell
# 1. Perfiles (una vez). Recomendado: SSO con credenciales temporales.
aws configure sso --profile admin-prueba        # o: aws configure --profile admin-prueba
aws configure --profile etl-logistica           # usuario sin consola, con la política mínima de arriba

# 2. Bucket endurecido (nombre global único)
python tareas.py aws-preparar --bucket roldan-prueba-logistica-<sufijo> --perfil admin-prueba

# 3. Completar .env (no versionado):  AWS_PROFILE=etl-logistica  AWS_REGION=us-east-1  S3_BUCKET=roldan-prueba-logistica-<sufijo>

# 4. Carga real + verificación (dos veces, para demostrar la idempotencia en S3)
cmd /c "python tareas.py etl-aws > docs\entrega\evidencias\fase2_s3.txt 2>&1"
cmd /c "python tareas.py etl-aws >> docs\entrega\evidencias\fase2_s3.txt 2>&1"
cmd /c "python tareas.py aws-verificar >> docs\entrega\evidencias\fase2_s3.txt 2>&1"
```

Criterios de aceptación de la evidencia: conteos 6/5/1; `aws-verificar` lista **exactamente 2 objetos** después de dos ejecuciones (`curated/.../anio_arribo=2026/mes_arribo=8/part-0000.parquet` con 5 filas y `quarantine/.../lote=.../part-0000.parquet` con 1); capturas de la consola S3 (*Properties*: cifrado y versionado; *Permissions*: bloqueo público). Con el versionado activo, la segunda ejecución crea una versión no actual del mismo objeto (recuperable), no un duplicado visible.

Los controles del bucket se verificaron por CLI (`s3api get-*`, tabla de arriba), que es evidencia reproducible; no se incluyen capturas de consola para no exponer el ID de la cuenta.

Limpieza tras la evaluación: vaciar el bucket (incluidas versiones), borrarlo, desactivar y eliminar las access keys de `admin-prueba` y `etl-logistica`.

## Alternativa: awswrangler + Glue Catalog + Athena

Cuando el lago crezca y Athena se use a diario, la carga se puede reemplazar en `etl/load.py` por:

```python
import awswrangler as wr

wr.s3.to_parquet(
    df=validos, path=f"s3://{bucket}/curated/operaciones/", dataset=True,
    partition_cols=["anio_arribo", "mes_arribo"], mode="overwrite_partitions",  # idempotente por partición
    compression="snappy", database="logistica", table="operaciones_curadas",    # registra en Glue Catalog
    dtype={"costo_usd": "decimal(12,2)", "costo_usd_original": "decimal(12,2)"},
)
```

Costo de la alternativa: permisos `s3:DeleteObject` (para sobrescribir particiones) y `glue:CreateTable/UpdateTable/BatchCreatePartition`. Sin awswrangler, el mismo resultado se consigue con DDL en Athena sobre los archivos que ya genera el pipeline:

```sql
CREATE EXTERNAL TABLE logistica.operaciones_curadas (
  id_operacion string, contenedor_num string, tipo_carga string, peso_kg double,
  puerto_origen string, puerto_destino string, id_transportista string, nombre_transportista string,
  contacto_transportista string, fecha_arribo timestamp, estado_actual string,
  coordinador_asignado string, bodega_destino string, costo_usd decimal(12,2),
  puerto_destino_original string, costo_usd_original decimal(12,2), regla_aplicada string)
PARTITIONED BY (anio_arribo int, mes_arribo int)
STORED AS PARQUET
LOCATION 's3://<bucket>/curated/operaciones/'
TBLPROPERTIES ('parquet.compression' = 'SNAPPY');

MSCK REPAIR TABLE logistica.operaciones_curadas;   -- o partition projection, que evita mantener particiones

SELECT puerto_origen, sum(costo_usd) AS total_costo, avg(peso_kg) AS promedio_peso
FROM logistica.operaciones_curadas
WHERE anio_arribo = 2026 AND mes_arribo = 8        -- poda de particiones: solo se escanea agosto
GROUP BY puerto_origen;
```

---

## Optimización SQL del historial logístico

**Escenario:** `historial_estado` crece sin parar (append-only) y las consultas se vuelven lentas. **Estrategia:** primero medir, después reescribir, luego indexar, y solo al final cambiar la estructura (particionar y archivar). Ver ADR-007.

### Método

1. **Encontrar** las consultas costosas con `pg_stat_statements` (total y media de tiempo, número de llamadas) y el log de consultas lentas (`log_min_duration_statement`).
2. **Diagnosticar** cada una con `EXPLAIN (ANALYZE, BUFFERS)`: tipo de acceso (Seq Scan / Index Scan), `Rows Removed by Filter`, `Buffers` (páginas leídas, la métrica más estable), `Sort Method: external merge` (desborde a disco) y diferencias entre filas estimadas y reales (estadísticas viejas).
3. **Aplicar una técnica a la vez y volver a medir.**

### Benchmark real: 1 000 000 de eventos (PostgreSQL 16, Docker)

`sql/04_optimizacion.sql` genera 1 M de filas con `generate_series` (~100 000 operaciones, 24 meses, 97 MB) en un esquema propio (`optimizacion`) y mide antes y después. Es una sola ejecución con caché caliente: los tiempos varían entre corridas, pero el tipo de plan y los buffers no. Salida completa en `evidencias/fase2_explain.txt`.

| # | Consulta | Antes | Después | Técnica |
|---|---|---|---|---|
| Q1 | Historial de una operación (`WHERE id_operacion = ? ORDER BY fecha_evento DESC LIMIT 20`) | **27.0 ms**, Parallel Seq Scan, 12 460 buffers, 999 990 filas descartadas | **0.12 ms**, Bitmap Index Scan en `ix_hist_operacion_fecha`, 13 buffers | Índice compuesto `(id_operacion, fecha_evento DESC)` |
| Q2a | Eventos de un mes con `date_trunc('month', fecha_evento) = ...` | 52.0 ms, Seq Scan | **57.4 ms, sigue en Seq Scan** aunque existe el índice | Ninguna: la consulta **no es sargable** |
| Q2b | El mismo filtro como rango `fecha_evento >= '2026-08-01' AND < '2026-09-01'` | 26.7 ms, Seq Scan, 12 346 buffers | **5.1 ms**, Bitmap Heap Scan con BRIN, 550 buffers | Reescritura sargable + **BRIN** |
| Q2b' | Rango sargable sobre la tabla **particionada** | n/a | **4.7 ms**, solo lee `historial_estado_p2026_08` (525 buffers) | Particionado mensual (*partition pruning*) |
| Q2a' | No sargable sobre la tabla particionada | n/a | 73 ms, recorre **las 24 particiones** | El particionado no salva una consulta mal escrita |
| Q3 | Página 18 001 con `OFFSET 900000 LIMIT 50` | **111.2 ms**, lee y descarta 900 050 filas, 13 574 buffers | **0.075 ms**, `WHERE id_historial > :ultimo_id ORDER BY id_historial LIMIT 50`, 8 buffers | Paginación **keyset** |
| Q4 | Tablero: eventos y operaciones por mes y estado (`GROUP BY` sobre 1 M) | **2 520 ms**, sort externo de 29 MB a disco | **0.024 ms** leyendo la vista materializada (refresco: 2.1 s, fuera de línea) | **Vista materializada** + `REFRESH CONCURRENTLY` |

Tamaño de los índices sobre la misma tabla:

| Índice | Tamaño |
|---|---|
| `ix_hist_operacion_fecha` (B-tree compuesto) | 39 MB |
| B-tree equivalente en `fecha_evento` (creado solo para comparar) | 21 MB |
| **`ix_hist_fecha_brin` (BRIN en `fecha_evento`)** | **32 kB** (unas 670 veces más pequeño) |

### Técnicas y justificación

1. **Índice compuesto `(id_operacion, fecha_evento DESC)`.** La columna de igualdad va primero y la de orden después, así que resuelve `WHERE` + `ORDER BY` + `LIMIT` sin recorrer la tabla. En la medición real el planificador eligió *Bitmap Index Scan* + `Sort` (unas 10 filas por operación: ordenar 10 filas en memoria es más barato que un *Index Scan* ordenado); con cientos de filas por operación pasaría a *Index Scan* ya ordenado, sin `Sort`. En el plan, "Rows Removed by Filter" es un promedio **por worker** (×3 en el *Parallel Seq Scan*). Variante: `INCLUDE (id_estado, usuario)` para *index-only scan*. Costo: cada índice encarece los `INSERT`, por eso solo se crean los que sirven a consultas medidas.
2. **BRIN en `fecha_evento`.** El historial es append-only, así que el orden físico coincide con el temporal y BRIN guarda solo el mínimo y el máximo por bloque de páginas: 32 kB frente a 21 MB. Limitación: si llegan cargas históricas desordenadas o hay UPDATE masivos, la correlación cae y BRIN deja de servir (se vigila con `pg_stats.correlation`; en ese caso, B-tree).
3. **Consultas sargables.** Una función sobre la columna (`date_trunc`, `EXTRACT`, `CAST`, `lower()`) impide usar el índice: Q2a no mejora nada con índices. La regla es dejar la columna sola y transformar la constante (`fecha >= :inicio AND fecha < :fin`). Con `timestamptz`, además, `date_trunc` depende de la zona horaria y ni siquiera admite un índice de expresión.
4. **Paginación keyset en lugar de OFFSET.** `OFFSET n` lee y descarta n filas, así que cada página es más lenta que la anterior. Keyset continúa desde el último valor visto (`WHERE (fecha_evento, id_historial) < (:f, :id)` con un índice que lo cubra) y tarda lo mismo en la página 1 y en la 18 001. Contra: no permite "saltar a la página N", algo que en un historial casi nunca se necesita.
5. **Vista materializada para el reporte/tablero.** Precalcula el agregado (2.5 s → 0.02 ms) y se refresca tras cada carga con `REFRESH MATERIALIZED VIEW CONCURRENTLY`, que exige un índice único y no bloquea a los lectores. Contra: los datos tienen la latencia del último refresco, lo que se acepta para indicadores gerenciales.
6. **Particionado por rango mensual** (`PARTITION BY RANGE (fecha_evento)`). Las consultas con fecha leen solo los meses relevantes (Q2b'), y el `VACUUM` y los índices se mantienen por partición. Sobre todo, purgar o archivar un mes pasa a ser `DETACH`/`DROP` instantáneo en lugar de un `DELETE` masivo que genera bloat. Costos que hay que conocer: la PK debe incluir `fecha_evento`; las consultas **sin** fecha tocan todas las particiones (Q1 conviene acotarla a una ventana, como en la última consulta del script); y hay que crear las particiones futuras (job mensual o `pg_partman`). Con 1 M de filas el BRIN ya da casi el mismo tiempo, así que el particionado se justifica por **mantenimiento y volumen** (decenas o cientos de millones), no por velocidad a esta escala.
7. **Mantenimiento: `VACUUM`/`ANALYZE`.** Las estadísticas al día evitan planes malos, y `VACUUM` recupera filas muertas y mantiene el *visibility map* (necesario para *index-only scans*). En tablas grandes el disparador por defecto (20 % de filas muertas) es demasiado tardío; por eso se ajusta por tabla: `autovacuum_vacuum_scale_factor = 0.01` y `autovacuum_analyze_scale_factor = 0.005`. Si el sort desborda a disco (Q4), se ajusta `work_mem` por sesión del reporte, no de forma global.
8. **Archivado frío a S3.** `ALTER TABLE ... DETACH PARTITION historial_estado_p2025_01 CONCURRENTLY` (ejecutado en el script: la tabla caliente bajó de 1 000 000 a 957 486 filas sin bloquear lecturas). Después se exporta a `s3://<bucket>/archive/historial_estado/anio=2025/mes=1/` en Parquet (en RDS con `aws_s3.query_export_to_s3`, o con el mismo `etl.load`), se verifica el conteo en Athena, se hace `DROP` de la partición y una regla de ciclo de vida la pasa a Glacier Instant Retrieval. El histórico sigue siendo consultable con Athena por centavos.

**Orden recomendado en producción:** `pg_stat_statements` → reescritura sargable + keyset → índice compuesto + BRIN → `ANALYZE` y autovacuum por tabla → vista materializada para el reporte → particionado mensual cuando el volumen o las purgas lo pidan → archivado frío. Escalar hardware o agregar réplicas de lectura viene después, porque no corrige un plan malo.

---

# Fase 3: Reportería avanzada con Jaspersoft (25 %)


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

## Fuente de datos: vista `vw_reporte_costos_maritimos`

`sql/05_vista_reporte.sql` une `operacion` con `puerto` (nombre del origen), `estado_operacion` (código en MAYÚSCULAS), `tipo_carga` y `transportista`. Expone exactamente las 9 columnas que usa el reporte: `puerto_origen, estado_actual, id_operacion, contenedor_num, tipo_carga, peso_kg, costo_usd, fecha_arribo, nombre_transportista`.

- Se puede re-ejecutar (`CREATE OR REPLACE VIEW`) y los alias coinciden con los `$F{}` del JRXML.
- `costo_usd` y `peso_kg` son `NUMERIC` → `java.math.BigDecimal` en Jasper (dinero exacto, nunca `Double`).
- Crea `rol_reporte_lectura` (sin login), que solo tiene `SELECT` sobre la vista: es el rol que usaría el data source del servidor.
- OP-2026-006 no aparece porque nunca entró a la capa curada (cuarentena de la Fase 2).
- **Supuesto (costura ETL → BD del reporte):** en esta prueba la BD se siembra con `sql/02_datos.sql`, cuyos valores son la salida curada de la ETL (5 operaciones, textos en MAYÚSCULAS, `NUMERIC(12,2)`), escritos como `INSERT ... ON CONFLICT DO NOTHING` para que la demo sea reproducible sin AWS. No hay todavía un *loader* automático del Parquet a PostgreSQL. En producción sería un paso más del pipeline: `COPY` desde el Parquet curado (psycopg) a una tabla de *staging* y `MERGE` a `operacion`, o leer el Parquet directamente con Athena JDBC (ADR-012, opción 3). Así la regla de negocio tendría una sola fuente de verdad: la ETL.
- ¿Por qué una vista y no los JOIN dentro del JRXML, o Athena? Ver ADR-012.

## Diseño del reporte

### Maqueta del layout (A4 horizontal)

```text
+--------------------------------------------------------------------------------------------+
| TITLE   Indicadores de Costos de Operación Marítima                                        |
|         Roldán Logistics - Costo y peso por puerto de origen y estado de la operación      |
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
| PAGE FOOTER   Indicadores ... - Fuente: vw_reporte_costos_maritimos        Página 1 de 1   |
+--------------------------------------------------------------------------------------------+
| NO DATA   (sustituye todo si no hay filas) título + filtro + "No hay operaciones que cumplan el filtro" |
(*) evaluationTime="Group": el conteo se pinta cuando el grupo termina.
```

### Decisiones del JRXML

| Elemento | Cómo está | Por qué |
|---|---|---|
| Consulta | `SELECT ... FROM vw_reporte_costos_maritimos WHERE $X{IN, estado_actual, EstadoFiltro} ORDER BY puerto_origen, estado_actual, id_operacion` | Los grupos son **cortes de control**: Jasper abre un grupo nuevo cada vez que cambia la expresión. Sin `ORDER BY`, un puerto aparecería varias veces |
| Grupos | `grp_puerto_origen` (`$F{puerto_origen}`) y, dentro, `grp_estado` (`$F{estado_actual}`), ambos con encabezado y pie, y `keepTogether`. El de puerto repite su encabezado en cada página | Responde a "agrupar visualmente por puerto y estado" |
| `$V{TOTAL_COSTO}` | `BigDecimal`, `calculation="Sum"` de `$F{costo_usd}`, `resetType="Group" resetGroup="grp_puerto_origen"` | `resetType` define **cuándo vuelve a cero**. Con `Report` acumularía de un puerto al siguiente |
| `$V{PROMEDIO_PESO}` | `Average` de `$F{peso_kg}`, mismo reinicio | Promedio por puerto |
| Subtotales por estado | `TOTAL_COSTO_ESTADO`, `PROMEDIO_PESO_ESTADO`, `CANT_OPERACIONES_ESTADO` (reinicio en `grp_estado`) | Lectura gerencial dentro de cada puerto |
| Totales generales | `TOTAL_COSTO_GENERAL` y `PROMEDIO_PESO_GENERAL` con reinicio por reporte, en el *summary* | Una variable por grupo en el *summary* solo muestra el último puerto. El promedio general se calcula sobre **todas las filas**, no como promedio de promedios |
| `evaluationTime` | Conteo de operaciones en el **encabezado** del puerto con `evaluationTime="Group"`. "Página X de **Y**" con `evaluationTime="Report"` | `evaluationTime` define **cuándo se pinta** el campo. En un encabezado, el valor aún no está completo |
| Formatos | Moneda `'USD '#,##0.00`, peso `#,##0.00 kg`, fechas `dd/MM/yyyy`. La fecha de generación usa la zona del servidor (`REPORT_TIME_ZONE`; en la demo, `TZ=America/Bogota` en el contenedor) | Dos decimales, separador de miles, unidad visible. Se descartó `$` (símbolo según `REPORT_LOCALE`): en un servidor con locale es_CO imprimiría "$", que en Colombia es el peso, ambiguo para un reporte en dólares |
| Estilos | `Base` (por defecto), `Titulo`, `Subtitulo`, `EncabezadoColumna`, `GrupoPuerto`, `GrupoEstado`, `Detalle` (filas alternas con `conditionalStyle`), `Subtotal`, `TotalPuerto`, `TotalGeneral`, `Nota` | Cambiar la identidad visual en un solo lugar |
| Filtro visible | El subtítulo imprime los estados recibidos | El PDF exportado deja constancia del filtro con que se generó |
| Sin datos | `whenNoDataType="NoDataSection"` + banda `noData` | Un PDF vacío confunde; este explica que el filtro no devolvió filas (probado: `evidencias/fase3_nodata.txt`) |

Formato **6.x** (XSD clásico), no el formato 7 (`<element kind=...>`): ver ADR-014 y la sección 6.

## Parámetro `$P{EstadoFiltro}` e input control

```xml
<parameter name="EstadoFiltro" class="java.util.Collection" nestedType="java.lang.String" isForPrompting="true">
    <defaultValueExpression><![CDATA[java.util.Arrays.asList("EN TRANSITO", "ADUANA")]]></defaultValueExpression>
</parameter>
```

- `$X{IN, estado_actual, EstadoFiltro}` genera `estado_actual IN (?, ?)` con parámetros enlazados. No hay `$P!{}` (sustitución literal, que abriría la puerta a la inyección SQL). Así se permite elegir **uno o los dos** estados (ADR-013).
- **El desplegable no vive en el JRXML.** En JasperReports Server se crea, dentro de la *Report Unit* `/reports/logistica/costos_operacion_maritima`, un **input control** con ID `EstadoFiltro` (debe coincidir con el nombre del parámetro), con estas características:
  - tipo *Multi-select List of Values*;
  - lista de valores `EN TRANSITO` y `ADUANA` (etiqueta = valor, sin tildes, igual que en la BD);
  - **obligatorio** (*Mandatory*), visible, con ambos marcados por defecto.
- Hay un riesgo conocido: con una colección vacía o nula, `$X{IN}` **no filtra** y devuelve todos los estados. Se cubre en tres capas: el valor por defecto del JRXML, el control obligatorio en el servidor y la lista blanca en el backend (sección 5).
- Publicación: desde Jaspersoft Studio (*Repository Explorer → Publish*) o por REST (`PUT /jasperserver/rest_v2/resources/reports/logistica/costos_operacion_maritima` con el JRXML, la referencia al data source y el input control).

## Validación (tres capas, independientes de quien escribió el JRXML)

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

## Integración segura con la REST API de JasperReports Server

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
| **Reportes pesados** | `POST /rest_v2/reportExecutions` con `async: true` → `requestId`; *polling* a `GET .../reportExecutions/{requestId}/status` hasta `ready`; descarga en `GET .../reportExecutions/{requestId}/exports/{exportId}/outputResource`. La ejecución vive en la sesión de Jasper: se reutiliza la misma cookie. El usuario ve "en proceso" en vez de esperar con la conexión abierta |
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

## Compatibilidad: JasperReports 7 frente a 6.x

- JasperReports 7 cambió el formato del JRXML: ya no usa el XSD `http://jasperreports.sourceforge.net/jasperreports` y pasa a elementos genéricos (`<element kind="textField">`). Un JRXML en formato 7 **no compila** en una librería 6.x.
- Este reporte está en formato **6.x** y compila con JasperReports 6.21.3 (`python tareas.py jrxml`). Jaspersoft Studio 7 lo puede abrir y convertir, pero después de guardarlo en formato 7 ya no sirve en 6.x. Por eso el archivo fuente se mantiene con un Studio 6.x (o se edita como XML) mientras el servidor sea 6.x; cualquier conversión se valida de nuevo con `python tareas.py jrxml` antes de publicarla.
- **Supuesto a confirmar con el evaluador:** la versión de su JasperReports Server o Studio. Si fuera 7, basta convertir el archivo con Studio y validar cambiando `jasperreports.version` en `scripts/validar_jrxml/pom.xml`.

## Equivalencias con Power BI Report Builder (paginado)

| Jaspersoft | Power BI Report Builder |
|---|---|
| Grupos `grp_puerto_origen` → `grp_estado` | Grupos de filas anidados del *tablix* (encabezado y pie de grupo) |
| `$V{TOTAL_COSTO}` (Sum, reinicio por grupo) / `Average` | `=Sum(Fields!costo_usd.Value, "grp_puerto_origen")` / `=Avg(...)` con ámbito de grupo |
| `$P{EstadoFiltro}` (Collection) + `$X{IN}` | Parámetro **multivalor** + `WHERE estado_actual IN (@EstadoFiltro)` |
| Input control en JasperReports Server | Valores disponibles y predeterminados del parámetro |
| REST `rest_v2/reports` / `reportExecutions` | API REST `ExportToFile` + consulta de estado (asíncrona). Requiere capacidad **Premium/Fabric o Embedded** |

# Fase 4: Gobierno de proyectos, Git y Scrum (25 %)


## Resumen

| Requisito | Respuesta | Evidencia |
|---|---|---|
| Estrategia de ramas en GitHub | GitFlow ligero: `main` (producción, tags semver), `develop` (integración), `feature/*`, `hotfix/*` y `release/*` opcional | Sección 1, ADR-016 |
| Calidad en producción vía Pull Requests | Ruleset en `main`/`develop`, CI obligatorio (ruff, pytest, gitleaks, pip-audit, compilación JRXML), aprobaciones con CODEOWNERS, conventional commits, plantilla de PR | Sección 2, `.github/`, ADR-018 |
| Hotfix Buenaventura→Tumaco sin afectar al equipo Jaspersoft | Rama `hotfix/redireccion-tumaco` desde `main` (v1.0.0) → `main` con tag `v1.0.1` → back-merge a `develop`. **Ejecutado de verdad en este repositorio** | Sección 3, `evidencias/fase4_git_log.txt` |
| Regla configurable, auditada, idempotente, que excluye ENTREGADO | Feature flag en `config/pipeline.yaml` (ETL) + `sql/06_hotfix_tumaco.sql` (BD del reporte) con auditoría y reversión `sql/07` | `evidencias/fase4_*.txt`, ADR-017 |
| Gestión Scrum (Daily, PO, 24 h frente a 4 días) | Expedite fuera del sprint con DoD completa; el Sprint Goal se mantiene; negociación con PO y SM justo después de la Daily | Sección 4 |

Resultado verificado con el flag activo: solo **OP-2026-002 (2100.00 → 2352.00)** y **OP-2026-004 (1650.00 → 1848.00)**. OP-2026-001 (ENTREGADO) se queda en Buenaventura con 1500.00, y OP-2026-006 sigue en cuarentena, sin recalcularse.

---

## Estrategia de ramas (GitFlow ligero)

| Rama | Nace de | Se integra en | Vida | Protección |
|---|---|---|---|---|
| `main` | — | — | Permanente. Es **producción**: cada merge lleva un tag semver | Solo vía PR, 2 aprobaciones (una de CODEOWNERS), CI en verde, sin force-push ni borrado |
| `develop` | `main` | `main` (release) | Permanente. Integración del sprint | Solo vía PR, 1 aprobación, CI en verde |
| `feature/<historia>` | `develop` | `develop` (squash) | 1 a 3 días | Ninguna. Se borra al integrarse |
| `hotfix/<incidente>` | `main` (último tag) | `main` (merge commit + tag PATCH) **y** `develop` (back-merge) | Horas | Igual que `main` |
| `release/x.y` (opcional) | `develop` | `main` + `develop` | Solo si hay que estabilizar mientras `develop` sigue avanzando | Igual que `main` |

Estrategia general con el caso del enunciado: los analistas trabajan en `feature/reporte-costos` mientras llega el hotfix.

```mermaid
gitGraph
  commit id: "inicial"
  branch develop
  checkout develop
  commit id: "sprint 3: ETL"
  branch feature/reporte-costos
  checkout feature/reporte-costos
  commit id: "JRXML grupos"
  checkout main
  merge develop id: "release" tag: "v1.0.0"
  branch hotfix/redireccion-tumaco
  checkout hotfix/redireccion-tumaco
  commit id: "fix: regla Tumaco"
  checkout main
  merge hotfix/redireccion-tumaco id: "hotfix" tag: "v1.0.1"
  checkout develop
  merge hotfix/redireccion-tumaco id: "back-merge"
  checkout feature/reporte-costos
  merge develop id: "actualiza con develop"
  commit id: "JRXML totales"
  checkout develop
  merge feature/reporte-costos id: "PR squash"
```

### Por qué GitFlow ligero y no trunk-based (ADR-016)

| Criterio | Trunk-based | GitFlow ligero (elegido) |
|---|---|---|
| Trabajo en paralelo (pipeline y reporte Jaspersoft) | Todo convive en `main`. Un JRXML a medias no se puede "apagar" con un flag | Cada frente en su `feature/*`, sin tocar producción |
| Despliegues | Continuos: cada commit a `main` es desplegable | **Controlados**: el PO aprueba cada release, y un cambio de costos tiene impacto financiero |
| Urgencias | Se corrige en `main` y se despliega, pero `main` también lleva lo que entró ayer | `hotfix/*` sale del último tag y lleva **solo** el arreglo |
| Requisitos de madurez | CI/CD y feature flags en todo el código | CI en PR. Basta con los flags de las reglas de negocio |
| Riesgo principal | Romper producción con trabajo incompleto | Olvidar el back-merge y divergencia de ramas. Se mitiga con la plantilla de PR y con releases cada sprint |

Trunk-based es el destino natural cuando el equipo tenga CD. Hoy el negocio exige aprobar cada salida y hay dos frentes en paralelo, así que separar `main` de `develop` cuesta poco y da mucho control.

### Convenciones

- **Nombres de rama:** `feature/<historia>`, `fix/<tema>`, `hotfix/<incidente>`, `docs/<tema>`.
- **Conventional commits:** `feat(etl): ...`, `fix(datos): ...`, `docs(fase4): ...`, `chore: ...`. El tipo define el incremento semver y permite generar el changelog.
- **Semver con tags anotados en `main`:** MAJOR para cambios incompatibles en el esquema o el contrato (Parquet, vista, parámetros del JRXML), MINOR para funcionalidad nueva compatible y PATCH para correcciones (este hotfix: `v1.0.0 -> v1.0.1`).

## Calidad del código que llega a producción vía Pull Requests

1. **Ruleset (branch protection) en `main` y `develop`:** PR obligatorio y nada de push directo, force-push ni borrado. Además: checks de estado requeridos, rama actualizada con la base antes del merge, conversaciones resueltas, *dismiss stale approvals* cuando llegan commits nuevos; en `main`, solo merges desde `develop`, `release/*` o `hotfix/*`.
2. **CI obligatorio** (`.github/workflows/ci.yml`, ya versionado, con `permissions: contents: read`):
   - `calidad-python`: `ruff check` + `ruff format --check` (con reglas bandit de seguridad), **golden tests** con `pytest` (S3 simulado con moto, sin credenciales) y `pip-audit`.
   - `secretos`: gitleaks sobre todo el historial.
   - `reporte-jrxml`: compila el JRXML con JasperReports 6.21 y verifica los requisitos del enunciado (grupos, `$V{TOTAL_COSTO}`, `$P{EstadoFiltro}`).
3. **Revisiones requeridas:** 1 aprobación en `develop` y 2 en `main`, una de ellas de **CODEOWNERS** según la ruta. Ejemplo con equipos de GitHub (el repositorio de la prueba tiene un único dueño):
   ```text
   /src/  /config/   `equipo-datos`        # pipeline y reglas de negocio
   /sql/             `equipo-datos` `dba`  # esquema y scripts de datos
   /reports/         `equipo-reportes`     # JRXML (analistas Jaspersoft)
   /.github/         `lider-tecnico`       # CI y reglas del repositorio
   ```
   Un cambio en `config/pipeline.yaml`, como el flag del hotfix, exige la revisión del equipo de datos aunque el PR lo abra otra persona.
4. **Plantilla de PR** (`.github/pull_request_template.md`): qué cambia y por qué (con enlace a la historia o al incidente), tipo, evidencia (tests, ruff, JRXML), **impacto en datos** (filas afectadas) y **plan de reversión**. Un PR de datos sin reversión no se aprueba.
5. **Estrategia de merge (ADR-018):** squash para `feature -> develop` (un commit por historia, con el título del PR como conventional commit) y merge commit (`--no-ff`) para `develop -> main`, `hotfix -> main` y el back-merge. Así se conserva el vínculo entre ramas y es posible hacer `git revert -m 1` de un release completo.
   - *En este repositorio* todas las integraciones se hicieron con `--no-ff`. Sin GitHub no hay PR que registre el flujo, y el merge commit es la única evidencia de qué rama entró, cuándo y por qué. Por eso el `git log --graph` de la sección 3 muestra la estrategia tal cual.
6. **Seguridad de la cadena:** pre-commit en local (gitleaks, ruff, detección de llaves), Dependabot (pip, Actions, Maven, docker-compose), secret scanning con push protection y permisos de Actions en solo lectura (`docs/seguridad.md`).

## Hotfix Buenaventura→Tumaco

### Diagnóstico previo: el flag no se puede encender en el YAML versionado

La regla ya existía desde la Fase 2 (ADR-004) como feature flag apagado. Antes de tocar nada, se probó a poner `activa: true` en `config/pipeline.yaml`:

```text
E       assert 2 == 0
tests\test_load_pipeline.py:45: AssertionError
FAILED tests/test_load_pipeline.py::test_pipeline_end_to_end - assert 2 == 0
1 failed, 19 passed in 1.59s
```

El golden test `test_pipeline_end_to_end` especifica que **el valor por defecto del repositorio es "apagado"**. Los tests son la especificación y no se modifican, así que el hotfix (ADR-017) quedó así:

- **ETL:** el YAML versionado sigue con `activa: false` y producción activa el flag al ejecutar `python tareas.py etl-aws --hotfix`. El cambio de código consistió en que `etl-aws` reenvíe `--hotfix`. Antes lo ignoraba, y por eso no había forma de activar la regla en producción. Los dos estados del flag están cubiertos por tests: `test_regla_inactiva_no_cambia_datos` y `test_pipeline_con_hotfix_activo`.
- **BD del reporte:** `sql/06_hotfix_tumaco.sql`. Una transacción guarda en `ajuste_regla_negocio` (append-only) el puerto y el costo **originales** y después actualiza `operacion`. Un índice único parcial impide dos ajustes vigentes de la misma regla para la misma operación, de modo que no puede haber recargo doble. Un bloque de controles aborta todo si el impacto no es exactamente el analizado (2 operaciones, 0 entregadas, 0 descuadres). La reversión, `sql/07_revertir_hotfix_tumaco.sql`, restaura los valores auditados.

### Comandos del flujo en un equipo con GitHub

```bash
# 1) Partir de producción actualizada (NO de develop: develop trae trabajo del sprint sin terminar)
git switch main && git pull --ff-only          # equivalente clásico: git checkout main && git pull
git switch -c hotfix/redireccion-tumaco        # equivalente: git checkout -b hotfix/redireccion-tumaco

# 2) Cambio mínimo + evidencia, en commits pequeños (conventional commits)
git add sql/06_hotfix_tumaco.sql sql/07_revertir_hotfix_tumaco.sql
git commit -m "fix(datos): redirigir Buenaventura->Tumaco con recargo del 12 % en la BD del reporte"
git add tareas.py config/pipeline.yaml docs/adr/017-*.md
git commit -m "fix(etl): activar la redirección en producción con etl-aws --hotfix"
python tareas.py test lint jrxml               # lo mismo que correrá el CI

# 3) Publicar la rama y abrir el PR contra main (plantilla: impacto en datos + reversión)
git push -u origin hotfix/redireccion-tumaco
gh pr create --base main --title "fix: redirección Buenaventura->Tumaco (+12 %)" --label hotfix

# 4) Tras CI en verde y 2 aprobaciones: merge commit (no squash) y tag PATCH
git switch main && git pull --ff-only
git merge --no-ff hotfix/redireccion-tumaco    # o el botón "Create a merge commit" del PR
git tag -a v1.0.1 -m "v1.0.1: hotfix redirección Buenaventura->Tumaco con recargo del 12 %"
git push origin main v1.0.1

# 5) Back-merge a develop (PR hotfix -> develop) para que el próximo release no lo pierda
git switch develop && git pull --ff-only
git merge --no-ff hotfix/redireccion-tumaco
git push origin develop
git branch -d hotfix/redireccion-tumaco && git push origin --delete hotfix/redireccion-tumaco
```

### Cómo se actualiza el equipo de Jaspersoft sin interrupción

Los analistas nunca se detienen: su rama `feature/reporte-costos` sale de `develop` y el hotfix no la toca. Cuando les convenga (por ejemplo, al terminar lo que tienen entre manos), traen el back-merge de una de estas dos formas:

```bash
git switch feature/reporte-costos
git fetch origin

# Opción A: rama de una sola persona. Historia lineal y PR limpio
git rebase origin/develop
python tareas.py jrxml reporte-pdf --hotfix   # el reporte ya muestra SHANGHAI 2,352.00
git push --force-with-lease                   # nunca --force a secas

# Opción B: rama compartida por varios analistas. No reescribe historia
git merge origin/develop
git push
```

- **Conflictos esperables:** ninguno en `reports/*.jrxml`, porque el hotfix no los modifica. El único archivo en común es el PDF generado (`entregables/reporte_costos_maritimos.pdf`), que es binario. Si choca, no se resuelve a mano: se regenera con `python tareas.py reporte-pdf --hotfix`. Lección aprendida: los artefactos generados solo deberían versionarse en el release.
- **Lo que sí cambia para ellos:** cambian los datos y no el diseño. Los totales por `puerto_origen` de las operaciones redirigidas suben un 12 %: SHANGHAI pasa de 2,100.00 a 2,352.00 con el filtro por defecto, y ROTTERDAM pasa de 3,150.00 a 3,348.00 si el filtro incluye RETRASADO y ENTREGADO. Sus pruebas de aceptación tienen que usar los valores nuevos (`verificar-reporte --hotfix`).

### Lo que se ejecutó en este repositorio (local, sin remoto ni push)

Secuencia real: integración `--no-ff` de `feature/fase2`, `feature/fase1`, `feature/fase3` y `fix/tareas` en `develop` (sin conflictos: las ramas no compartían archivos), alineación del patrón de contenedor ETL↔BD (`fix/patron-contenedor`), release `develop -> main` con tag `v1.0.0`, y luego el hotfix:

```bash
git switch -c hotfix/redireccion-tumaco main               # desde v1.0.0
# 3 commits fix: (datos, etl, reporte); pre-commit (gitleaks, ruff, whitespace) en cada uno
git switch main && git merge --no-ff hotfix/redireccion-tumaco
git tag -a v1.0.1 -F <mensaje>
git switch develop && git merge --no-ff hotfix/redireccion-tumaco   # back-merge
```

`git log --graph --oneline --all --decorate`, **pegado literal** antes del commit de esta documentación (`evidencias/fase4_git_log.txt`):

```text
*   3340d42 (HEAD -> docs/fase4, develop) Merge hotfix/redireccion-tumaco en develop (back-merge de v1.0.1)
|\
| | *   736fbe5 (tag: v1.0.1, main) Merge hotfix/redireccion-tumaco: redirección Buenaventura->Tumaco (+12 %)
| | |\
| | |/
| |/|
| * | 7ac9b64 (hotfix/redireccion-tumaco) fix(reporte): regenerar el PDF de costos con el hotfix Tumaco aplicado
| * | 7cbe137 fix(etl): activar la redirección en producción con etl-aws --hotfix
| * | 0521a2a fix(datos): redirigir Buenaventura->Tumaco con recargo del 12 % en la BD del reporte
| |/
| *   c77569d (tag: v1.0.0) Merge develop: release v1.0.0 (Fases 1, 2 y 3 integradas)
| |\
| |/
|/|
* |   8f482e3 Merge fix/patron-contenedor: patrón ISO 6346 igual en ETL y BD
|\ \
| * | 35e5dfd (fix/patron-contenedor) fix(config): alinear patrón de contenedor con el CHECK ISO 6346 de la BD
|/ /
* |   254bfbb Merge fix/tareas: ocultar la clave de PostgreSQL y reenviar --hotfix
|\ \
| * | 8bdf143 (fix/tareas) fix(tareas): ocultar la clave de PostgreSQL en consola y reenviar --hotfix
| |/
* |   bc0a6c9 Merge feature/fase3: reporte JRXML de costos marítimos e integración REST
|\ \
| * | c4e1f86 (feature/fase3) feat(reporte): JRXML de costos marítimos con filtro por estado e integración REST
* | | 8065441 Merge feature/fase1: modelo 3NF, DDL re-ejecutable y demo ACID
|\| |
| * | 9de636d (feature/fase1) feat(modelo): modelo 3NF con historial, DDL re-ejecutable y demo ACID en PostgreSQL
| |/
* |   d520454 Merge feature/fase2: pipeline ETL CSV->Parquet en S3 y optimización SQL
|\ \
| |/
|/|
| * fd6a068 (feature/fase2) docs(fase2): evidencia de carga real a S3 con idempotencia y mínimo privilegio
| * 6f51e51 feat(etl): pipeline CSV->Parquet en S3 con cuarentena, hotfix configurable y optimización SQL
|/
* 3e4ca55 chore: estructura inicial
```

El mismo historial como `gitGraph` (los ids son los hashes reales):

```mermaid
gitGraph
  commit id: "3e4ca55 inicial"
  branch develop
  checkout develop
  branch feature/fase2
  checkout feature/fase2
  commit id: "6f51e51 feat(etl)"
  commit id: "fd6a068 docs(fase2)"
  checkout develop
  branch feature/fase1
  checkout feature/fase1
  commit id: "9de636d feat(modelo)"
  branch feature/fase3
  checkout feature/fase3
  commit id: "c4e1f86 feat(reporte)"
  checkout develop
  branch fix/tareas
  checkout fix/tareas
  commit id: "8bdf143 fix(tareas)"
  checkout develop
  merge feature/fase2 id: "d520454"
  merge feature/fase1 id: "8065441"
  merge feature/fase3 id: "bc0a6c9"
  merge fix/tareas id: "254bfbb"
  branch fix/patron-contenedor
  checkout fix/patron-contenedor
  commit id: "35e5dfd fix(config)"
  checkout develop
  merge fix/patron-contenedor id: "8f482e3"
  checkout main
  merge develop id: "c77569d release" tag: "v1.0.0"
  branch hotfix/redireccion-tumaco
  checkout hotfix/redireccion-tumaco
  commit id: "0521a2a fix(datos)"
  commit id: "7cbe137 fix(etl)"
  commit id: "7ac9b64 fix(reporte)"
  checkout main
  merge hotfix/redireccion-tumaco id: "736fbe5 hotfix" tag: "v1.0.1"
  checkout develop
  merge hotfix/redireccion-tumaco id: "3340d42 back-merge"
```

### Evidencia del resultado

| Capa | Comando | Resultado | Archivo |
|---|---|---|---|
| Golden tests | `python tareas.py test` | **20 passed** en `hotfix/*`, `main` y `develop` (incluye el test de redirección: 2352.00, 1848.00 y OP-001 = 1500.00) | `fase4_tests.txt` |
| ETL (S3 simulado) | `python tareas.py etl-local --hotfix` | `6 leídos, 5 válidos, 1 en cuarentena, 2 redirigidos`; segunda ejecución con los mismos ETag (idempotente) | `fase4_etl_local_hotfix.txt` |
| Parquet curado | lectura de la llave `curated/` | OP-002 TUMACO 2352.00 (original 2100.00), OP-004 TUMACO 1848.00 (original 1650.00), OP-001 BUENAVENTURA 1500.00 sin `regla_aplicada` | `fase4_parquet_hotfix.txt` |
| BD del reporte | `db-sql --archivo 06_hotfix_tumaco.sql` | `UPDATE 2`; re-ejecución `UPDATE 0`; reversión `UPDATE 2` con los originales exactos; re-aplicación `UPDATE 2` | `fase4_hotfix_bd.txt` |
| Reporte PDF | `reporte-pdf --hotfix` + `verificar-reporte --hotfix` | `SHANGHAI: TOTAL_COSTO = 2,352.00` → **CORRECTO**. Con los 4 estados: `ROTTERDAM = 3,348.00` (1,500.00 ENTREGADO sin cambio + 1,848.00) | `fase4_reporte_hotfix.txt` |

El PDF versionado en `entregables/` queda **con el hotfix**, porque representa producción desde v1.0.1. El PDF previo sigue disponible en el tag `v1.0.0` (`git show v1.0.0:entregables/reporte_costos_maritimos.pdf`).

## Gestión Scrum del cambio urgente

### Evaluación del impacto técnico

| Dimensión | Impacto | Cómo se controla |
|---|---|---|
| **Código** | Mínimo: la regla ya existía detrás de un flag (ADR-004). Solo cambia `etl-aws --hotfix` | La configuración cambia, la lógica no. Los tests cubren los dos estados del flag |
| **Datos** | **2 de 6 operaciones**: OP-2026-002 (EN TRANSITO) y OP-2026-004 (RETRASADO). OP-2026-001 queda excluida por estar ENTREGADO y OP-2026-006 está en cuarentena | Auditoría con valores originales; el script aborta si el impacto real no es el analizado |
| **Reporte** | El diseño no cambia, pero los **costos agrupados por puerto de origen** suben: SHANGHAI de 2,100.00 a 2,352.00 (filtro por defecto) y ROTTERDAM de 3,150.00 a 3,348.00 (con todos los estados). El reporte no muestra el destino, así que el cambio de puerto no se ve | Los analistas actualizan sus valores esperados (`verificar-reporte --hotfix`) |
| **Riesgos** | (1) OP-2026-004 es **REFRIGERADO**: ¿Tumaco tiene conexiones *reefer*? (2) Ambigüedad en la base del 12 %. (3) Recargo doble si se re-ejecuta. (4) Olvidar el back-merge. (5) Facturación ya emitida con el costo viejo | (1) y (2): preguntas al negocio *antes* de desplegar. (3) Idempotencia probada. (4) Paso obligatorio en el PR. (5) Avisar a Finanzas |

Estimación: entre medio día y un día de un developer, incluidas revisión, despliegue y verificación. Este hotfix se completó en menos de 2 h porque la regla ya estaba diseñada como configuración. Esa es la razón para modelar las reglas de negocio como datos y no como `if`.

### Roles: qué pasa en la Daily y qué pasa después

- **La Daily es de los developers** (15 min, sobre el avance hacia el Sprint Goal). No es una reunión para negociar alcance. Ahí solo se informa: *"Entró un incidente de negocio. Impacto preliminar: 2 operaciones, la regla ya existe con flag, estimo menos de un día. Propongo que nos quedemos 15 min con el PO después de la Daily"*.
- **Justo después**, en una conversación aparte con el **PO** (dueño del valor y de las prioridades del Product Backlog), el **SM** (facilita y protege el foco, no decide alcance) y los developers implicados:
  - El PO confirma el valor y la urgencia y responde, o consigue respuesta a, las preguntas al negocio.
  - Los **developers** deciden *cómo* hacerlo y si cabe, porque el Sprint Backlog es suyo.
  - Si hay que sacar trabajo del sprint, lo acuerdan PO y developers.

### Opciones que se ponen sobre la mesa

| Opción | Cuándo aplica | Efecto en el sprint |
|---|---|---|
| **(a) Expedite: hotfix fuera del flujo del sprint, con la DoD completa** | Urgencia de producción con alcance pequeño y bien acotado | Consume capacidad que se hace visible en el Sprint Backlog. El Sprint Goal no cambia |
| **(b) Entra al sprint sacando trabajo de esfuerzo equivalente** | Cuando el hotfix no cabe en la holgura | El PO elige qué PBI de menor prioridad vuelve al Product Backlog, **sin romper el Sprint Goal** |
| **(c) Cancelar el sprint** | Solo si el Sprint Goal pierde sentido (por ejemplo, si el negocio cerrara la ruta) | **Solo el PO puede cancelarlo.** No aplica aquí: la automatización del pipeline sigue teniendo sentido |

"Esperar al cierre del sprint dentro de 4 días" no es una opción: el bloqueo es real y cada carga que sale hacia Buenaventura tiene un costo operativo.

### Propuesta concreta (24 h)

Se propone la opción **(a)**: hotfix `v1.0.1` desde `main`, a cargo de un developer de datos. El resto del equipo, incluidos los analistas de Jaspersoft, sigue con el Sprint Goal. Si el hotfix supera 1 día, se pasa a la opción (b) y el PO saca del sprint la historia de menor prioridad.

| Tiempo (T0 = fin de la Daily) | Actividad | Responsable |
|---|---|---|
| T0 → T+0:30 | Conversación con PO y SM; envío de las preguntas al negocio | Developer, PO, SM |
| T+0:30 → T+3:00 | Rama `hotfix/*`, cambio mínimo, tests y scripts de aplicación y reversión | Developer |
| T+3:00 → T+5:00 | PR: CI en verde, revisión de CODEOWNERS (datos) y del DBA para `sql/06` | Revisores |
| T+5:00 → T+7:00 | Ensayo sobre una copia de producción: `sql/06`, `etl-aws --hotfix` en staging, reporte con `--hotfix` y comparación de las cifras con el PO | Developer + PO |
| T+7:00 → T+8:00 | **Aprobación del PO** y respuestas del negocio confirmadas. Si OP-004 (refrigerado) no puede ir a Tumaco, hay que excluirla antes del despliegue: hoy la regla solo excluye por **estado** (`estados_excluidos`), así que requiere un cambio pequeño (`tipos_carga_excluidos` en la regla, en `reglas.py` y en `sql/06`, cuyo control de "exactamente 2" pasaría a 1), con su test | PO / Developers |
| T+8:00 → T+10:00 | Despliegue en una ventana acordada: merge a `main`, tag `v1.0.1`, `sql/06` y `etl-aws --hotfix`; luego back-merge a `develop` | Developer |
| T+10:00 → T+24:00 | Monitoreo (conteos, cuarentena, reporte), comunicación a los stakeholders y holgura para imprevistos | Developer + PO |

### Preguntas al negocio (antes de desplegar)

1. **¿Tumaco opera contenedores refrigerados y carga peligrosa?** OP-2026-004 es REFRIGERADO. Si Tumaco no tiene conexiones *reefer*, esa carga necesita otro destino o una excepción en la regla.
2. **¿Sobre qué base se calcula el 12 %?** ¿Sobre `costo_usd` total o solo sobre el flete? ¿Se suma a recargos previos o los sustituye? (Supuesto aplicado: 12 % sobre `costo_usd` total, redondeo HALF_UP a 2 decimales.)
3. **¿Desde cuándo y hasta cuándo rige?** La vigencia decide cuándo apagar el flag y ejecutar la reversión. ¿Aplica a operaciones RETRASADO? (Supuesto: sí.) ¿Y a las que ya están en ADUANA en Buenaventura?
4. ¿Quién asume el sobrecosto, el cliente o Roldán? ¿Hay facturas ya emitidas que haya que ajustar?
5. ¿La bodega destino (Cali) se mantiene? El trayecto terrestre Tumaco→Cali es distinto.

### Definición de Hecho aplicada al hotfix (no se relaja por la urgencia)

- [x] Cambio mínimo y configurable: flag + script SQL, sin `if` hardcodeado.
- [x] Golden tests 20/20 en `hotfix/*`, `main` y `develop`; `ruff` limpio; el JRXML compila con 0 fallas.
- [x] Impacto en datos verificado: exactamente 2 filas, ENTREGADO excluido y cuarentena intacta.
- [x] Idempotencia demostrada (re-ejecución = `UPDATE 0`; ETL con los mismos ETag).
- [x] Reversión probada (`sql/07` restaura 2100.00 y 1650.00 exactos).
- [x] Reporte regenerado y verificado contra el CSV (`verificar-reporte --hotfix`: CORRECTO).
- [x] Tag `v1.0.1` y back-merge a `develop`.
- [x] ADR-017 y esta documentación.
- [x] Aprobación del PO: **simulada** en esta prueba (ver supuestos, sección 5). En un equipo real queda registrada en el PR, que la plantilla exige.
- [x] Revisión por CODEOWNERS: no aplica en local (repositorio de un solo autor, sin remoto); el flujo con PR, ruleset y CODEOWNERS está descrito en la sección 2.

### Comunicación y cierre

- **Antes:** el PO avisa a Operaciones, Comercial y Finanzas de qué cambia, desde cuándo, cuáles son las operaciones afectadas y cuál es el nuevo costo.
- **Después:** aviso de "desplegado v1.0.1" con las cifras del reporte y el procedimiento de reversión.
- **Sprint Review:** se muestra el hotfix como trabajo realizado fuera del plan, con su costo en capacidad.
- **Retrospectiva:** ¿por qué llegó como urgencia? Acción propuesta: reservar entre un 10 % y un 15 % de capacidad para incidentes y tener reglas de contingencia preconfiguradas.

### Plan de reversión

1. **ETL:** ejecutar sin `--hotfix` (`python tareas.py etl-aws`). La regla recalcula desde `puerto_destino_original` y `costo_usd_original` y la carga sobrescribe la misma llave del Parquet, sin duplicados (idempotencia, ADR-002).
2. **BD:** `python tareas.py db-sql --archivo 07_revertir_hotfix_tumaco.sql` restaura los originales **auditados**. No se divide entre 1.12, para no perder centavos. La auditoría queda marcada `REVERTIDO` y no se borra.
3. **Código:** si hiciera falta, `git revert -m 1 736fbe5` en un PR a `main` y tag `v1.0.2`.
4. **Reporte:** regenerar con `python tareas.py reporte-pdf` (sin `--hotfix`).

## Supuestos declarados

- El 12 % se aplica sobre `costo_usd` total, con `ROUND_HALF_UP` a 2 decimales y siempre desde el costo original (sin recargo compuesto).
- RETRASADO sí se redirige: no ha llegado. Solo ENTREGADO es final (`estado_operacion.es_final`).
- La "producción" de la prueba es la ejecución `etl-aws` y la base PostgreSQL de la que lee el reporte. No se ejecutó `etl-aws --hotfix` contra S3 real en esta fase (queda como paso de despliegue; la evidencia es con moto).
- El nombre de la rama es `hotfix/redireccion-tumaco`. Cualquier nombre descriptivo bajo `hotfix/` cumple la convención.
- **La aprobación del PO y las respuestas del negocio (sección 4.5) se simularon** para poder ejecutar el hotfix de punta a punta: se asumió que el 12 % aplica al costo total, que RETRASADO se redirige y que OP-004 (refrigerada) puede ir a Tumaco. En un caso real, el merge a `main` (T+8:00 de la sección 4.4) espera esas respuestas; si alguna cambia, se ajusta la regla antes del despliegue, no después.
- `feature/fase3` nació de `feature/fase1` y no de `develop`, a propósito: la vista del reporte depende del DDL de la Fase 1, que aún no estaba integrado. Es una rama apilada (*stacked branch*): se integró a `develop` después de `feature/fase1`, en orden. Con PR reales, el PR de la Fase 3 apuntaría a `feature/fase1` hasta que esta se fusionara.
- Los commits llevan la línea `Co-Authored-By: Claude`: el trabajo se hizo con asistencia de IA, con las decisiones, la verificación y la responsabilidad del autor (ver README).

# Evidencias

Verificaciones ejecutadas al generar este documento (`python tareas.py test lint jrxml`):

```text
### Verificaciones previas al entregable (2026-11-29 18:35, rama docs/entregable @ 8696811)
## python tareas.py test
....................                                                     [100%]
20 passed in 1.64s
## python tareas.py lint
All checks passed!
16 files already formatted
## python tareas.py jrxml
  [OK]    Compila con JasperReports 6.x (formato, expresiones y posiciones validas)
  [OK]    Consulta filtra con $X{IN, estado_actual, EstadoFiltro}
  [OK]    Consulta sin $P!{} (sustitucion literal = riesgo de inyeccion SQL)
  [OK]    ORDER BY puerto_origen, estado_actual (sin esto los grupos se fragmentan)
  [OK]    Campo $F{puerto_origen} declarado
  [OK]    Campo $F{estado_actual} declarado
  [OK]    Campo $F{costo_usd} declarado
  [OK]    Campo $F{peso_kg} declarado
  [OK]    $F{costo_usd} es java.math.BigDecimal (dinero sin errores de coma flotante; NUMERIC en PostgreSQL)
  [OK]    Grupo grp_puerto_origen agrupa por $F{puerto_origen}
  [OK]    Grupo grp_estado agrupa por $F{estado_actual}
  [OK]    Anidamiento: grp_estado va dentro de grp_puerto_origen
  [OK]    Variable $V{TOTAL_COSTO} declarada
  [OK]    TOTAL_COSTO usa calculation="Sum"
  [OK]    TOTAL_COSTO suma $F{costo_usd}
  [OK]    TOTAL_COSTO se reinicia por grupo grp_puerto_origen (resetType=Group); si es Report, acumula todo
  [OK]    TOTAL_COSTO es java.math.BigDecimal
  [OK]    Variable de promedio (calculation="Average") sobre $F{peso_kg}
  [OK]    PROMEDIO_PESO se reinicia por grupo grp_puerto_origen
  [OK]    Parametro $P{EstadoFiltro} declarado
  [OK]    EstadoFiltro es java.util.Collection/List (requerido por $X{IN} para multiseleccion)
  [OK]    EstadoFiltro visible para el usuario (isForPrompting=true)
  [OK]    Valor por defecto incluye EN TRANSITO y ADUANA
  [OK]    $V{TOTAL_COSTO} se muestra en algun campo de texto
  [OK]    El promedio de peso se muestra en algun campo de texto
Resumen: 0 falla(s), 0 aviso(s)
```

| Evidencia (en `docs/entrega/evidencias/`) | Qué demuestra |
|---|---|
| `fase1_ddl.txt`, `fase1_acid.txt` | DDL re-ejecutable; OP-006 rechazada por FK y CHECK; COMMIT, ROLLBACK y concurrencia |
| `fase2_etl_local.txt`, `fase2_etl_local_hotfix.txt` | 6 / 5 / 1 e idempotencia con S3 simulado; redirección de 2 operaciones |
| `fase2_s3.txt` | Carga en S3 real: 2 objetos con el mismo ETag, Parquet releído, `DeleteObject` denegado |
| `fase2_esquema_parquet.txt`, `fase2_explain.txt` | Tipos del Parquet (`decimal128(12,2)`); antes y después de cada técnica SQL |
| `fase3_jrxml.txt`, `fase3_validacion.txt`, `fase3_verificar.txt`, `fase3_nodata.txt` | JRXML con 0 fallas; PDF verificado contra el CSV; filtro y banda sin datos |
| `fase4_hotfix_bd.txt`, `fase4_reporte_hotfix.txt`, `fase4_tests.txt`, `fase4_git_log.txt` | Hotfix aplicado, idempotente y reversible; reporte con 2,352.00; 20/20 en las tres ramas; historial real |

El PDF del reporte generado desde PostgreSQL está en `entregables/reporte_costos_maritimos.pdf` (versión v1.0.1).

# Cómo reproducir

| Paso | Comando | Resultado esperado |
|---|---|---|
| Entorno | `python tareas.py setup` | `.venv` creado; completar `POSTGRES_PASSWORD` en `.env` |
| Calidad | `python tareas.py test lint` | `20 passed` · `All checks passed!` |
| Fase 2: ETL (S3 simulado) | `python tareas.py etl-local` | `6 leídos, 5 válidos, 1 en cuarentena, 0 redirigidos`; idempotencia con `ETags iguales=True` |
| Fase 2: con hotfix | `python tareas.py etl-local --hotfix` | `2 redirigidos` (OP-002 → 2352.00, OP-004 → 1848.00) |
| Fase 1: BD | `python tareas.py db-up db-ddl db-acid` | `INSERT 0 0` al re-ejecutar; OP-006 rechazada por FK y CHECK; caso con fallo termina en `ROLLBACK` |
| Fase 2: optimización | `python tareas.py db-sql --archivo 04_optimizacion.sql` | Antes/después con `EXPLAIN (ANALYZE, BUFFERS)` (≈25 s) |
| Fase 3: reporte (v1.0.0) | `python tareas.py db-sql --archivo 05_vista_reporte.sql` y `python tareas.py jrxml reporte-pdf` | `0 falla(s)`; `Resultado: CORRECTO` (SHANGHAI 2,100.00) |
| Fase 4: hotfix en BD (v1.0.1) | `python tareas.py db-sql --archivo 06_hotfix_tumaco.sql` y `python tareas.py reporte-pdf --hotfix` | `UPDATE 2` (re-ejecución `UPDATE 0`); SHANGHAI 2,352.00, `Resultado: CORRECTO` |
| Reversión | `python tareas.py db-sql --archivo 07_revertir_hotfix_tumaco.sql` | Vuelven 2100.00 y 1650.00 exactos |
| AWS real (opcional) | ver [docs/guia_aws.md](docs/guia_aws.md) | Requiere cuenta propia y `.env` con perfil y bucket |
| Documento final | `python tareas.py entregable-pdf` | Consolida `docs/entrega/fase1..4.md` y genera [entregables/Prueba_Tecnica_Sebastian_Segura.pdf](entregables/Prueba_Tecnica_Sebastian_Segura.pdf) (Mermaid + pandoc/Eisvogel en Docker) |
