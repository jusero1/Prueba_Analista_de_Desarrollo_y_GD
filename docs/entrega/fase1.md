# Fase 1: Arquitectura de datos, modelado y calidad (20 %)

**Autor:** Juan Sebastián Segura · **Fecha:** 29-nov-2026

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

## 1. Modelo entidad-relación (3NF)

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

## 2. Normalización con los datos reales

**Punto de partida:** una tabla plana de 14 columnas con llave `id_operacion`.

**1NF (valores atómicos, sin grupos repetidos, con llave).** El CSV ya casi cumple: una operación por fila y una sola celda por dato. Ajustes: `"NULL"` (texto) en el contacto de OP-2026-006 se interpreta como nulo real, y `id_operacion` pasa a ser la PK. `Peligroso (Quimicos)` se trata como un valor atómico del catálogo (supuesto 5).

**2NF (sin dependencias parciales).** Con una PK simple no puede haber dependencias parciales en `operacion`. El riesgo aparece al guardar la **trazabilidad**: si la tabla tuviera una fila por `(id_operacion, estado)`, `peso_kg`, `costo_usd` o `contenedor_num` dependerían solo de `id_operacion` (una parte de la llave) y se repetirían en cada cambio de estado. Por eso el historial va en su propia tabla y solo guarda lo que depende del evento (`id_estado`, `fecha_evento`, `usuario`, `observacion`).

**3NF (sin dependencias transitivas).** En el CSV hay atributos que dependen de otro atributo no clave y no de la operación. En sentido estricto, la dependencia transitiva que viola 3NF es la primera fila (transportista → nombre, contacto). Las demás filas son decisiones de **diseño de dominio** que van más allá de 3NF: catálogos para evitar variantes de texto y para poder agregar atributos (país, UN/LOCODE, `es_final`) sin tocar `operacion`:

| Dependencia transitiva en el CSV | Filas que lo muestran | Anomalía que provoca | Solución |
|---|---|---|---|
| `id_operacion → id_transportista → nombre, contacto` | `TR-09 / Logistica del Pacifico S.A. / soporte@logpacific.com` se repite en OP-001, OP-003 y OP-004 | **Actualización:** cambiar el correo obliga a editar 3 filas (y si se olvida una, hay dos verdades). **Borrado:** al eliminar OP-002 y OP-005 se pierde el contacto de TR-02. **Inserción:** no se puede registrar un transportista sin operación | Tabla `transportista` |
| `nombre de puerto → país, código` | `Rotterdam` (OP-001, OP-004), `Buenaventura` (OP-001, 002, 004) | Errores de escritura ("Buenaventura" / "B/ventura") y la redirección a Tumaco de la Fase 4 tendría que editar texto libre | Tabla `puerto` (UN/LOCODE) |
| `contenedor_num → propietario` (prefijo) | `MRKU…` en OP-001 y OP-004 | El contenedor es un activo físico que se reutiliza | Tabla `contenedor` |
| Nombres de tipo de carga, bodega, coordinador y estado | `Carlos Mendoza` ×3, `Bodega Principal Cali` ×2, `En Transito` ×2 | Variantes ortográficas ("En Transito" / "EN TRANSITO") rompen filtros y agrupaciones | Catálogos con `UNIQUE` |

Resultado: en `operacion` cada atributo no clave depende **de la llave, de toda la llave y nada más que de la llave**. El CSV plano se reconstruye con `JOIN` (la última consulta de `02_datos.sql` lo hace y devuelve las 5 filas).

**Redundancia controlada (decisión consciente).** `operacion.id_estado_actual` es igual al último evento de `historial_estado`. Se conserva porque el reporte y la operación diaria consultan "estado actual" todo el tiempo; su coherencia la garantiza la transacción de la sección 4 ([ADR-008](../adr/008-modelo-3nf-con-historial.md)).

## 3. Supuestos declarados

1. **Coordinador como atributo de la operación.** En las 6 filas cada transportista aparece siempre con el mismo coordinador (TR-09 y TR-99 con Carlos Mendoza; TR-02 con Ana María Gómez), pero 6 filas no prueban una dependencia funcional: las dependencias se sacan de las reglas del negocio, no de una muestra. El coordinador es un empleado de Roldán asignado a cada operación. Si se colgara del transportista, no se podría reasignar una sola operación.
2. **OP-2026-006 no entra a la capa curada.** Tiene peso -500, estado `Desconocido` (no está en el catálogo) y el transportista TR-99, que no existe en el maestro. La ETL de la Fase 2 la manda a cuarentena con sus motivos. `02_datos.sql` comprueba que la BD también la rechaza (FK por TR-99 y CHECK por el peso), por si alguien se saltara la ETL.
3. **Textos en MAYÚSCULAS**, como salen de la ETL de la Fase 2. Los correos se dejan en minúsculas.
4. **Puertos enriquecidos** con UN/LOCODE y país, que el CSV no trae. `Manzanillo` se toma como el de México (MXZLO), no el de Panamá; hay que confirmarlo con Operaciones. Se incluye `TUMACO` (COTCO) para la Fase 4.
5. **ISO 6346:** se valida el formato (`^[A-Z]{3}[UJZ][0-9]{7}$`), pero **no el dígito de control**. Lo calculé para las 6 filas y **ninguno cuadra** (por ejemplo, MRKU9876543 debería terminar en 9), así que los datos son ficticios. En producción el dígito de control sería una alerta de calidad en la ETL.
6. **Evento inicial del historial:** el CSV solo dice el estado actual, no cuándo se alcanzó. Se registra un evento por operación con la fecha fija de la carga (`2026-11-29 00:00 -05`, usuario `carga_inicial`). Al ser fija, la carga es idempotente.
7. **Límites de negocio fuera de la BD:** el peso máximo (32 500 kg) y el costo máximo cambian según la política, así que se validan en la ETL (`config/pipeline.yaml`). La BD solo impone invariantes que nunca cambian: peso > 0, costo ≥ 0 y origen ≠ destino ([ADR-009](../adr/009-tipos-y-restricciones-en-bd.md)).

