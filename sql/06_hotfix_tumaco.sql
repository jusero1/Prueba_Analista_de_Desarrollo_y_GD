-- =============================================================================
-- Fase 4 - Hotfix v1.0.1: redirección Buenaventura -> Tumaco con recargo del 12 %
--
-- Ejecutar:  python tareas.py db-sql --archivo 06_hotfix_tumaco.sql
-- Revertir:  python tareas.py db-sql --archivo 07_revertir_hotfix_tumaco.sql
--
-- Es la misma regla que la ETL aplica con el feature flag `bloqueo_buenaventura_2026`
-- (config/pipeline.yaml, ADR-004), llevada a la base que alimenta el reporte Jasper.
--
-- Garantías:
--   - Atómico: todo va en UNA transacción; si un control falla, ROLLBACK y nada cambia.
--   - Idempotente: solo toca operaciones que siguen en COBUN y sin ajuste vigente de esta
--     regla; re-ejecutarlo no aplica un segundo recargo (2352.00 nunca pasa a 2634.24).
--   - Auditado: antes de cambiar cada fila se guarda el valor original (puerto y costo),
--     quién y cuándo, en ajuste_regla_negocio (append-only). Es la base de la reversión.
--   - Excluye ENTREGADO (OP-2026-001): una entrega cumplida no se re-enruta ni se re-factura.
--     OP-2026-006 no existe en esta base (cuarentena, Fase 2), así que nunca se recalcula.
--
-- No se usa historial_estado: la redirección no es un cambio de ESTADO de la operación,
-- y mezclarla ahí rompería el significado de esa tabla (Fase 1, ADR-008).
-- =============================================================================
\set ON_ERROR_STOP on
SET client_min_messages = warning;
SET search_path = public;

BEGIN;

-- -----------------------------------------------------------------------------
-- 1) Migración aditiva (re-ejecutable): tabla de auditoría de reglas de negocio
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ajuste_regla_negocio (
    id_ajuste                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_operacion             VARCHAR(20)   NOT NULL REFERENCES operacion (id_operacion) ON DELETE RESTRICT,
    regla                    VARCHAR(60)   NOT NULL,     -- = nombre de la regla en config/pipeline.yaml
    puerto_destino_original  CHAR(5)       NOT NULL REFERENCES puerto (codigo_unlocode),
    puerto_destino_nuevo     CHAR(5)       NOT NULL REFERENCES puerto (codigo_unlocode),
    costo_usd_original       NUMERIC(12,2) NOT NULL,
    costo_usd_nuevo          NUMERIC(12,2) NOT NULL,
    recargo_pct              NUMERIC(5,4)  NOT NULL,
    fecha_ajuste             TIMESTAMPTZ   NOT NULL DEFAULT now(),
    usuario                  VARCHAR(50)   NOT NULL DEFAULT current_user,
    revertido_en             TIMESTAMPTZ,                -- NULL = ajuste vigente
    CONSTRAINT ck_ajuste_recargo CHECK (recargo_pct >= 0)
);

-- A lo sumo UN ajuste vigente por (operación, regla): es el candado de idempotencia en la BD.
-- Parcial (WHERE revertido_en IS NULL) para poder re-aplicar después de una reversión.
CREATE UNIQUE INDEX IF NOT EXISTS uq_ajuste_vigente
    ON ajuste_regla_negocio (id_operacion, regla) WHERE revertido_en IS NULL;

COMMENT ON TABLE ajuste_regla_negocio IS
    'Auditoría append-only de cambios de datos por reglas de negocio (p. ej. hotfix Tumaco, v1.0.1).';

-- -----------------------------------------------------------------------------
-- 2) Aplicar la regla (una sola sentencia: auditar y actualizar a la vez)
--    Parámetros de la regla, iguales a config/pipeline.yaml -> bloqueo_buenaventura_2026
-- -----------------------------------------------------------------------------
WITH regla AS (
    SELECT 'bloqueo_buenaventura_2026'::varchar AS nombre,
           'COBUN'::char(5)                     AS puerto_original,   -- BUENAVENTURA
           'COTCO'::char(5)                     AS puerto_nuevo,      -- TUMACO
           0.12::numeric(5,4)                   AS recargo_pct,
           ARRAY['ENTREGADO']::varchar[]        AS estados_excluidos
),
candidatas AS (
    SELECT o.id_operacion, o.puerto_destino, o.costo_usd
    FROM operacion o
    JOIN estado_operacion e ON e.id_estado = o.id_estado_actual
    CROSS JOIN regla r
    WHERE o.puerto_destino = r.puerto_original
      AND e.codigo <> ALL (r.estados_excluidos)
      AND NOT EXISTS (SELECT 1 FROM ajuste_regla_negocio a
                      WHERE a.id_operacion = o.id_operacion
                        AND a.regla = r.nombre
                        AND a.revertido_en IS NULL)
    FOR UPDATE OF o          -- bloquea las filas: nadie las cambia mientras se recalculan
),
auditadas AS (
    INSERT INTO ajuste_regla_negocio (id_operacion, regla, puerto_destino_original, puerto_destino_nuevo,
                                      costo_usd_original, costo_usd_nuevo, recargo_pct)
    SELECT c.id_operacion, r.nombre, c.puerto_destino, r.puerto_nuevo,
           c.costo_usd,
           round(c.costo_usd * (1 + r.recargo_pct), 2),   -- NUMERIC: medio hacia arriba = ROUND_HALF_UP
           r.recargo_pct
    FROM candidatas c CROSS JOIN regla r
    RETURNING id_operacion, puerto_destino_nuevo, costo_usd_nuevo
)
UPDATE operacion o
SET puerto_destino = a.puerto_destino_nuevo,
    costo_usd      = a.costo_usd_nuevo
