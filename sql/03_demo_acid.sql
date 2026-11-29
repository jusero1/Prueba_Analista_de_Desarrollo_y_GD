-- =============================================================================
-- Fase 1 - Demostración ACID: "actualizar el estado de un contenedor y registrar su
-- trazabilidad" como UNA sola transacción.
--
-- Ejecutar (tras db-ddl):  python tareas.py db-acid
--
--   Caso 1  OP-2026-002  EN TRANSITO -> ADUANA      UPDATE + INSERT  -> COMMIT  (persiste)
--   Caso 2  OP-2026-005  EN TRANSITO -> ADUANA      UPDATE ok, INSERT falla (FK) -> ROLLBACK
--           (incluye una 2.ª sesión vía dblink: MVCC y bloqueo de fila FOR UPDATE)
--   Caso 3  Alternativa con TRIGGER (se crea y se prueba dentro de una transacción que se
--           revierte: en PostgreSQL el DDL también es transaccional)
--   Final   Compensación: OP-2026-002 vuelve a EN TRANSITO (también trazada), para que la demo
--           sea re-ejecutable y la BD coincida con el CSV que usa el reporte de la Fase 3.
-- =============================================================================
\set ON_ERROR_STOP on
\pset pager off
SET client_min_messages = warning;
SET search_path = public;
SET timezone = 'America/Bogota';

CREATE EXTENSION IF NOT EXISTS dblink;   -- solo para simular una segunda sesión concurrente

-- Vista auxiliar de la demo (temporal: desaparece al cerrar la sesión)
CREATE TEMP VIEW v_estado AS
SELECT o.id_operacion, e.codigo AS estado_actual,
       (SELECT count(*) FROM historial_estado h WHERE h.id_operacion = o.id_operacion) AS eventos_historial
FROM operacion o JOIN estado_operacion e ON e.id_estado = o.id_estado_actual
WHERE o.id_operacion IN ('OP-2026-002', 'OP-2026-005');

\echo
\echo '############ ESTADO INICIAL ############'
SELECT * FROM v_estado ORDER BY 1;

-- =============================================================================
\echo
\echo '############ CASO 1: transacción exitosa (COMMIT) ############'
-- =============================================================================
BEGIN;  -- READ COMMITTED (nivel por defecto de PostgreSQL)

-- 1) Bloqueo pesimista de la fila: nadie más puede cambiar esta operación hasta COMMIT/ROLLBACK.
SELECT id_operacion, id_estado_actual FROM operacion
WHERE id_operacion = 'OP-2026-002' FOR UPDATE;

-- 2) Paso 1: actualizar el estado (la condición sobre el estado previo evita saltos inválidos).
UPDATE operacion SET id_estado_actual = (SELECT id_estado FROM estado_operacion WHERE codigo = 'ADUANA')
WHERE id_operacion = 'OP-2026-002'
  AND id_estado_actual = (SELECT id_estado FROM estado_operacion WHERE codigo = 'EN TRANSITO');

-- 3) Paso 2: registrar la trazabilidad.
INSERT INTO historial_estado (id_operacion, id_estado, usuario, observacion)
VALUES ('OP-2026-002', (SELECT id_estado FROM estado_operacion WHERE codigo = 'ADUANA'),
        'demo_acid', 'Arribo a Buenaventura: inicia inspección aduanera');

COMMIT;

\echo '--- Después del COMMIT: el estado cambió Y hay un evento más (ambos o ninguno) ---'
SELECT * FROM v_estado ORDER BY 1;
SELECT h.id_operacion, e.codigo AS estado, h.usuario, h.observacion
FROM historial_estado h JOIN estado_operacion e USING (id_estado)
WHERE h.id_operacion = 'OP-2026-002' ORDER BY h.fecha_evento;

-- =============================================================================
\echo
\echo '############ CASO 2: falla el 2.º paso -> ROLLBACK ############'
-- =============================================================================
\echo '--- ANTES ---'
SELECT * FROM v_estado WHERE id_operacion = 'OP-2026-005';

SELECT dblink_connect('sesion_b', 'dbname=logistica user=logistica');

\set ON_ERROR_STOP off
BEGIN;

SELECT id_operacion, id_estado_actual FROM operacion
WHERE id_operacion = 'OP-2026-005' FOR UPDATE;

-- Paso 1: OK
UPDATE operacion SET id_estado_actual = (SELECT id_estado FROM estado_operacion WHERE codigo = 'ADUANA')
WHERE id_operacion = 'OP-2026-005';

\echo '--- Dentro de la transacción (sesión A, sin COMMIT): ya se ve ADUANA ---'
SELECT * FROM v_estado WHERE id_operacion = 'OP-2026-005';

