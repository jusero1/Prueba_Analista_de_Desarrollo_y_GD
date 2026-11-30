# Prueba técnica: pipeline logístico, modelo 3NF y reporte de costos marítimos

**Cargo:** Analista de Desarrollo y Gobierno de Datos · **Autor:** Juan Sebastián Segura

Pipeline ETL en Python que limpia, valida y carga operaciones logísticas en Amazon S3 (Parquet); modelo relacional 3NF con demostración ACID en PostgreSQL; reporte JasperReports verificado contra los datos de origen; y gestión del cambio con Git y Scrum, incluido un hotfix ejecutado de punta a punta.

**Documento de respuestas (PDF):** [entregables/Prueba_Tecnica_Sebastian_Segura.pdf](entregables/Prueba_Tecnica_Sebastian_Segura.pdf)

## Resultados por fase
| Fase (peso) | Respuesta | Resultado clave |
|---|---|---|
| 1. Modelado, ACID, Talend (20 %) | [docs/entrega/fase1.md](docs/entrega/fase1.md) | Modelo 3NF con historial; DDL re-ejecutable; demo ACID con COMMIT, ROLLBACK y una segunda sesión concurrente |
| 2. ETL y optimización SQL (30 %) | [docs/entrega/fase2.md](docs/entrega/fase2.md) | 6 leídos / 5 válidos / 1 en cuarentena; Parquet idempotente en S3 **real**; benchmark con 1 M de filas |
| 3. Jaspersoft y REST (25 %) | [docs/entrega/fase3.md](docs/entrega/fase3.md) | JRXML 6.x con 0 fallas; PDF real verificado contra el CSV ([reporte](entregables/reporte_costos_maritimos.pdf)) |
| 4. Git y Scrum (25 %) | [docs/entrega/fase4.md](docs/entrega/fase4.md) | Hotfix Buenaventura→Tumaco ejecutado en Git (`v1.0.0` → `v1.0.1`), con SQL auditado y reversible |

Decisiones de diseño: [docs/adr/](docs/adr/) (18 ADR). Salidas reales de cada ejecución: [docs/entrega/evidencias/](docs/entrega/evidencias/).

## Requisitos (Windows, macOS o Linux)
| Herramienta | Para qué |
|---|---|
| Python 3.11+ | ETL, tests y tareas |
| Docker Desktop | PostgreSQL, compilación del JRXML (Java y Maven corren en un contenedor) y PDF del documento |
| AWS CLI v2 (opcional) | Solo para la carga real a S3 ([docs/guia_aws.md](docs/guia_aws.md)) |

## Reproducir (≈10 min, Docker encendido)
| Paso | Comando | Resultado esperado |
|---|---|---|
| Entorno | `python tareas.py setup` | `.venv` creado; completar `POSTGRES_PASSWORD` en `.env` |
| Calidad | `python tareas.py test lint` | `20 passed` · `All checks passed!` |
| Fase 2: ETL (S3 simulado) | `python tareas.py etl-local` | `6 leídos, 5 válidos, 1 en cuarentena, 0 redirigidos`; idempotencia con `ETags iguales=True` |
| Fase 2: con hotfix | `python tareas.py etl-local --hotfix` | `2 redirigidos` (OP-002 → 2352.00, OP-004 → 1848.00) |
| Fase 1: BD | `python tareas.py db-up db-ddl db-acid` | `INSERT 0 0` al re-ejecutar; OP-006 rechazada por FK y CHECK; caso con fallo termina en `ROLLBACK` |
| Fase 2: optimización | `python tareas.py db-sql --archivo 04_optimizacion.sql` | Antes/después con `EXPLAIN (ANALYZE, BUFFERS)` (≈25 s) |
| Fase 3: reporte (v1.0.0) | `python tareas.py db-sql --archivo 05_vista_reporte.sql` y `python tareas.py jrxml reporte-pdf` | `0 falla(s)`; `Resultado: CORRECTO` (SHANGHAI 2,100.00) |
| Fase 4: hotfix en BD (v1.0.1) | `python tareas.py db-sql --archivo 06_hotfix_tumaco.sql` y `python tareas.py reporte-pdf --hotfix` | `UPDATE 2` (re-ejecución `UPDATE 0`); SHANGHAI 2,352.00, `Resultado: CORRECTO` |
| Reversión | `python tareas.py db-sql --archivo 07_revertir_hotfix_tumaco.sql` | Vuelven 2100.00 y 1650.00 exactos |
| AWS real (opcional) | ver [docs/guia_aws.md](docs/guia_aws.md) | Requiere cuenta propia y `.env` con perfil y bucket |
| Documento final | `python tareas.py entregable-pdf` | Regenera el PDF de respuestas desde `docs/entrega/` |

`python tareas.py --lista` muestra todas las tareas.

## Estructura
| Ruta | Contenido |
|---|---|
| `src/etl/` | Pipeline extract → transform → reglas → load |
| `config/pipeline.yaml` | Reglas de calidad, rangos y la redirección Buenaventura→Tumaco como *feature flag* |
| `tests/` | 20 pruebas automatizadas (limpieza, cuarentena, redirección, carga a S3 con `moto`, pipeline) |
| `sql/` | DDL 3NF, carga, demo ACID, optimización, vista del reporte, hotfix y su reversión |
| `reports/` | Plantilla JRXML "Indicadores de Costos de Operación Marítima" |
| `scripts/` | Validador del JRXML (JasperReports 6.21), verificador del reporte, preparación y verificación de AWS |
| `infra/aws/` | Políticas IAM de mínimo privilegio y confianza OIDC para CI |
| `docs/` | Respuestas por fase, evidencias, ADR y guías (AWS, seguridad, validación del reporte) |
| `entregables/` | PDF de respuestas y PDF del reporte |
| `tareas.py` | Ejecutor de tareas multiplataforma |

## Seguridad
- Sin credenciales en el código: AWS por perfil local y `.env` (no versionado); las pruebas usan S3 simulado.
- `pre-commit` y CI con gitleaks, pip-audit y reglas de seguridad de ruff; secret scanning con push protection, Dependabot y CodeQL en GitHub.
- `main` protegida por ruleset: solo por Pull Request y con los checks `calidad-python`, `secretos` y `reporte-jrxml` en verde.
- Detalle en [SECURITY.md](SECURITY.md) y [docs/seguridad.md](docs/seguridad.md).

---
Desarrollado con asistencia de IA (Claude Code); el diseño, las decisiones y la verificación son del autor.
