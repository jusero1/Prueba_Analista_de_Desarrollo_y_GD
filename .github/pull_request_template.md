## Qué cambia y por qué
<!-- Enlace a la historia/incidente. Una o dos frases. -->

## Tipo
- [ ] feature  - [ ] hotfix  - [ ] docs  - [ ] refactor

## Evidencia
- [ ] Tests nuevos o actualizados (`pytest`) en verde
- [ ] `ruff` limpio
- [ ] JRXML compila (si aplica)
- [ ] Impacto en datos descrito (filas afectadas, reversión)
- [ ] Sin secretos ni datos personales (gitleaks del pre-commit y del CI en verde)

## Solo para hotfix (PR contra `main`)
- [ ] La rama sale del último tag de `main`, no de `develop`
- [ ] Aprobación del Product Owner registrada en este PR
- [ ] Tras el merge: tag PATCH (`vX.Y.Z+1`) y PR de **back-merge** `hotfix/* → develop`
- [ ] Script de reversión probado (p. ej. `sql/07_revertir_hotfix_tumaco.sql`)

## Plan de reversión
<!-- Ej.: desactivar feature flag en config/pipeline.yaml y re-ejecutar el pipeline -->
