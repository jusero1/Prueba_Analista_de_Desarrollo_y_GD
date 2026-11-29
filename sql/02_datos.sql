-- =============================================================================
-- Fase 1 - Carga inicial: catálogos + las 5 operaciones válidas del CSV
--
-- Idempotente: ON CONFLICT DO NOTHING en todo. Re-ejecutar no falla ni duplica.
-- Es una carga SEMILLA: no sobrescribe estados ya existentes. Los cambios de estado
-- posteriores van por transacción con historial (sql/03_demo_acid.sql), nunca por
-- una recarga silenciosa que borraría la trazabilidad.
--
-- Los valores son la salida de la ETL de la Fase 2 (texto en MAYÚSCULAS, "NULL" -> nulo).
--
-- POR QUÉ OP-2026-006 NO ENTRA:
--   peso_kg = -500.00          -> viola ck_operacion_peso_positivo
--   estado  = 'DESCONOCIDO'    -> no existe en estado_operacion (violaría la FK)
--   TR-99 'Transportes Desconocidos' con contacto "NULL" -> transportista no verificado;
--                                 no se da de alta en el catálogo maestro por un registro inválido
--   costo_usd = 0.00           -> permitido por la BD (>= 0), pero sospechoso junto con lo anterior
--   La ETL lo envía a cuarentena (quarantine/ en S3) con sus motivos: no se borra en silencio
--   ni se "arregla" inventando datos. Si se intentara insertar aquí, la BD lo rechazaría.
-- =============================================================================
\set ON_ERROR_STOP on
SET client_min_messages = warning;
SET search_path = public;

BEGIN;

-- Staging: las 5 filas planas, tal como salen de la ETL (1NF: un valor atómico por celda).
CREATE TEMP TABLE stg_operacion (
    id_operacion TEXT, contenedor_num TEXT, tipo_carga TEXT, peso_kg NUMERIC(10,2),
    puerto_origen TEXT, puerto_destino TEXT, id_transportista TEXT, nombre_transportista TEXT,
    contacto_transportista TEXT, fecha_arribo DATE, estado_actual TEXT,
    coordinador_asignado TEXT, bodega_destino TEXT, costo_usd NUMERIC(12,2)
) ON COMMIT DROP;

INSERT INTO stg_operacion VALUES
('OP-2026-001','MRKU9876543','REFRIGERADO',24500.50,'ROTTERDAM','BUENAVENTURA','TR-09','LOGISTICA DEL PACIFICO S.A.','soporte@logpacific.com','2026-08-15','ENTREGADO','CARLOS MENDOZA','BODEGA PRINCIPAL CALI',1500.00),
('OP-2026-002','MSCU1234567','CARGA GENERAL',18200.00,'SHANGHAI','BUENAVENTURA','TR-02','TRANSPORTES ROLDAN EXPRESS','contacto@roldanexp.com','2026-08-18','EN TRANSITO','ANA MARIA GOMEZ','CENTRO DISTRIBUCION BOGOTA',2100.00),
('OP-2026-003','CMAU4567890','PELIGROSO (QUIMICOS)',12000.75,'HOUSTON','CARTAGENA','TR-09','LOGISTICA DEL PACIFICO S.A.','soporte@logpacific.com','2026-08-22','ADUANA','CARLOS MENDOZA','TERMINAL MARITIMO MANGA',3400.00),
('OP-2026-004','MRKU8881112','REFRIGERADO',26000.00,'ROTTERDAM','BUENAVENTURA','TR-09','LOGISTICA DEL PACIFICO S.A.','soporte@logpacific.com','2026-08-24','RETRASADO','CARLOS MENDOZA','BODEGA PRINCIPAL CALI',1650.00),
('OP-2026-005','HPLU5554443','CARGA GENERAL',19500.00,'MANZANILLO','CARTAGENA','TR-02','TRANSPORTES ROLDAN EXPRESS','contacto@roldanexp.com','2026-08-25','EN TRANSITO','ANA MARIA GOMEZ','CENTRO DISTRIBUCION BOGOTA',1890.00);

