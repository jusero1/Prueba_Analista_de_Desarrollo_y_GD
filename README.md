# Prueba técnica: pipeline logístico, modelo 3NF y reporte de costos marítimos

Pipeline ETL en Python que limpia y valida operaciones logísticas y las carga en Amazon S3 (Parquet). Incluye un modelo relacional 3NF en PostgreSQL, un reporte JasperReports con validación automática y la gestión del cambio con Git y Scrum.

> Repositorio público: no contiene credenciales ni datos reales. Ver [SECURITY.md](SECURITY.md) y [docs/seguridad.md](docs/seguridad.md).

## Requisitos (Windows)
| Herramienta | Para qué | Obligatorio |
|---|---|---|
| Python 3.11+ (marcar "Add to PATH") | ETL, tests, tareas | Sí |
| Git for Windows | Control de versiones (incluye Git Bash) | Sí |
| Docker Desktop (backend WSL2) | PostgreSQL, Maven/Java, PDF del entregable | Sí |
| AWS CLI v2 | Carga real a S3 | Para la carga real |
| GitHub CLI (`gh`) | Publicar el repo | Opcional |

Java y Maven **no** hacen falta: si no están instalados, `tareas.py` los ejecuta dentro de Docker.

## Puesta en marcha (PowerShell)
```powershell
python tareas.py setup      # venv, dependencias, hooks de seguridad y .env
python tareas.py --lista    # todas las tareas
python tareas.py test lint
```

## Respuestas por fase
| Fase (peso) | Documento | Resultado clave |
|---|---|---|
| 1. Modelado, ACID, Talend (20 %) | [docs/entrega/fase1.md](docs/entrega/fase1.md) | Modelo 3NF con historial; DDL re-ejecutable; demo ACID con COMMIT, ROLLBACK y segunda sesión concurrente |
| 2. ETL y optimización SQL (30 %) | [docs/entrega/fase2.md](docs/entrega/fase2.md) | 6 leídos / 5 válidos / 1 en cuarentena; Parquet idempotente en S3 **real**; benchmark con 1 M de filas |
| 3. Jaspersoft y REST (25 %) | [docs/entrega/fase3.md](docs/entrega/fase3.md) | JRXML 6.x con 0 fallas; PDF real verificado contra el CSV ([entregables/reporte_costos_maritimos.pdf](entregables/reporte_costos_maritimos.pdf)) |
| 4. Git y Scrum (25 %) | [docs/entrega/fase4.md](docs/entrega/fase4.md) | Hotfix Buenaventura→Tumaco ejecutado en git (`v1.0.0` → `v1.0.1`), SQL auditado y reversible |

Documento consolidado (PDF, 47 páginas): [entregables/Prueba_Tecnica_Sebastian_Segura.pdf](entregables/Prueba_Tecnica_Sebastian_Segura.pdf). Decisiones: [docs/adr/](docs/adr/) (ADR 001–018). Evidencias literales: [docs/entrega/evidencias/](docs/entrega/evidencias/).

## Reproducir (≈10 min, PowerShell, Docker encendido)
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
| Documento final | `python tareas.py entregable-pdf` | Consolida `docs/entrega/fase1..4.md` y genera [entregables/Prueba_Tecnica_Sebastian_Segura.pdf](entregables/Prueba_Tecnica_Sebastian_Segura.pdf) (Mermaid + pandoc/Eisvogel en Docker) |

## Repositorio en GitHub: controles aplicados
| Control | Estado | Por qué |
|---|---|---|
| Ramas publicadas | `main` (producción, por defecto), `develop` y las ramas `feature/*`, `fix/*`, `hotfix/*` y `docs/*` | Son la evidencia del flujo de la Fase 4 |
| Tags | `v1.0.0` (producción) · `v1.0.1` (hotfix Tumaco) · `v1.0.2` (documentación y entregable) | Semver: el hotfix es PATCH |
| Ruleset `proteccion-main` | PR obligatorio; checks `calidad-python`, `secretos` y `reporte-jrxml` obligatorios y con rama actualizada; sin force-push ni borrado | Nada llega a producción sin CI en verde |
| Aprobaciones requeridas | 0 | Repositorio de un solo autor: GitHub no permite aprobar el PR propio. En un equipo serían 1 en `develop` y 2 en `main` (Fase 4) |
| Historial lineal | **No** se exige | Bloquearía los *merge commits* de release y hotfix, que permiten `git revert -m 1` de una versión completa (ADR-018) |
| Secret scanning + push protection | Activos | GitHub rechaza un push que contenga una llave |
| Dependabot (alertas y actualizaciones de seguridad), CodeQL (Python), reporte privado de vulnerabilidades | Activos | Ver [SECURITY.md](SECURITY.md) y [docs/seguridad.md](docs/seguridad.md) |
| Permisos del `GITHUB_TOKEN` en Actions | Solo lectura | Mínimo privilegio en el CI |

`docs/enunciado.md` (material de la empresa) no se publica: está en `.gitignore` y ningún commit lo contiene.

## Cómo se trabajó (transparencia)
La solución se construyó con asistencia de IA (Claude Code), con el autor tomando y verificando las decisiones. Por eso el repositorio versiona `CLAUDE.md` y `.claude/` (reglas, agentes por fase y un evaluador independiente que solo lee) y los commits llevan `Co-Authored-By: Claude`. Las salvaguardas: golden tests y validadores que la IA no puede editar, sin acceso a `.env` ni a credenciales, confirmación humana para push y recursos en AWS, y un ADR por cada decisión no trivial.

```powershell
claude
/arranque 2026-11-30 08:00
```
Orden usado: `/fase2` → `/fase1` → `/fase3` → `/fase4` → `/evaluar` → `/entregable` → `/publicar` → `/simulacro`.

## Qué contiene
| Pieza | Para qué sirve |
|---|---|
| `tareas.py` | Ejecutor de tareas multiplataforma: tests, lint, seguridad, ETL, AWS, base de datos, JRXML, PDF |
| `CLAUDE.md` | Contexto permanente para Claude Code: reglas, hallazgos del enunciado, contrato de código |
| `.claude/agents/` | 4 especialistas (uno por fase) + `evaluador-tecnico` independiente que solo lee |
| `.claude/commands/` | `/arranque`, `/fase1-4`, `/fase3-powerbi` (opcional), `/evaluar`, `/estado`, `/entregable`, `/publicar`, `/simulacro` |
| `.claude/settings.json` | Claude no puede leer `.env` ni `~/.aws`, ni editar tests o datos crudos; pide confirmación para push y AWS |
| `tests/` | 20 golden tests (transformación, cuarentena, redirección a Tumaco, S3 con moto, pipeline) |
| `src/etl/` | Pipeline extract → transform → reglas → load |
| `config/pipeline.yaml` | Reglas de calidad, rangos y la redirección como feature flag |
| `scripts/validar_jrxml/` | Compila el JRXML con JasperReports 6.21, verifica los requisitos y genera el PDF real |
| `scripts/verificar_reporte.py` | Compara lo impreso en el reporte con valores calculados desde el CSV |
| `scripts/aws_preparar.py`, `scripts/aws_verificar.py`, `infra/aws/` | Bucket S3 endurecido, IAM de mínimo privilegio, OIDC y verificación de la carga |
| `.pre-commit-config.yaml`, `.github/` | gitleaks, CI con permisos mínimos, pip-audit, Dependabot, plantilla de PR |
| `docs/` | Análisis, rúbrica, plan, guías (AWS, seguridad, validación Jasper), ADRs, `entrega/` |
