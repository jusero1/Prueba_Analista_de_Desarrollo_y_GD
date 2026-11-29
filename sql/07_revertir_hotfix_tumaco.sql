-- =============================================================================
-- Fase 4 - Reversión del hotfix v1.0.1 (Buenaventura -> Tumaco)
--
-- Ejecutar:  python tareas.py db-sql --archivo 07_revertir_hotfix_tumaco.sql
--
-- Restaura puerto_destino y costo_usd desde los valores ORIGINALES guardados en
-- ajuste_regla_negocio (no recalcula "dividiendo entre 1.12": eso podría no devolver
-- el centavo exacto). No borra la auditoría: marca revertido_en, así queda constancia
-- de que el ajuste existió y de cuándo se deshizo. Idempotente: sin ajustes vigentes, no hace nada.
-- Después de revertir, 06_hotfix_tumaco.sql se puede volver a aplicar (índice parcial).
-- =============================================================================
\set ON_ERROR_STOP on
SET client_min_messages = warning;
SET search_path = public;

BEGIN;

WITH vigentes AS (
    UPDATE ajuste_regla_negocio
    SET revertido_en = now()
    WHERE regla = 'bloqueo_buenaventura_2026' AND revertido_en IS NULL
    RETURNING id_operacion, puerto_destino_original, costo_usd_original
)
UPDATE operacion o
SET puerto_destino = v.puerto_destino_original,
    costo_usd      = v.costo_usd_original
FROM vigentes v
WHERE o.id_operacion = v.id_operacion;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM ajuste_regla_negocio
               WHERE regla = 'bloqueo_buenaventura_2026' AND revertido_en IS NULL) THEN
        RAISE EXCEPTION 'Reversión incompleta: quedan ajustes vigentes';
    END IF;
END $$;

COMMIT;

\echo
\echo '=== Operaciones tras la reversión (valores originales) ==='
SELECT o.id_operacion, pd.nombre AS puerto_destino, o.costo_usd
FROM operacion o JOIN puerto pd ON pd.codigo_unlocode = o.puerto_destino
ORDER BY o.id_operacion;