\echo '--- Aislamiento (sesión B concurrente): MVCC -> lee la versión confirmada, sin bloquearse ---'
SELECT * FROM dblink('sesion_b',
    $q$SELECT e.codigo FROM operacion o JOIN estado_operacion e ON e.id_estado = o.id_estado_actual
       WHERE o.id_operacion = 'OP-2026-005'$q$) AS t(estado_visto_por_sesion_b text);

\echo '--- Aislamiento (sesión B): intentar modificar la misma fila -> bloqueada por FOR UPDATE ---'
SET client_min_messages = notice;
SELECT dblink_exec('sesion_b',
    $q$SELECT 1 FROM operacion WHERE id_operacion = 'OP-2026-005' FOR UPDATE NOWAIT$q$,
    false) AS resultado_sesion_b;   -- false = no propagar el error a la sesión A
SET client_min_messages = warning;
SELECT dblink_error_message('sesion_b') AS error_en_sesion_b;

-- Paso 2: FALLA. Se simula un estado que no existe en el catálogo (id 99) -> viola la FK.
INSERT INTO historial_estado (id_operacion, id_estado, usuario, observacion)
VALUES ('OP-2026-005', 99, 'demo_acid', 'Este INSERT viola la FK de id_estado');

-- Tras un error, PostgreSQL deja la transacción "abortada": rechaza todo lo demás...
SELECT 'cualquier otra sentencia' AS intento;

-- ...y aunque la aplicación pida COMMIT, el servidor responde ROLLBACK.
COMMIT;
\set ON_ERROR_STOP on

\echo '--- DESPUÉS: el UPDATE del paso 1 se revirtió; el historial no cambió ---'
SELECT * FROM v_estado WHERE id_operacion = 'OP-2026-005';
SELECT dblink_disconnect('sesion_b');

-- =============================================================================
\echo
\echo '############ CASO 3 (alternativa): trigger de trazabilidad ############'
-- Garantiza la traza aunque un desarrollador olvide el INSERT. Se prueba dentro de una
-- transacción que se revierte: no queda instalado (la demo principal usa el INSERT explícito).
-- =============================================================================
BEGIN;

CREATE FUNCTION fn_trazar_cambio_estado() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO historial_estado (id_operacion, id_estado, usuario, observacion)
    VALUES (NEW.id_operacion, NEW.id_estado_actual, current_user, 'Registrado por trigger');
    RETURN NEW;
END $$;

CREATE TRIGGER trg_operacion_historial
AFTER UPDATE OF id_estado_actual ON operacion
FOR EACH ROW WHEN (OLD.id_estado_actual IS DISTINCT FROM NEW.id_estado_actual)
EXECUTE FUNCTION fn_trazar_cambio_estado();

UPDATE operacion SET id_estado_actual = (SELECT id_estado FROM estado_operacion WHERE codigo = 'RETRASADO')
WHERE id_operacion = 'OP-2026-005';   -- solo UPDATE, sin INSERT manual

\echo '--- El trigger insertó el evento por sí solo (misma transacción) ---'
SELECT h.id_operacion, e.codigo AS estado, h.observacion
FROM historial_estado h JOIN estado_operacion e USING (id_estado)
WHERE h.id_operacion = 'OP-2026-005' ORDER BY h.fecha_evento;

ROLLBACK;

\echo '--- Tras ROLLBACK: ni trigger, ni cambio, ni evento ---'
SELECT count(*) AS triggers_instalados FROM pg_trigger WHERE tgname = 'trg_operacion_historial';
SELECT * FROM v_estado WHERE id_operacion = 'OP-2026-005';

-- =============================================================================
\echo
\echo '############ COMPENSACIÓN: devolver OP-2026-002 a EN TRANSITO ############'
-- Un hecho confirmado no se "borra": se compensa con otra transacción, también trazada
-- (misma idea que una Saga). Así la demo es re-ejecutable y el reporte cuadra con el CSV.
-- =============================================================================
BEGIN;
SELECT 1 FROM operacion WHERE id_operacion = 'OP-2026-002' FOR UPDATE;
UPDATE operacion SET id_estado_actual = (SELECT id_estado FROM estado_operacion WHERE codigo = 'EN TRANSITO')
WHERE id_operacion = 'OP-2026-002';
INSERT INTO historial_estado (id_operacion, id_estado, usuario, observacion)
VALUES ('OP-2026-002', (SELECT id_estado FROM estado_operacion WHERE codigo = 'EN TRANSITO'),
        'demo_acid', 'Compensación de la demo ACID');
COMMIT;

\echo '############ ESTADO FINAL (igual al inicial; el historial conserva toda la traza) ############'
SELECT * FROM v_estado ORDER BY 1;
