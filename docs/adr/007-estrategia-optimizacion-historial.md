# ADR-007: Optimizar el historial midiendo, reescribiendo e indexando antes de particionar

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 2

## Contexto
Las consultas sobre `historial_estado` se vuelven lentas a medida que la tabla crece. La tabla es append-only y siempre se consulta por operación o por rango de fechas.

## Opciones consideradas
1. **Particionar desde el inicio**: poda particiones y facilita el archivado, pero suma complejidad (PK compuesta con la fecha, creación de particiones futuras, y las consultas sin fecha recorren todas las particiones).
2. **Escalera incremental**: medir con `EXPLAIN (ANALYZE, BUFFERS)` y `pg_stat_statements` → reescribir (sargable, keyset) → índice compuesto + BRIN → vista materializada → particionado mensual → archivado frío a S3.
3. **Escalar hardware o agregar réplicas de lectura**: ayuda, pero no corrige un plan malo.

## Decisión
Opción 2, con evidencia medida sobre 1 M de filas (`sql/04_optimizacion.sql`, `docs/entrega/evidencias/fase2_explain.txt`). El particionado se adopta cuando el volumen o el mantenimiento (VACUUM, purgas) lo justifiquen, del orden de decenas de millones de filas, y no por defecto.

## Consecuencias
El BRIN depende de que el orden físico siga a `fecha_evento`. Las cargas históricas desordenadas o los UPDATE masivos lo degradan; se vigila y, si ocurre, se cambia a B-tree. La vista materializada introduce latencia en los datos: se refresca tras cada carga con `REFRESH ... CONCURRENTLY`.
