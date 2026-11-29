-- =============================================================================
-- Fase 2.2 - Optimización SQL del historial logístico (historial_estado)
--
-- Ejecutar (PostgreSQL 16 en Docker):
--   python tareas.py db-up
--   python tareas.py db-sql --archivo 04_optimizacion.sql
--
-- Autocontenido: crea y usa el esquema "optimizacion" (no depende del DDL de la Fase 1
-- ni lo modifica). Genera 1.000.000 de eventos sintéticos con generate_series y mide
-- con EXPLAIN (ANALYZE, BUFFERS) ANTES y DESPUÉS de cada técnica.
--
-- Supuesto de datos: historial append-only (los eventos llegan en orden cronológico),
-- ~100.000 operaciones con ~10 eventos cada una, 24 meses (ene-2025 a dic-2026).
-- =============================================================================
\set ON_ERROR_STOP on
\pset pager off
SET client_min_messages = warning;
SET timezone = 'America/Bogota';

DROP SCHEMA IF EXISTS optimizacion CASCADE;
CREATE SCHEMA optimizacion;
SET search_path = optimizacion, public;

-- -----------------------------------------------------------------------------
-- 0. Tabla "como está hoy": solo PK, sin índices de consulta, sin particiones
-- -----------------------------------------------------------------------------
CREATE TABLE historial_estado (
    id_historial  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_operacion  varchar(20) NOT NULL,
    id_estado     smallint    NOT NULL,
    fecha_evento  timestamptz NOT NULL,
    usuario       varchar(50) NOT NULL,
    observacion   text
);

-- 1M de filas deterministas (reproducibles): el orden físico sigue a fecha_evento.
INSERT INTO historial_estado (id_operacion, id_estado, fecha_evento, usuario, observacion)
SELECT 'OP-' || lpad(((g::bigint * 7919) % 100000 + 1)::text, 6, '0'),
       (g % 4 + 1)::smallint,
       timestamptz '2025-01-01 00:00' + g * interval '63 seconds',
       'usuario_' || (g % 50),
       'Evento sintético ' || g
FROM generate_series(1, 1000000) AS g;

ANALYZE historial_estado;

\echo
\echo '=== 0. Volumen de partida ==='
SELECT count(*) AS filas,
       min(fecha_evento)::date AS desde,
       max(fecha_evento)::date AS hasta,
       pg_size_pretty(pg_table_size('historial_estado')) AS tamano_tabla
FROM historial_estado;

-- =============================================================================
-- ANTES: diagnóstico con EXPLAIN (ANALYZE, BUFFERS)
-- =============================================================================
\echo
\echo '=== ANTES Q1. Historial de una operación (la consulta más frecuente) ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id_historial, id_estado, fecha_evento, usuario
FROM historial_estado
WHERE id_operacion = 'OP-004242'
ORDER BY fecha_evento DESC
LIMIT 20;

\echo
\echo '=== ANTES Q2a. Eventos de agosto-2026 con filtro NO sargable (función sobre la columna) ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM historial_estado
WHERE date_trunc('month', fecha_evento) = timestamptz '2026-08-01';

\echo
\echo '=== ANTES Q2b. Mismo filtro reescrito como rango sargable ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM historial_estado
WHERE fecha_evento >= timestamptz '2026-08-01'
  AND fecha_evento <  timestamptz '2026-09-01';

\echo
\echo '=== ANTES Q3. Paginación con OFFSET (página 18.001 de 50 filas) ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id_historial, id_operacion, id_estado, fecha_evento
FROM historial_estado
ORDER BY id_historial
OFFSET 900000 LIMIT 50;

\echo
\echo '=== ANTES Q4. Agregado del tablero: eventos y operaciones por mes y estado ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT date_trunc('month', fecha_evento) AS mes, id_estado,
       count(*) AS eventos, count(DISTINCT id_operacion) AS operaciones
FROM historial_estado
GROUP BY 1, 2;

-- =============================================================================
-- TÉCNICAS
-- =============================================================================

