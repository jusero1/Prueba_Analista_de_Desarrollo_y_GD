-- =============================================================================
-- Fase 1 - Modelo relacional en 3NF (PostgreSQL 16)
--
-- Ejecutar:  python tareas.py db-up      (una vez)
--            python tareas.py db-ddl     (ejecuta 01_ddl.sql y 02_datos.sql en orden)
--
-- Re-ejecutable: CREATE ... IF NOT EXISTS. No borra nada: el historial es trazabilidad
-- y no se destruye al re-desplegar. Un cambio de estructura se haría con una migración
-- explícita (ALTER TABLE versionado), no con DROP + CREATE.
--
-- Esquema public. El esquema "optimizacion" (Fase 2, sql/04_optimizacion.sql) es
-- independiente y este script no lo toca.
-- =============================================================================
\set ON_ERROR_STOP on
SET client_min_messages = warning;   -- oculta los NOTICE "already exists, skipping"
SET search_path = public;

-- -----------------------------------------------------------------------------
-- Catálogos (eliminan la redundancia del CSV plano: cada hecho se guarda una vez)
-- -----------------------------------------------------------------------------

-- id_transportista -> nombre, contacto   (dependencia transitiva en el CSV)
CREATE TABLE IF NOT EXISTS transportista (
    id_transportista  VARCHAR(10)  PRIMARY KEY,
    nombre            VARCHAR(120) NOT NULL,
    contacto_email    VARCHAR(254),               -- opcional: un transportista puede no tener correo
    CONSTRAINT ck_transportista_id     CHECK (id_transportista ~ '^TR-[0-9]{2,}$'),
    CONSTRAINT ck_transportista_email  CHECK (contacto_email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$')
);

-- Puerto con código UN/LOCODE como llave natural (estándar internacional, estable).
CREATE TABLE IF NOT EXISTS puerto (
    codigo_unlocode  CHAR(5)      PRIMARY KEY,
    nombre           VARCHAR(80)  NOT NULL UNIQUE,
    pais_iso2        CHAR(2)      NOT NULL,
    CONSTRAINT ck_puerto_unlocode CHECK (codigo_unlocode ~ '^[A-Z]{2}[A-Z2-9]{3}$'),
    CONSTRAINT ck_puerto_pais     CHECK (pais_iso2 = substr(codigo_unlocode, 1, 2))
);

CREATE TABLE IF NOT EXISTS tipo_carga (
    id_tipo_carga  SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre         VARCHAR(60) NOT NULL UNIQUE,
    es_peligrosa   BOOLEAN     NOT NULL DEFAULT false,
    requiere_frio  BOOLEAN     NOT NULL DEFAULT false
);

-- Ids fijos (1..4) para que sean estables entre entornos; mismo tipo que en la Fase 2.
CREATE TABLE IF NOT EXISTS estado_operacion (
    id_estado  SMALLINT    PRIMARY KEY,
    codigo     VARCHAR(20) NOT NULL UNIQUE,
    es_final   BOOLEAN     NOT NULL DEFAULT false,
    CONSTRAINT ck_estado_mayusculas CHECK (codigo = upper(codigo))
);

CREATE TABLE IF NOT EXISTS coordinador (
    id_coordinador  SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre          VARCHAR(120) NOT NULL UNIQUE      -- supuesto: el nombre identifica (en real: id de empleado)
);

CREATE TABLE IF NOT EXISTS bodega (
    id_bodega  SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre     VARCHAR(120) NOT NULL UNIQUE
);

-- El contenedor es un activo físico que se reutiliza en muchas operaciones.
-- ISO 6346: 3 letras de propietario + categoría (U/J/Z) + 6 dígitos de serie + 1 dígito de control.
-- Se valida el FORMATO; el dígito de control no (ver supuestos en docs/entrega/fase1.md).
CREATE TABLE IF NOT EXISTS contenedor (
    contenedor_num      CHAR(11) PRIMARY KEY,
    codigo_propietario  CHAR(4)  GENERATED ALWAYS AS (substr(contenedor_num, 1, 4)) STORED,
    CONSTRAINT ck_contenedor_iso6346 CHECK (contenedor_num ~ '^[A-Z]{3}[UJZ][0-9]{7}$')
);

-- -----------------------------------------------------------------------------
-- Hecho principal: una fila por operación logística
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS operacion (
    id_operacion       VARCHAR(20)   PRIMARY KEY,
    contenedor_num     CHAR(11)      NOT NULL REFERENCES contenedor (contenedor_num)      ON DELETE RESTRICT,
    id_tipo_carga      SMALLINT      NOT NULL REFERENCES tipo_carga (id_tipo_carga)       ON DELETE RESTRICT,
    peso_kg            NUMERIC(10,2) NOT NULL,
    puerto_origen      CHAR(5)       NOT NULL REFERENCES puerto (codigo_unlocode)         ON DELETE RESTRICT,
    puerto_destino     CHAR(5)       NOT NULL REFERENCES puerto (codigo_unlocode)         ON DELETE RESTRICT,
    id_transportista   VARCHAR(10)   NOT NULL REFERENCES transportista (id_transportista) ON DELETE RESTRICT,
    fecha_arribo       DATE          NOT NULL,
    id_estado_actual   SMALLINT      NOT NULL REFERENCES estado_operacion (id_estado)     ON DELETE RESTRICT,
    id_coordinador     SMALLINT      NOT NULL REFERENCES coordinador (id_coordinador)     ON DELETE RESTRICT,
    id_bodega_destino  SMALLINT      NOT NULL REFERENCES bodega (id_bodega)               ON DELETE RESTRICT,
    costo_usd          NUMERIC(12,2) NOT NULL,
    CONSTRAINT ck_operacion_id               CHECK (id_operacion ~ '^OP-[0-9]{4}-[0-9]{3,}$'),
    CONSTRAINT ck_operacion_peso_positivo    CHECK (peso_kg > 0),
    CONSTRAINT ck_operacion_costo_no_negativo CHECK (costo_usd >= 0),
    CONSTRAINT ck_operacion_origen_destino   CHECK (puerto_origen <> puerto_destino)
);

-- PostgreSQL NO crea índices para las FK automáticamente (solo para PK/UNIQUE).
-- Sin ellos, los JOIN y la verificación de ON DELETE RESTRICT recorren toda la tabla.
CREATE INDEX IF NOT EXISTS ix_operacion_contenedor     ON operacion (contenedor_num);
CREATE INDEX IF NOT EXISTS ix_operacion_tipo_carga     ON operacion (id_tipo_carga);
CREATE INDEX IF NOT EXISTS ix_operacion_puerto_origen  ON operacion (puerto_origen);
CREATE INDEX IF NOT EXISTS ix_operacion_puerto_destino ON operacion (puerto_destino);
CREATE INDEX IF NOT EXISTS ix_operacion_transportista  ON operacion (id_transportista);
CREATE INDEX IF NOT EXISTS ix_operacion_estado         ON operacion (id_estado_actual);
CREATE INDEX IF NOT EXISTS ix_operacion_coordinador    ON operacion (id_coordinador);
CREATE INDEX IF NOT EXISTS ix_operacion_bodega         ON operacion (id_bodega_destino);

-- -----------------------------------------------------------------------------
-- Trazabilidad: un evento por cada cambio de estado (append-only)
-- operacion.id_estado_actual es una copia controlada del último evento (lectura rápida
-- para el reporte); se mantiene coherente porque ambos se escriben en la misma transacción.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS historial_estado (
    id_historial  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_operacion  VARCHAR(20) NOT NULL REFERENCES operacion (id_operacion)     ON DELETE RESTRICT,
    id_estado     SMALLINT    NOT NULL REFERENCES estado_operacion (id_estado) ON DELETE RESTRICT,
    fecha_evento  TIMESTAMPTZ NOT NULL DEFAULT now(),
    usuario       VARCHAR(50) NOT NULL DEFAULT current_user,
    observacion   TEXT,
    -- Evita registrar dos veces el mismo evento (hace idempotente la carga inicial).
    CONSTRAINT uq_historial_evento UNIQUE (id_operacion, fecha_evento, id_estado)
);

-- uq_historial_evento ya indexa (id_operacion, ...): sirve como índice de la FK y para
-- "historial de una operación ordenado por fecha". Falta el de la otra FK:
CREATE INDEX IF NOT EXISTS ix_historial_estado ON historial_estado (id_estado);

COMMENT ON TABLE  operacion        IS 'Operación logística (capa curada, 3NF). OP-2026-006 no entra: está en cuarentena (Fase 2).';
COMMENT ON TABLE  historial_estado IS 'Trazabilidad append-only de cambios de estado de cada operación.';
COMMENT ON COLUMN operacion.costo_usd IS 'Dinero: NUMERIC(12,2), nunca float.';
