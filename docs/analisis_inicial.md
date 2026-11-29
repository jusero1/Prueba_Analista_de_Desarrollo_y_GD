# Análisis inicial y decisiones de partida

> Punto de partida acordado con Sebas. Cada decisión puede revisarse; si cambia, registra un ADR.

## Lectura de los datos (6 registros)
| Observación | Implicación |
|---|---|
| `id_transportista` → `nombre_transportista`, `contacto_transportista` | Dependencia transitiva → tabla `transportista` |
| Puertos (origen/destino) repetidos como texto | Catálogo `puerto` (facilita la redirección a Tumaco) |
| `contenedor_num` es un activo físico reutilizable | Tabla `contenedor` separada de la operación |
| `estado_actual` solo guarda el último estado | Tabla `historial_estado` (trazabilidad) + estado actual en la operación, ambos en la misma transacción |
| `coordinador_asignado`, `bodega_destino`, `tipo_carga` | Catálogos propios (`coordinador`, `bodega`, `tipo_carga`) |
| OP-2026-006: peso -500, TR-99, contacto `"NULL"`, estado "Desconocido", costo 0 | Cuarentena con motivo; no se carga en la capa curada |
| No hay columna de "calificaciones" | El enunciado reutiliza texto de otra prueba → validación de rangos configurable sobre `peso_kg`/`costo_usd`, documentando el supuesto |

## Fase 1 — Modelado, ACID, Talend
**3NF propuesta** (PK subrayada mentalmente = primera columna):
- `transportista(id_transportista, nombre, contacto_email)`
- `puerto(id_puerto, nombre, pais, codigo_unlocode)`
- `tipo_carga(id_tipo_carga, nombre, es_peligrosa, requiere_frio)`
- `estado_operacion(id_estado, nombre, es_final)`
- `coordinador(id_coordinador, nombre)`
- `bodega(id_bodega, nombre, ciudad)`
- `contenedor(contenedor_num, prefijo_naviera)` — `contenedor_num` con CHECK ISO 6346 `^[A-Z]{4}[0-9]{7}$`
- `operacion(id_operacion, contenedor_num FK, id_tipo_carga FK, peso_kg CHECK>0, id_puerto_origen FK, id_puerto_destino FK, id_transportista FK, fecha_arribo, id_estado_actual FK, id_coordinador FK, id_bodega_destino FK, costo_usd NUMERIC(12,2) CHECK>=0)` con CHECK origen ≠ destino
- `historial_estado(id_historial, id_operacion FK, id_estado FK, fecha_evento, usuario, observacion)`

Justificación: 1NF (valores atómicos), 2NF (PK simple → no hay dependencias parciales; en `historial_estado` todo depende de la PK completa), 3NF (nombre/contacto del transportista ya no dependen de la operación sino de su propia PK; ídem puerto, bodega, coordinador).
Supuesto a declarar: con 6 filas no se puede afirmar que `coordinador` dependa del transportista (Carlos Mendoza aparece con TR-09 y TR-99), así que se modela como atributo de la operación.

**ACID — escenario "actualizar estado + registrar trazabilidad":**
```sql
BEGIN;
  SELECT 1 FROM operacion WHERE id_operacion = 'OP-2026-002' FOR UPDATE;   -- bloqueo de fila
  UPDATE operacion SET id_estado_actual = :aduana WHERE id_operacion = 'OP-2026-002';
  INSERT INTO historial_estado (...) VALUES (...);  -- si falla → ROLLBACK total
COMMIT;
```
- Atomicidad: si falla el INSERT, el UPDATE se revierte (nunca queda un estado sin traza).
- Consistencia: FK, CHECK y NOT NULL rechazan estados inválidos.
- Aislamiento: MVCC + bloqueo de fila; `READ COMMITTED` basta; `SERIALIZABLE` si hay reglas entre filas.
- Durabilidad: WAL (write-ahead log) con fsync al COMMIT.
- "En paralelo": dentro de una transacción los pasos son secuenciales; el paralelismo real es entre transacciones concurrentes y lo resuelven los bloqueos. Si el segundo paso es un sistema externo (S3, API, cola) no hay ACID distribuido → patrón *Transactional Outbox* o *Saga* con compensación.
- Alternativa: trigger `AFTER UPDATE` que inserte en `historial_estado` (garantiza traza aunque alguien olvide el INSERT).