-- ---------------------------------------------------------------- catálogos
INSERT INTO estado_operacion (id_estado, codigo, es_final) VALUES
    (1, 'EN TRANSITO', false),
    (2, 'ADUANA',      false),
    (3, 'RETRASADO',   false),
    (4, 'ENTREGADO',   true)
ON CONFLICT DO NOTHING;

-- Puertos: el CSV solo trae el nombre; el UN/LOCODE y el país son enriquecimiento (supuesto).
-- TUMACO se incluye porque la redirección de la Fase 4 lo necesita como destino válido.
INSERT INTO puerto (codigo_unlocode, nombre, pais_iso2) VALUES
    ('NLRTM', 'ROTTERDAM',    'NL'),
    ('CNSHA', 'SHANGHAI',     'CN'),
    ('USHOU', 'HOUSTON',      'US'),
    ('MXZLO', 'MANZANILLO',   'MX'),   -- supuesto: Manzanillo (Colima, México), no el de Panamá
    ('COBUN', 'BUENAVENTURA', 'CO'),
    ('COCTG', 'CARTAGENA',    'CO'),
    ('COTCO', 'TUMACO',       'CO')
ON CONFLICT DO NOTHING;

INSERT INTO transportista (id_transportista, nombre, contacto_email)
SELECT DISTINCT id_transportista, nombre_transportista, contacto_transportista
FROM stg_operacion
ON CONFLICT DO NOTHING;

INSERT INTO tipo_carga (nombre, es_peligrosa, requiere_frio)
SELECT DISTINCT tipo_carga, tipo_carga LIKE 'PELIGROSO%', tipo_carga = 'REFRIGERADO'
FROM stg_operacion
ON CONFLICT DO NOTHING;

INSERT INTO coordinador (nombre)
SELECT DISTINCT coordinador_asignado FROM stg_operacion
ON CONFLICT DO NOTHING;

INSERT INTO bodega (nombre)
SELECT DISTINCT bodega_destino FROM stg_operacion
ON CONFLICT DO NOTHING;

INSERT INTO contenedor (contenedor_num)
SELECT DISTINCT contenedor_num FROM stg_operacion
ON CONFLICT DO NOTHING;

-- ---------------------------------------------------------------- operaciones
-- Los JOIN traducen texto -> llave. Un nombre que no exista en el catálogo hace que la fila
-- no aparezca; por eso al final se compara el conteo (5) y se aborta si no cuadra.
INSERT INTO operacion (id_operacion, contenedor_num, id_tipo_carga, peso_kg, puerto_origen,
                       puerto_destino, id_transportista, fecha_arribo, id_estado_actual,
                       id_coordinador, id_bodega_destino, costo_usd)
SELECT s.id_operacion, s.contenedor_num, tc.id_tipo_carga, s.peso_kg, po.codigo_unlocode,
       pd.codigo_unlocode, s.id_transportista, s.fecha_arribo, e.id_estado,
       c.id_coordinador, b.id_bodega, s.costo_usd
FROM stg_operacion s
JOIN tipo_carga       tc ON tc.nombre = s.tipo_carga
JOIN puerto           po ON po.nombre = s.puerto_origen
JOIN puerto           pd ON pd.nombre = s.puerto_destino
JOIN estado_operacion e  ON e.codigo  = s.estado_actual
JOIN coordinador      c  ON c.nombre  = s.coordinador_asignado
JOIN bodega           b  ON b.nombre  = s.bodega_destino
ON CONFLICT (id_operacion) DO NOTHING;

-- Evento inicial de trazabilidad: el CSV solo dice el estado ACTUAL, no cuándo se alcanzó.
-- Supuesto: se registra con la fecha fija de la carga (fija => idempotente con uq_historial_evento).
INSERT INTO historial_estado (id_operacion, id_estado, fecha_evento, usuario, observacion)
SELECT o.id_operacion, o.id_estado_actual, TIMESTAMPTZ '2026-11-29 00:00:00-05',
       'carga_inicial', 'Estado tomado del CSV operaciones_logisticas.csv'
