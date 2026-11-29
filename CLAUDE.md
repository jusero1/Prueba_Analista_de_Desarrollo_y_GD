# Prueba Técnica Avanzada — Analista de Desarrollo y Gobierno de Datos (Roldán Logistics)

## Contexto
- Candidato y autor de la solución: **Sebas** (Juan Sebastián Segura). Claude es asistente, no autor.
- Plazo: la prueba está diseñada para 36 h, pero **Sebas dispone de menos de 24 h**. Seguir `docs/plan_24h.md` (timeboxes y recortes). Prioriza completo-y-simple sobre parcial-y-sofisticado. Enunciado completo en `docs/enunciado.md`. Datos en `data/raw/operaciones_logisticas.csv` (6 filas, 14 columnas).
- Ponderación: Fase 1 (20%) modelado/ACID/Talend · Fase 2 (30%) ETL Python+S3 y optimización SQL · Fase 3 (25%) JRXML + REST API · Fase 4 (25%) Git + Scrum.
- Análisis inicial y decisiones ya tomadas: `docs/analisis_inicial.md`. Rúbrica de autoevaluación: `docs/rubrica.md`. Léelos antes de trabajar en cualquier fase.

## Decisiones confirmadas con Sebas (29-nov-2026)
- **Todo se hace hoy domingo**; entrega límite lunes 30-nov 8:00 a. m. Ver horario en `docs/plan_24h.md`.
- **Entrega = repositorio GitHub + PDF** con las respuestas (`python tareas.py entregable-pdf`, vía Docker).
- **Carga real a S3** con cuenta AWS Free plan (créditos, sin licencias). Guía: `docs/guia_aws.md`. Los tests siguen con `moto`.
- **Docker disponible**: PostgreSQL local para DDL, demo ACID, EXPLAIN y para llenar el reporte.
- **Fase 3 en Jaspersoft (JRXML)** como respuesta principal, con PDF real generado (`python tareas.py reporte-pdf`). Power BI solo como tabla de equivalencias o anexo opcional si sobra tiempo (`/fase3-powerbi`).

## Entorno
- **Sebas trabaja en Windows.** Todas las tareas van por `python tareas.py <tarea>` (multiplataforma; no hay Makefile ni scripts bash). El venv usa `.venv\Scripts\python.exe`. Rutas con `pathlib`, archivos con `encoding="utf-8"`.
- Si Java/Maven no están instalados, `tareas.py` ejecuta Maven dentro de Docker automáticamente.
- El repo será **público**: sigue `docs/seguridad.md`. Nunca escribas secretos, ni siquiera de ejemplo con formato real.

## Reglas de trabajo (obligatorias)
1. **Sebas debe poder defender todo en entrevista.** Al terminar cada tarea, explica en 3–6 viñetas *por qué* se decidió así y qué alternativa se descartó. Nada de "magia" sin explicar.
2. **Decisiones = ADR.** Toda decisión no trivial se registra en `docs/adr/NNN-titulo.md` usando `docs/adr/000-plantilla.md`.
3. **Tests primero.** Los tests de `tests/` son la especificación ("golden tests"). No los modifiques para que pasen; si un test parece incorrecto, detente y explícaselo a Sebas.
4. **Nada de credenciales en el código.** AWS vía perfil/variables de entorno (`.env`, nunca versionado). Los tests usan `moto` (sin cuenta AWS).
5. **Dinero con `Decimal` y redondeo `ROUND_HALF_UP` a 2 decimales.** Nunca `float` para `costo_usd` en lógica de negocio.
6. **Idempotencia.** Ejecutar el pipeline dos veces produce el mismo resultado (sin recargos dobles, sin duplicados en S3).
7. **Español** en documentación, mensajes de log y nombres de dominio; inglés técnico aceptable en nombres de librerías.
8. Pregunta antes de: borrar archivos, hacer `git push`, crear recursos reales en AWS.

## Jueces independientes (no editar)
`tests/`, `scripts/validar_jrxml/` y `scripts/verificar_reporte.py` verifican tu trabajo; están protegidos contra edición. Si uno parece incorrecto, explícaselo a Sebas en vez de rodearlo.