**Talend Open Studio:** retirado por Qlik el 31-ene-2024 (sin actualizaciones ni parches de seguridad).
Recomendaciones si las tablas viven en un entorno Talend: inventariar jobs y dependencias, versionar exports en Git, añadir restricciones (PK/FK/CHECK) en la BD en lugar de confiar en la lógica del job, documentar linaje, y planear migración.
Alternativas evaluadas:
| Opción | Pros | Contras | Uso recomendado |
|---|---|---|---|
| **Python (pandas/polars) + orquestador (Airflow/Prefect/Dagster)** | Versionable, testeable, sin licencia | Requiere disciplina de ingeniería | **Recomendada** para este volumen |
| AWS Glue (PySpark) + Step Functions | Serverless, catálogo integrado, escala | Costo por DPU, arranque lento | Volúmenes grandes en AWS |
| Lambda + EventBridge/S3 triggers | Barato, por eventos | Límite 15 min / memoria | Archivos pequeños y frecuentes |
| dbt (sobre Postgres/Redshift/Athena) | SQL versionado, tests, linaje | Solo la "T" | Capa de transformación |
| Apache Hop / Talaxie (fork comunitario de TOS) | Visual, migración más suave | Comunidad pequeña | Equipos que necesitan low-code |

## Fase 2 — ETL y optimización
- Parquet + Snappy, particionado Hive (`anio_arribo=/mes_arribo=`), capas `raw/` → `curated/` + `quarantine/`.
- `boto3` directo (más control y fácil de probar con `moto`); alternativa: `awswrangler` (registra en Glue Catalog para Athena).
- Credenciales: IAM role / perfil; bucket con cifrado SSE-S3/KMS y bloqueo de acceso público.
- Optimización SQL (historial creciente): `EXPLAIN (ANALYZE, BUFFERS)` primero; índice compuesto `(id_operacion, fecha_evento DESC)`; BRIN en `fecha_evento` (datos append-only); particionado por rango mensual; consultas *sargables* (sin funciones sobre columnas indexadas); paginación keyset en vez de OFFSET; vistas materializadas para agregados del reporte; `VACUUM/ANALYZE`; archivado de histórico frío a S3/Parquet consultable con Athena.

## Fase 3 — Jaspersoft
- Fuente: vista `vw_reporte_costos_maritimos` en PostgreSQL (alternativa: Athena JDBC sobre el Parquet).
- Grupos anidados `grp_puerto_origen` → `grp_estado`; `ORDER BY puerto_origen, estado_actual` obligatorio.
- `$V{TOTAL_COSTO}` = Sum `costo_usd`, `resetType="Group" resetGroup="grp_puerto_origen"`; `$V{PROMEDIO_PESO}` = Average `peso_kg` mismo reset.
- `$P{EstadoFiltro}`: `java.util.Collection` con `$X{IN, estado_actual, EstadoFiltro}` + input control multiselección restringido a `EN TRANSITO`/`ADUANA` (por defecto ambos). Alternativa: `String` de selección única.
- REST API: aplicación web → backend propio (nunca el navegador directo) → `GET /jasperserver/rest_v2/reports/reports/logistica/costos_maritimos.pdf?EstadoFiltro=ADUANA` con usuario de servicio de mínimo privilegio, HTTPS, o SSO por token; ejecución asíncrona `rest_v2/reportExecutions` para reportes pesados; alternativa embebida: Visualize.js.
- Formato JRXML: 6.x por defecto (JasperReports 7 rompió compatibilidad).

## Fase 4 — Git y Scrum
- Ramas: `main` (producción, protegida, tags semver) · `develop` (integración) · `feature/*` · `hotfix/*` (desde `main`, merge a `main` y back-merge a `develop`).
- Calidad en PR: CI (ruff + pytest + compilación JRXML), 1–2 aprobaciones, CODEOWNERS, ramas actualizadas antes de merge, squash merge, plantilla de PR.
- Hotfix Buenaventura→Tumaco: regla **configurable** (feature flag en `config/pipeline.yaml`), no hardcodeada; conserva `puerto_destino_original` y `costo_usd_original` (auditoría y reversión); excluye `ENTREGADO`; idempotente.
- Scrum: es un *expedite*/incidente de negocio. En la Daily se comunica el impacto; la negociación con PO se hace justo después (la Daily es de los developers). Opciones: (a) entra como hotfix fuera del flujo de sprint con DoD completo, (b) entra al sprint sacando trabajo de esfuerzo equivalente sin romper el Sprint Goal, (c) solo el PO puede cancelar el sprint si el objetivo pierde sentido. Preguntas al negocio: ¿Tumaco recibe refrigerados/peligrosos? ¿El 12 % aplica sobre el costo total? ¿Desde qué fecha y hasta cuándo?
