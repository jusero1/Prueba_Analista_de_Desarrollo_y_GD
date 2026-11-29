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

## Trabajo con Claude Code
```powershell
claude
/arranque 2026-11-30 08:00
```
Orden: `/fase2` → `/fase1` → `/fase3` → `/fase4` → `/evaluar` → `/entregable` → `/publicar` → `/simulacro`. Usa `/estado` al cerrar cada bloque. Antes de empezar, crea la cuenta AWS ([docs/guia_aws.md](docs/guia_aws.md)), porque la activación puede tardar.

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