## Hallazgos del enunciado (no olvidarlos en la entrega)
- **Inconsistencia:** Fase 2 pide "validar calificaciones entre 0 y 100", pero el CSV no tiene calificaciones. Decisión: validación de rangos **configurable** (`config/pipeline.yaml`) aplicada a `peso_kg` y `costo_usd`, y se documenta explícitamente el supuesto.
- **OP-2026-006 es un registro trampa:** peso negativo, transportista TR-99 "Desconocidos", contacto `NULL` (string), estado "Desconocido", costo 0 → va a **cuarentena** con motivos, no se borra en silencio.
- `"NULL"` es texto, no nulo real → normalizar a nulo al leer.
- `estado_actual` "En Transito" vs parámetro del reporte `'EN TRANSITO'` → la estandarización a mayúsculas en la ETL es lo que hace funcionar el filtro.
- Redirección Buenaventura→Tumaco (Fase 4): **no** aplica a operaciones `ENTREGADO` (OP-001) ni a cuarentena (OP-006). Solo OP-002 (2100→2352.00) y OP-004 (1650→1848.00).
- Talend Open Studio fue retirado por Qlik el 31-ene-2024 (sin parches) → argumento de riesgo para migrar.
- JRXML: JasperReports 7 cambió el formato (incompatible con 6.x). Por defecto generamos formato **6.x**; confirmar versión del evaluador.

## Stack y comandos
- Python ≥ 3.11, pandas, pyarrow, boto3, PyYAML; pruebas con pytest + moto; lint con ruff.
- PostgreSQL 16 (docker compose) para DDL, demo ACID y `EXPLAIN ANALYZE`.
- JRXML validado con `scripts/validar_jrxml` (Maven + JasperReports 6.21): compila y verifica requisitos del enunciado. Guía: `docs/guia_validacion_jasper.md`.

```bash
python tareas.py setup        # venv + dependencias
python tareas.py test         # pytest (golden tests)
python tareas.py lint         # ruff
python tareas.py etl-local    # pipeline completo contra S3 simulado (moto) → reporte en consola
python tareas.py etl-aws      # pipeline contra AWS real (requiere .env)
python tareas.py db-up        # PostgreSQL en docker; luego db-ddl / db-acid / db-sql --archivo X.sql
python tareas.py jrxml        # compila reports/*.jrxml para validar
python tareas.py reporte-pdf  # llena el JRXML con PostgreSQL (docker) y exporta PDF real
python tareas.py aws-preparar --bucket ...   # crea bucket endurecido (perfil admin)
python tareas.py aws-verificar             # relee desde S3 lo cargado (evidencia)
python tareas.py verificar-reporte         # compara el texto del PDF con valores esperados del CSV
python tareas.py seguridad                 # gitleaks (historial) + pip-audit
python tareas.py entregable-pdf            # Markdown + Mermaid -> PDF (docker)
```

## Contrato de código (lo que los tests esperan)
- `etl.config.cargar_config(ruta) -> dict`
- `etl.extract.leer_csv(ruta) -> pd.DataFrame` (trata `"NULL"`, `""` como nulos)
- `etl.transform.transformar(df, config) -> ResultadoTransformacion` con `.validos` y `.rechazados` (este último con columna `motivo_rechazo`)
- `etl.reglas.aplicar_redireccion(df, regla: dict) -> pd.DataFrame` (agrega `puerto_destino_original`, `costo_usd_original`, `regla_aplicada`; idempotente)
- `etl.load.cargar_parquet_s3(df, bucket, prefijo, s3_client=None, particiones=None) -> list[str]`
- `etl.pipeline.ejecutar(ruta_csv, config, s3_client=None) -> dict` (resumen con conteos y llaves S3)

## Estructura
```
config/        reglas de calidad, rangos, redirecciones (feature flag), destino S3
data/raw/      CSV original (no se modifica)
docs/          enunciado, análisis, rúbrica, ADRs, entrega/ (respuestas escritas por fase)
src/etl/       pipeline (extract → transform → reglas → load)
sql/           DDL 3NF, demo ACID, índices/particiones, vista para el reporte
reports/       JRXML "Indicadores de Costos de Operación Marítima"
entregables/   documento final y diagramas exportados
```

## Definición de Hecho (por fase)
- Código con tests en verde y `ruff` limpio.
- Respuesta escrita en `docs/entrega/faseN.md` (clara, breve, con justificación).
- ADRs de las decisiones relevantes.
- Sección "Preguntas probables del evaluador" con respuesta corta al final de cada `faseN.md`.
