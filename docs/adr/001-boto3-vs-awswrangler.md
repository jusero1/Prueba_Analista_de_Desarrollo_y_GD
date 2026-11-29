# ADR-001: Carga a S3 con boto3 + pyarrow en lugar de awswrangler

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 2

## Contexto
El pipeline debe escribir Parquet particionado en S3, poder probarse sin cuenta AWS (`moto`) y ejecutarse con una identidad IAM de mínimo privilegio.

## Opciones consideradas
1. **boto3 + pyarrow** (serializar en memoria y `put_object`). Pros: dependencias mínimas, control total de llaves y esquema, `moto` lo simula de forma nativa y solo necesita `s3:PutObject`. Contras: el registro en Glue Catalog se hace aparte.
2. **awswrangler** (`wr.s3.to_parquet(dataset=True, mode="overwrite_partitions", database=...)`). Pros: con una línea registra las particiones en Glue y deja la tabla lista para Athena. Contras: dependencia pesada; `overwrite_partitions` borra objetos (exige `s3:DeleteObject` y permisos de Glue); es más difícil de probar con `moto`.

## Decisión
boto3 + pyarrow. Con 6 filas, lo que aporta awswrangler es el catálogo, no la escritura, y ese beneficio se paga con más permisos y menos testabilidad.

## Consecuencias
El catálogo (Glue/Athena) se crea con DDL explícito o con un crawler (documentado en `docs/entrega/fase2.md`). Si el lago crece a muchas tablas o Athena se usa a diario, migrar la carga a awswrangler es un cambio aislado en `etl/load.py`.