-- T1. Índice compuesto B-tree: igualdad primero (id_operacion), orden después
--     (fecha_evento DESC). Resuelve WHERE + ORDER BY + LIMIT sin ordenar en memoria.
CREATE INDEX ix_hist_operacion_fecha ON historial_estado (id_operacion, fecha_evento DESC);

-- T2. BRIN sobre fecha_evento: la tabla es append-only, así que el orden físico
--     coincide con el temporal. Guarda min/max por bloque de páginas: ocupa KB, no MB.
CREATE INDEX ix_hist_fecha_brin ON historial_estado USING brin (fecha_evento)
    WITH (pages_per_range = 32);

ANALYZE historial_estado;

\echo
\echo '=== Tamaño: BRIN vs. un B-tree equivalente sobre fecha_evento ==='
CREATE INDEX ix_tmp_fecha_btree ON historial_estado (fecha_evento);
SELECT indexrelname AS indice, pg_size_pretty(pg_relation_size(indexrelid)) AS tamano
FROM pg_stat_user_indexes
WHERE schemaname = 'optimizacion' AND relname = 'historial_estado'
ORDER BY pg_relation_size(indexrelid) DESC;
DROP INDEX ix_tmp_fecha_btree;   -- solo se creó para comparar tamaños

-- =============================================================================
-- DESPUÉS
-- =============================================================================
\echo
\echo '=== DESPUÉS Q1. Historial de una operación (índice compuesto) ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id_historial, id_estado, fecha_evento, usuario
FROM historial_estado
WHERE id_operacion = 'OP-004242'
ORDER BY fecha_evento DESC
LIMIT 20;

\echo
\echo '=== DESPUÉS Q2a. NO sargable: el índice existe pero NO se puede usar ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM historial_estado
WHERE date_trunc('month', fecha_evento) = timestamptz '2026-08-01';

\echo
\echo '=== DESPUÉS Q2b. Sargable: usa el BRIN ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM historial_estado
WHERE fecha_evento >= timestamptz '2026-08-01'
  AND fecha_evento <  timestamptz '2026-09-01';

\echo
\echo '=== DESPUÉS Q3. Paginación keyset (seek): continúa desde el último id visto ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id_historial, id_operacion, id_estado, fecha_evento
FROM historial_estado
WHERE id_historial > 900000          -- último id_historial de la página anterior
ORDER BY id_historial
LIMIT 50;

-- T3. Vista materializada para el tablero/reporte (se refresca fuera de horario o tras la carga).
CREATE MATERIALIZED VIEW mv_resumen_estado_mensual AS
SELECT date_trunc('month', fecha_evento) AS mes, id_estado,
       count(*) AS eventos, count(DISTINCT id_operacion) AS operaciones
FROM historial_estado
GROUP BY 1, 2;
-- El índice único permite REFRESH ... CONCURRENTLY (sin bloquear lecturas del reporte).
CREATE UNIQUE INDEX ux_mv_resumen ON mv_resumen_estado_mensual (mes, id_estado);
ANALYZE mv_resumen_estado_mensual;

\echo
\echo '=== DESPUÉS Q4. Tablero leído desde la vista materializada ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT mes, id_estado, eventos, operaciones
FROM mv_resumen_estado_mensual
WHERE mes >= timestamptz '2026-01-01';

\echo
\echo '=== Refresco sin bloquear lectores (tras cada carga del pipeline) ==='
\timing on
REFRESH MATERIALIZED VIEW CONCURRENTLY mv_resumen_estado_mensual;
\timing off

-- =============================================================================
-- T4. Particionado por rango mensual (cuando la tabla pasa de decenas de millones)
-- =============================================================================
-- La PK de una tabla particionada debe incluir la llave de partición.
CREATE TABLE historial_estado_part (
    id_historial  bigint      NOT NULL,
    id_operacion  varchar(20) NOT NULL,
    id_estado     smallint    NOT NULL,
    fecha_evento  timestamptz NOT NULL,
    usuario       varchar(50) NOT NULL,
    observacion   text,
    PRIMARY KEY (id_historial, fecha_evento)
) PARTITION BY RANGE (fecha_evento);

