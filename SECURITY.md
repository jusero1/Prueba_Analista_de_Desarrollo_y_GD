# Política de seguridad

Este repositorio es una prueba técnica. No contiene credenciales, datos personales reales ni infraestructura productiva.

## Reportar una vulnerabilidad
No abras un issue público. Usa **Security → Report a vulnerability** (reporte privado de GitHub).

## Controles aplicados
- Sin secretos en el código: `.env` ignorado; credenciales AWS por perfil/SSO de corta duración.
- Escaneo de secretos en cada commit (pre-commit + gitleaks) y en CI; *push protection* de GitHub activado.
- Dependencias auditadas (`pip-audit`) y actualizadas con Dependabot.
- Lint de seguridad (reglas bandit vía ruff).
- Bucket S3 privado, cifrado, versionado y solo accesible por TLS; usuario del ETL con mínimo privilegio.
- Rama `main` protegida: cambios solo por Pull Request con CI en verde.

Detalle completo en [`docs/seguridad.md`](docs/seguridad.md).
