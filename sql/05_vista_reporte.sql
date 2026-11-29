-- =============================================================================
-- Fase 3 - Vista de origen del reporte "Indicadores de Costos de Operación Marítima"
--
-- Ejecutar:  python tareas.py db-sql --archivo 05_vista_reporte.sql
--
-- Re-ejecutable: CREATE OR REPLACE VIEW (no borra datos; la vista no guarda filas).
-- El JRXML (reports/costos_operacion_maritima.jrxml) consulta SOLO esta vista:
--   - aísla al reporte del modelo 3NF (si cambia una tabla, se ajusta la vista y no el JRXML);
--   - los alias de esta vista son exactamente los $F{...} del JRXML;
--   - el data source de JasperReports Server puede usar un rol que solo lea esta vista.
-- OP-2026-006 no aparece porque no está en la capa curada (cuarentena, Fase 2).
-- =============================================================================
\set ON_ERROR_STOP on
SET client_min_messages = warning;
SET search_path = public;

CREATE OR REPLACE VIEW vw_reporte_costos_maritimos AS
SELECT
    po.nombre            AS puerto_origen,        -- nombre (ROTTERDAM), no el UN/LOCODE
    e.codigo             AS estado_actual,        -- MAYÚSCULAS: 'EN TRANSITO', 'ADUANA' (CHECK en el catálogo)
    o.id_operacion       AS id_operacion,
    o.contenedor_num     AS contenedor_num,
    tc.nombre            AS tipo_carga,
    o.peso_kg            AS peso_kg,              -- NUMERIC(10,2) -> java.math.BigDecimal
    o.costo_usd          AS costo_usd,            -- NUMERIC(12,2) -> java.math.BigDecimal (nunca float)
    o.fecha_arribo       AS fecha_arribo,
    t.nombre             AS nombre_transportista
FROM operacion o
JOIN puerto           po ON po.codigo_unlocode = o.puerto_origen
JOIN estado_operacion e  ON e.id_estado        = o.id_estado_actual
JOIN tipo_carga       tc ON tc.id_tipo_carga   = o.id_tipo_carga
JOIN transportista    t  ON t.id_transportista = o.id_transportista;
-- INNER JOIN es seguro: todas las FK de operacion son NOT NULL, así que no se pierden filas.
-- Sin ORDER BY aquí: el orden lo fija la consulta del reporte (ORDER BY puerto_origen, estado_actual).

COMMENT ON VIEW vw_reporte_costos_maritimos IS
    'Fuente del reporte Jasper de costos marítimos (Fase 3). Una fila por operación curada.';

-- Mínimo privilegio: rol SIN login que solo puede leer la vista. En JasperReports Server
-- el data source usaría un usuario de login miembro de este rol (su clave va en el gestor
-- de secretos, nunca en este repo). No recibe permisos sobre las tablas base.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rol_reporte_lectura') THEN
        CREATE ROLE rol_reporte_lectura NOLOGIN;
    END IF;
END $$;
GRANT USAGE  ON SCHEMA public TO rol_reporte_lectura;
GRANT SELECT ON vw_reporte_costos_maritimos TO rol_reporte_lectura;

\echo
\echo '=== Vista vw_reporte_costos_maritimos (todas las operaciones curadas) ==='
SELECT * FROM vw_reporte_costos_maritimos ORDER BY puerto_origen, estado_actual, id_operacion;

\echo '=== Control: lo que el reporte debe mostrar con el filtro por defecto (EN TRANSITO, ADUANA) ==='
SELECT puerto_origen,
       count(*)                                AS operaciones,
       sum(costo_usd)                          AS total_costo_usd,
       round(avg(peso_kg), 2)                  AS promedio_peso_kg
FROM vw_reporte_costos_maritimos
WHERE estado_actual IN ('EN TRANSITO', 'ADUANA')
GROUP BY ROLLUP (puerto_origen)
ORDER BY puerto_origen NULLS LAST;
