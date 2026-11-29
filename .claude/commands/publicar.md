---
description: Publica el repositorio en GitHub y deja todo listo para el evaluador.
argument-hint: [public|private]
---
Visibilidad solicitada: $ARGUMENTS (si está vacío, pregunta a Sebas antes de crear el repo).

1. Chequeo de seguridad: `git grep -nE "AKIA|aws_secret_access_key|BEGIN (RSA|OPENSSH)"`, confirma que `.env` y `infra/aws/*.generada.json` NO están versionados (`git ls-files`). Si algo aparece, detente.
2. Verifica `python tareas.py test`, `python tareas.py lint` y que `entregables/Prueba_Tecnica_Sebastian_Segura.pdf` existe y está versionado.
3. Asegura que `main` contiene todo (merge de `develop` vía PR o merge local con `--no-ff`) y crea el tag `v1.0.0` con mensaje.
4. Reemplaza `TU_USUARIO_GITHUB` en `.github/CODEOWNERS` por el usuario real (pregúntalo).
5. Corre `python tareas.py seguridad` (gitleaks sobre todo el historial + pip-audit). Debe salir limpio.
6. Con `gh` (si está autenticado): `gh repo create <nombre> --$ARGUMENTS --source . --push`; sube también `develop`, las ramas de feature/hotfix que sirvan de evidencia y los tags (`git push --all && git push --tags`). Pide confirmación antes de cada push.
7. Configura la seguridad del repo según docs/seguridad.md sección 1 (secret scanning + push protection, Dependabot, private vulnerability reporting, ruleset de `main`, permisos de Actions en solo lectura) usando `gh repo edit`/`gh api` con confirmación; lo que no se pueda por CLI, dale a Sebas los clics exactos en Settings.
8. Verifica que `docs/enunciado.md` NO está publicado (es material de la empresa).
9. Muestra la URL y un texto breve (5 líneas) para el correo de entrega: enlace al repo, PDF adjunto, cómo reproducir en 10 minutos.