-- Una partición por mes (en producción: job mensual o pg_partman crea las futuras).
DO $$
DECLARE
    mes date;
BEGIN
    FOR mes IN SELECT generate_series(date '2025-01-01', date '2026-12-01', interval '1 month')::date LOOP
        EXECUTE format(
            'CREATE TABLE %I PARTITION OF historial_estado_part FOR VALUES FROM (%L) TO (%L)',
            'historial_estado_p' || to_char(mes, 'YYYY_MM'), mes, (mes + interval '1 month')::date);
    END LOOP;
END $$;

-- Los índices declarados en la tabla madre se crean en cada partición.
CREATE INDEX ix_part_operacion_fecha ON historial_estado_part (id_operacion, fecha_evento DESC);
CREATE INDEX ix_part_fecha_brin ON historial_estado_part USING brin (fecha_evento);

INSERT INTO historial_estado_part SELECT * FROM historial_estado;
ANALYZE historial_estado_part;

\echo
\echo '=== PARTICIONADO Q2b. Rango sargable: partition pruning (solo se lee agosto-2026) ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM historial_estado_part
WHERE fecha_evento >= timestamptz '2026-08-01'
  AND fecha_evento <  timestamptz '2026-09-01';

\echo
\echo '=== PARTICIONADO Q2a. NO sargable: sin pruning, recorre las 24 particiones ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM historial_estado_part
WHERE date_trunc('month', fecha_evento) = timestamptz '2026-08-01';

\echo
\echo '=== PARTICIONADO Q1 con ventana de fechas: pruning + índice compuesto local ==='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id_historial, id_estado, fecha_evento, usuario
FROM historial_estado_part
WHERE id_operacion = 'OP-004242'
  AND fecha_evento >= timestamptz '2026-10-01'
ORDER BY fecha_evento DESC
LIMIT 20;

-- =============================================================================
-- T5. Mantenimiento: VACUUM/ANALYZE y autovacuum más agresivo para la tabla grande
-- =============================================================================
-- Con el factor por defecto (20 %), en 100M de filas autovacuum esperaría 20M de filas muertas.
ALTER TABLE historial_estado SET (
    autovacuum_vacuum_scale_factor  = 0.01,
    autovacuum_analyze_scale_factor = 0.005
);
VACUUM (ANALYZE) historial_estado;

\echo
\echo '=== Estado de mantenimiento ==='
SELECT relname AS tabla, n_live_tup AS filas_vivas, n_dead_tup AS filas_muertas,
       last_vacuum IS NOT NULL AS vacuum_hecho, last_analyze IS NOT NULL AS analyze_hecho
FROM pg_stat_user_tables
WHERE schemaname = 'optimizacion' AND relname = 'historial_estado';

-- =============================================================================
-- T6. Archivado frío: desacoplar el mes más antiguo (sin bloquear la tabla madre)
-- =============================================================================
ALTER TABLE historial_estado_part DETACH PARTITION historial_estado_p2025_01 CONCURRENTLY;

\echo
\echo '=== Archivado: enero-2025 ya no forma parte de la tabla caliente ==='
SELECT (SELECT count(*) FROM historial_estado_part)     AS filas_tabla_caliente,
       (SELECT count(*) FROM historial_estado_p2025_01) AS filas_mes_desacoplado;

-- Pasos siguientes (fuera de este script, porque escriben fuera de la base de datos):
--   1) Exportar la partición desacoplada a S3 en Parquet, p. ej.
--        s3://<bucket>/archive/historial_estado/anio=2025/mes=1/part-0000.parquet
--      - En RDS/Aurora: SELECT aws_s3.query_export_to_s3('SELECT * FROM historial_estado_p2025_01', ...);
--      - En local: COPY ... TO STDOUT (CSV) -> pandas/pyarrow -> etl.load.cargar_parquet_s3
--   2) Verificar conteo en Athena (tabla externa particionada) = conteo en PostgreSQL.
--   3) DROP TABLE historial_estado_p2025_01;   -- solo tras verificar el archivo
--   4) Regla de ciclo de vida S3: archive/ -> Glacier Instant Retrieval a los 90 días.
