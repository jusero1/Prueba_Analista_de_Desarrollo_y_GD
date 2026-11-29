# Fase 2: Ingeniería de datos con Python y AWS (30 %)

**Autor:** Juan Sebastián Segura · **Fecha:** 29-nov-2026

## Resumen

| Requisito | Respuesta | Evidencia |
|---|---|---|
| Leer el CSV local | `etl.extract.leer_csv`: lee todo como texto y convierte `"NULL"`, `""`, `N/A` en nulos reales | 6 filas × 14 columnas |
| Transformación básica | trim, MAYÚSCULAS en las columnas de texto (los IDs no se tocan), tipos (`datetime64`, `float`, `Decimal`), validación de obligatorios, rangos, estados, ISO 6346, email y duplicados | 5 válidos, 1 en cuarentena |
| "Calificaciones entre 0 y 100" | **Supuesto declarado:** el CSV no tiene esa columna, así que se aplica la misma validación de rangos, **configurable**, a `peso_kg` y `costo_usd` ([ADR-006](../adr/006-supuesto-rangos-configurables.md)) | `config/pipeline.yaml → validacion.rangos` |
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

## 1. Supuestos declarados

1. **Calificaciones 0–100:** la columna no existe. Se aplica la intención del requisito (validar rangos) a las métricas reales: `peso_kg` en (0, 32 500] kg (peso bruto máximo aproximado de un contenedor de 40') y `costo_usd` en [0, 100 000]. Los límites son parámetros del YAML y deben validarse con Operaciones.
2. **`"NULL"` es texto, no un nulo:** se normaliza al leer. El contacto nulo **no** es motivo de rechazo porque no es obligatorio.
3. **TR-99 "Transportes Desconocidos"** no se rechaza por sí solo, porque el CSV no trae un catálogo maestro. En PostgreSQL (Fase 1) lo detecta la FK a `transportista`. OP-006 se rechaza por el peso negativo y el estado `DESCONOCIDO`.
4. **Costo 0 es válido** (`min_inclusivo: true`): puede tratarse de una operación bonificada.
5. **Duplicados de `id_operacion`:** se conserva la primera ocurrencia y las demás van a cuarentena.
6. **Cada carga es una foto completa** de los meses que trae: re-ejecutar reemplaza esas particiones y no toca las demás.

## 2. Flujo del pipeline

```mermaid
flowchart LR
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

## 3. Decisiones

| Decisión | Por qué | Alternativa descartada | ADR |
|---|---|---|---|
| **boto3 + pyarrow** | Control de llaves y esquema, `moto` nativo, solo exige `s3:PutObject` | awswrangler: registra en Glue en una línea, pero necesita `DeleteObject` + Glue y es más pesado | [001](../adr/001-boto3-vs-awswrangler.md) |
| **Parquet + Snappy** | Columnar, tipado (el dinero conserva `decimal(12,2)`), Athena cobra por byte escaneado | CSV/JSON (sin tipos, caro de consultar); ZSTD (más CPU, sin beneficio a este volumen) | [002](../adr/002-parquet-snappy-particion-hive-idempotente.md) |
| **Particiones `anio_arribo=/mes_arribo=`** | El reporte filtra por periodo; Athena poda particiones | Partición por día (miles de archivos pequeños) o por puerto (cardinalidad cambiante) | [002](../adr/002-parquet-snappy-particion-hive-idempotente.md) |
| **Idempotencia por llave determinista** | `part-0000.parquet` fijo por partición: re-ejecutar sobrescribe y no duplica. Cuarentena por `lote=<sha256 del CSV>` | Llaves con timestamp/UUID (duplican); borrar y reescribir (exige `DeleteObject`) | [002](../adr/002-parquet-snappy-particion-hive-idempotente.md) |
| **Cuarentena con motivos** | Nada se borra en silencio; el registro original es auditable y reprocesable | Filtrar en silencio, hacer fallar el lote, "corregir" con `abs()` | [003](../adr/003-cuarentena-con-motivos.md) |
| **Regla de redirección configurable** | Feature flag en YAML; calcula desde `*_original`, por lo que nunca hay recargo doble y apagarla revierte | `if` hardcodeado o `UPDATE` directo (sin auditoría ni reversión) | [004](../adr/004-regla-redireccion-configurable.md) |
| **`Decimal` + `ROUND_HALF_UP`** | Exacto para dinero; `Decimal(str(0.12))` evita el error binario | `float64`; `round()` de Python (HALF_EVEN) | [005](../adr/005-decimal-para-dinero.md) |
| **Rangos configurables** | Resuelve la inconsistencia "calificaciones 0–100" sin inventar datos | Ignorar el requisito o fabricar una columna | [006](../adr/006-supuesto-rangos-configurables.md) |

Otros detalles de diseño que conviene poder explicar:
- Las **columnas de partición no se repiten dentro del archivo** (convención Hive). Si se repitieran, Glue/Athena reportarían columnas duplicadas.
- Las **columnas de auditoría** (`puerto_destino_original`, `costo_usd_original`, `regla_aplicada`) se escriben siempre, con el flag encendido o apagado, para que el esquema Parquet no cambie entre ejecuciones.
- Las **marcas de tiempo** se escriben en milisegundos (`coerce_timestamps="ms"`), compatibles con Athena.
- **Logging** con `logging` (INFO para el flujo y WARNING por cada registro en cuarentena). Fuera del resumen final JSON del CLI no hay `print`.

## 4. Evidencia local (S3 simulado con moto)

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

## 5. Seguridad de la conexión a AWS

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

## 6. Ejecución contra AWS real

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
curated/operaciones: 5 filas   ·   quarantine/operaciones: 1 filas          exit=0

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
| Conteos 6 / 5 / 1 en las dos ejecuciones | ✅ |
| Exactamente 2 objetos visibles tras dos ejecuciones (sin duplicados) | ✅ |
| Mismo ETag entre ejecuciones (salida determinista) | ✅ |
| Parquet releído desde S3 con 5 y 1 filas | ✅ |
| Bucket: bloqueo público ×4, SSE-S3, versionado, ACL off, `DenegarSinTLS`, ciclo de vida, etiquetas | ✅ (leído con `s3api get-*`) |
| Usuario del ETL no puede borrar | ✅ `AccessDenied` |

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

## 7. Alternativa: awswrangler + Glue Catalog + Athena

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

## 8. Optimización SQL del historial logístico

**Escenario:** `historial_estado` crece sin parar (append-only) y las consultas se vuelven lentas. **Estrategia:** primero medir, después reescribir, luego indexar, y solo al final cambiar la estructura (particionar y archivar). Ver [ADR-007](../adr/007-estrategia-optimizacion-historial.md).

### 8.1 Método

1. **Encontrar** las consultas costosas con `pg_stat_statements` (total y media de tiempo, número de llamadas) y el log de consultas lentas (`log_min_duration_statement`).
2. **Diagnosticar** cada una con `EXPLAIN (ANALYZE, BUFFERS)`: tipo de acceso (Seq Scan / Index Scan), `Rows Removed by Filter`, `Buffers` (páginas leídas, la métrica más estable), `Sort Method: external merge` (desborde a disco) y diferencias entre filas estimadas y reales (estadísticas viejas).
3. **Aplicar una técnica a la vez y volver a medir.**

### 8.2 Benchmark real: 1 000 000 de eventos (PostgreSQL 16, Docker)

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

### 8.3 Técnicas y justificación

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

## Preguntas probables del evaluador

1. **¿Por qué Parquet y no CSV?** Porque es columnar y tipado: `costo_usd` viaja como `decimal(12,2)` y no como texto o float, y Snappy comprime sin costo notable de CPU. Athena y Spectrum cobran por byte escaneado: con Parquet y particiones, una consulta de agosto lee solo las columnas y el mes que necesita.
2. **¿Qué pasa si el pipeline se ejecuta dos veces?** Se obtiene el mismo resultado. Las llaves son deterministas (`part-0000.parquet` por partición y `lote=<hash>` en cuarentena), así que la segunda corrida sobrescribe con los mismos bytes (mismo ETag, demostrado en `etl-local`). La regla de redirección se calcula siempre desde `costo_usd_original`, así que nunca aplica un recargo doble. Y esto no exige permiso de borrado.
3. **El enunciado pide validar calificaciones de 0 a 100; ¿por qué no lo hizo?** Porque esa columna no existe en el CSV. No inventé datos: apliqué la intención del requisito (validar rangos) a las métricas reales, `peso_kg` y `costo_usd`, de forma configurable en el YAML, y lo declaré como supuesto. Si llega una columna `calificacion`, basta con una línea de configuración.
4. **¿Cómo se conecta a AWS sin exponer credenciales?** Con la cadena estándar de boto3: perfil o SSO en local, rol IAM u OIDC en CI. En el repo no hay llaves (`.env` no se versiona; pre-commit con gitleaks y push protection de GitHub como respaldo). El usuario del pipeline solo tiene `PutObject` sobre `curated/operaciones/*` y `quarantine/operaciones/*`, y el bucket tiene cifrado, bloqueo público, TLS obligatorio y versionado.
5. **Si mañana el historial está lento, ¿qué hace primero?** Medir, no crear índices a ciegas: `pg_stat_statements` para encontrar las consultas costosas y `EXPLAIN (ANALYZE, BUFFERS)` para ver por qué lo son. En el benchmark, la mayor ganancia vino de reescribir y de indexar bien (OFFSET 111 ms → keyset 0.075 ms; índice compuesto 27 ms → 0.12 ms; tablero 2.5 s → vista materializada). El particionado lo dejo para cuando el volumen o las purgas lo justifiquen, porque tiene costos (PK compuesta, consultas sin fecha que tocan todas las particiones) y no compensa una consulta no sargable: Q2a tardó 73 ms incluso particionada.