FROM operacion o
JOIN stg_operacion s USING (id_operacion)
ON CONFLICT ON CONSTRAINT uq_historial_evento DO NOTHING;

-- Control de cuadre: si falta alguna de las 5 operaciones, la transacción completa se revierte.
DO $$
DECLARE n int;
BEGIN
    SELECT count(*) INTO n FROM operacion o JOIN stg_operacion s USING (id_operacion);
    IF n <> 5 THEN
        RAISE EXCEPTION 'Carga incompleta: % de 5 operaciones (revisar catálogos)', n;
    END IF;
END $$;

COMMIT;

\echo
\echo '=== Conteo por tabla tras la carga ==='
SELECT 'transportista' AS tabla, count(*) AS filas FROM transportista
UNION ALL SELECT 'puerto',           count(*) FROM puerto
UNION ALL SELECT 'tipo_carga',       count(*) FROM tipo_carga
UNION ALL SELECT 'estado_operacion', count(*) FROM estado_operacion
UNION ALL SELECT 'coordinador',      count(*) FROM coordinador
UNION ALL SELECT 'bodega',           count(*) FROM bodega
UNION ALL SELECT 'contenedor',       count(*) FROM contenedor
UNION ALL SELECT 'operacion',        count(*) FROM operacion
UNION ALL SELECT 'historial_estado', count(*) FROM historial_estado;

\echo '=== Operaciones (reconstruidas con JOIN: el CSV plano sale de nuevo sin redundancia guardada) ==='
SELECT o.id_operacion, po.nombre AS puerto_origen, pd.nombre AS puerto_destino,
       e.codigo AS estado_actual, t.nombre AS transportista, o.peso_kg, o.costo_usd
FROM operacion o
JOIN puerto po           ON po.codigo_unlocode = o.puerto_origen
JOIN puerto pd           ON pd.codigo_unlocode = o.puerto_destino
JOIN estado_operacion e  ON e.id_estado = o.id_estado_actual
JOIN transportista t     USING (id_transportista)
ORDER BY o.id_operacion;

\echo '=== Prueba negativa: la BD rechaza OP-2026-006 aunque alguien salte la ETL ==='
SET client_min_messages = notice;
DO $$
BEGIN
    -- 1) Tal cual viene: TR-99 no existe en el catálogo.
    BEGIN
        INSERT INTO contenedor VALUES ('MSCU9998887');
        INSERT INTO operacion (id_operacion, contenedor_num, id_tipo_carga, peso_kg, puerto_origen,
               puerto_destino, id_transportista, fecha_arribo, id_estado_actual, id_coordinador,
               id_bodega_destino, costo_usd)
        VALUES ('OP-2026-006', 'MSCU9998887', 1, 500.00, 'CNSHA', 'COBUN', 'TR-99',
                '2026-08-26', 1, 1, 1, 0.00);
        RAISE EXCEPTION 'ERROR DE MODELO: se aceptó un transportista inexistente';
    EXCEPTION WHEN foreign_key_violation THEN
        RAISE NOTICE 'OP-2026-006 rechazada (FK): %', SQLERRM;
    END;
    -- 2) Aunque se "corrigiera" el transportista, el peso negativo no pasa.
    BEGIN
        INSERT INTO contenedor VALUES ('MSCU9998887');
        INSERT INTO operacion (id_operacion, contenedor_num, id_tipo_carga, peso_kg, puerto_origen,
               puerto_destino, id_transportista, fecha_arribo, id_estado_actual, id_coordinador,
               id_bodega_destino, costo_usd)
        VALUES ('OP-2026-006', 'MSCU9998887', 1, -500.00, 'CNSHA', 'COBUN', 'TR-02',
                '2026-08-26', 1, 1, 1, 0.00);
        RAISE EXCEPTION 'ERROR DE MODELO: se aceptó un peso negativo';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'OP-2026-006 rechazada (CHECK): %', SQLERRM;
    END;
    -- Cada bloque BEGIN/EXCEPTION es un savepoint: lo insertado dentro se revierte.
END $$;
SET client_min_messages = warning;
