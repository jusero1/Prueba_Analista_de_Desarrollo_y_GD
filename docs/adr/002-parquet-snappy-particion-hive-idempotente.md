# ADR-002: Parquet + Snappy, particiones Hive y sobrescritura determinista

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 2

## Contexto
El enunciado pide un "formato optimizado" en S3, y el pipeline debe ser idempotente: ejecutar dos veces no debe duplicar datos.

## Opciones consideradas
1. **CSV/JSON**: legible, pero sin tipos (el dinero pierde precisión), sin compresión columnar y caro de consultar en Athena, que cobra por byte escaneado.
2. **Parquet + Snappy**: columnar, tipado (`decimal128(12,2)`), compresión rápida y estándar en Athena, Glue, Spark y Redshift Spectrum.
3. **Parquet + ZSTD/GZIP**: comprime más pero gasta más CPU; con este volumen la diferencia no importa.
4. **Llaves con timestamp o UUID por ejecución**: no es idempotente, porque cada corrida agrega archivos.

## Decisión
Parquet + Snappy, particionado Hive `anio_arribo=/mes_arribo=` (las consultas del reporte filtran por periodo) y **un archivo con nombre fijo por partición** (`part-0000.parquet`). Re-ejecutar sobrescribe la partición completa ("sobrescritura dinámica de partición"). La cuarentena usa `lote=<sha256 del CSV>[:12]`: el mismo archivo cae en la misma llave y un archivo nuevo conserva su propio historial.

## Consecuencias
- No se necesita `s3:DeleteObject`, así que la política IAM queda mínima. Con el versionado del bucket, las sobrescrituras se pueden recuperar.
- Las columnas de partición no se repiten dentro del archivo (convención Hive), lo que evita columnas duplicadas en Glue.
- Limitación: un solo archivo por partición alcanza hasta cientos de MB por mes. Por encima de eso habría que trocear con nombres deterministas (`part-0000..N`) y limpiar sobrantes, o pasar a una tabla transaccional (Iceberg/Delta) con `MERGE`.