**Restricciones clave del DDL:** `NUMERIC(12,2)` para `costo_usd` (exacto, igual que `decimal(12,2)` en el Parquet de la Fase 2); CHECK con nombre (`ck_operacion_peso_positivo`, etc.) para que los errores se lean bien; `ON DELETE RESTRICT` en todas las FK, porque nada con historial se borra en cascada; índices en todas las FK, porque PostgreSQL no los crea solo; `UNIQUE (id_operacion, fecha_evento, id_estado)` en el historial, que evita eventos duplicados y además sirve de índice para "historial de una operación".

**Re-ejecución:** el DDL usa `IF NOT EXISTS` y la carga usa `ON CONFLICT DO NOTHING`. En la 2.ª ejecución todos los INSERT en tablas reales devuelven `INSERT 0 0` (el `INSERT 0 5` es la tabla temporal de *staging*) y los conteos siguen iguales (5 operaciones y 5 eventos). No se usa `DROP … CASCADE` porque borraría el historial y la vista de la Fase 3.

## 4. ACID: actualizar el estado y registrar la trazabilidad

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
| **Aislamiento** | **MVCC:** cada transacción lee una foto confirmada, así que los lectores no bloquean a los escritores. **`SELECT … FOR UPDATE`:** dos escritores sobre la misma fila se ponen en fila. Niveles: `READ COMMITTED` (por defecto, foto por sentencia), `REPEATABLE READ` (foto por transacción) y `SERIALIZABLE` (SSI; puede abortar con error 40001 y hay que reintentar) | Si dos usuarios cambian a la vez el estado de OP-002, el segundo espera y luego ve el estado ya cambiado (la condición `AND id_estado_actual = …` evita la "actualización perdida"). `READ COMMITTED` + `FOR UPDATE` basta; usaría `SERIALIZABLE` si hubiera reglas entre varias filas |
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

Un trigger `AFTER UPDATE OF id_estado_actual` inserta el evento automáticamente, así que la traza queda aunque alguien olvide el `INSERT` (por ejemplo, un `UPDATE` manual en producción). La demo lo crea, lo prueba y hace `ROLLBACK`. Así también se ve que **en PostgreSQL el DDL es transaccional**: tras el ROLLBACK no queda ni el trigger ni el cambio. A cambio, el trigger oculta lógica y no conoce el motivo del cambio ni el usuario real de la aplicación (habría que pasarlos con `SET LOCAL app.usuario`). Decisión: el `INSERT` explícito en la transacción es el camino principal y el trigger es una red de seguridad recomendada si hay varios escritores ([ADR-010](../adr/010-transaccion-explicita-y-trigger.md)).

## 5. Talend Open Studio: recomendaciones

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

**Recomendación:** **Python + orquestador**, con el mismo código de `src/etl` de la Fase 2, que ya tiene configuración en YAML, cuarentena, idempotencia y 20 tests. Para pocos archivos al día basta un disparador (EventBridge/cron); Prefect o Airflow se justifican cuando haya dependencias entre varios flujos. Si el volumen crece, el mismo diseño pasa a Glue sin cambiar el modelo de datos ([ADR-011](../adr/011-migracion-talend-a-python.md)).

## Preguntas probables del evaluador

1. **¿Por qué guardar `id_estado_actual` en `operacion` si ya está en el historial? ¿No rompe la 3NF?**
   No crea una dependencia transitiva dentro de la tabla. Es una copia controlada para leer rápido el estado actual. La transacción (o el trigger) mantiene ambos iguales; la otra opción, una vista con "último evento", cuesta más en cada consulta del reporte.
2. **¿Qué pasa si la aplicación se cae entre el UPDATE y el INSERT?**
   La conexión se corta sin COMMIT y PostgreSQL revierte la transacción automáticamente. El estado queda como estaba y la aplicación reintenta la operación completa.
3. **¿Por qué `NUMERIC(12,2)` y no `FLOAT` o `MONEY`?**
   `FLOAT` es binario y aproxima (0.1 + 0.2 ≠ 0.3). `MONEY` depende de la configuración regional del servidor. `NUMERIC(12,2)` es exacto, estándar y coincide con el `Decimal` de Python y el `decimal(12,2)` del Parquet.
4. **¿Por qué no `ON DELETE CASCADE`?**
   Borrar un transportista o una operación no debe llevarse en silencio su historial: es evidencia de auditoría. `RESTRICT` obliga a decidir explícitamente (desactivar con una marca o archivar), y la demo muestra que la BD rechaza lo que rompe la integridad.
5. **¿Cómo evitas que dos usuarios cambien el mismo contenedor a la vez?**
   Con `SELECT … FOR UPDATE`: el segundo espera a que el primero termine y luego ve el valor nuevo. La condición `AND id_estado_actual = <anterior>` detecta que el estado ya cambió (la demo muestra la sesión B bloqueada con `NOWAIT`).