FROM auditadas a
WHERE o.id_operacion = a.id_operacion;

-- -----------------------------------------------------------------------------
-- 3) Controles: si algo no cuadra con el impacto analizado, se revierte TODO
-- -----------------------------------------------------------------------------
DO $$
DECLARE
    n_vigentes   int;
    n_pendientes int;
    n_entregados int;
    n_descuadre  int;
BEGIN
    SELECT count(*) INTO n_vigentes
    FROM ajuste_regla_negocio WHERE regla = 'bloqueo_buenaventura_2026' AND revertido_en IS NULL;

    -- Ninguna operación no entregada debe seguir con destino Buenaventura.
    SELECT count(*) INTO n_pendientes
    FROM operacion o JOIN estado_operacion e ON e.id_estado = o.id_estado_actual
    WHERE o.puerto_destino = 'COBUN' AND e.codigo <> 'ENTREGADO';

    -- Esta ejecución no debe haber ajustado ninguna operación ENTREGADA.
    -- fecha_ajuste = now() identifica las filas de ESTA transacción (now() es fijo dentro de la tx);
    -- una operación ajustada en tránsito que se entregue después conserva su ajuste legítimo.
    SELECT count(*) INTO n_entregados
    FROM ajuste_regla_negocio a
    JOIN operacion o        ON o.id_operacion = a.id_operacion
    JOIN estado_operacion e ON e.id_estado    = o.id_estado_actual
    WHERE a.regla = 'bloqueo_buenaventura_2026' AND a.revertido_en IS NULL AND e.codigo = 'ENTREGADO'
      AND a.fecha_ajuste = now();

    -- El valor en operacion debe ser exactamente el auditado (sin recargo doble).
    SELECT count(*) INTO n_descuadre
    FROM ajuste_regla_negocio a JOIN operacion o USING (id_operacion)
    WHERE a.regla = 'bloqueo_buenaventura_2026' AND a.revertido_en IS NULL
      AND (o.costo_usd <> a.costo_usd_nuevo OR o.puerto_destino <> a.puerto_destino_nuevo
           OR a.costo_usd_nuevo <> round(a.costo_usd_original * (1 + a.recargo_pct), 2));

    -- Impacto analizado con el negocio: 2 operaciones (OP-2026-002 y OP-2026-004).
    -- Si la realidad difiere (llegaron datos nuevos), se aborta y se vuelve a analizar.
    IF n_vigentes <> 2 OR n_pendientes <> 0 OR n_entregados <> 0 OR n_descuadre <> 0 THEN
        RAISE EXCEPTION 'Hotfix Tumaco abortado: vigentes=% (esperado 2), pendientes=%, entregados=%, descuadre=%',
            n_vigentes, n_pendientes, n_entregados, n_descuadre;
    END IF;
    RAISE NOTICE 'Hotfix Tumaco OK: % ajustes vigentes, 0 pendientes en COBUN, 0 descuadres', n_vigentes;
END $$;

COMMIT;

\echo
\echo '=== Operaciones tras el hotfix (OP-2026-001 ENTREGADO sigue en COBUN con 1500.00) ==='
SELECT o.id_operacion, e.codigo AS estado, pd.nombre AS puerto_destino, o.costo_usd
FROM operacion o
JOIN estado_operacion e ON e.id_estado = o.id_estado_actual
JOIN puerto pd          ON pd.codigo_unlocode = o.puerto_destino
ORDER BY o.id_operacion;

\echo '=== Auditoría de la regla (valores originales para reversión) ==='
SELECT id_operacion, regla, puerto_destino_original AS origen_dest, puerto_destino_nuevo AS nuevo_dest,
       costo_usd_original, costo_usd_nuevo, recargo_pct, usuario,
       CASE WHEN revertido_en IS NULL THEN 'VIGENTE' ELSE 'REVERTIDO' END AS situacion
FROM ajuste_regla_negocio
ORDER BY id_ajuste;
