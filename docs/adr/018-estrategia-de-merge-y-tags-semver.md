# ADR-018: Estrategia de merge (squash en features, merge commit en releases y hotfix) y tags semver

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 4

## Contexto
La historia tiene que servir para dos cosas: auditar qué llegó a producción y cuándo, y entender cada cambio. En GitHub hay tres formas de integrar un PR: squash, merge commit y rebase. En este repositorio la integración se hizo en local y sin remoto, así que no hay PR que registre el flujo.

## Opciones consideradas
1. **Squash en todo:** la historia queda lineal y limpia. Pero un release `develop → main` aplastado borra el vínculo con los commits de `develop` y provoca conflictos falsos en el siguiente release.
2. **Rebase y fast-forward:** la historia también es lineal, pero no queda rastro de qué ramas entraron juntas en un release ni de cuándo se integró un hotfix.
3. **Mixta:** squash para `feature/* → develop` (un commit por PR, con el título en formato conventional commit) y merge commit (`--no-ff`) para `develop → main`, `hotfix/* → main` y el back-merge `hotfix/* → develop`.

## Decisión
Opción 3 en GitHub. En este repositorio local se usó `--no-ff` también para las features, porque sin PR el merge commit es el único registro del flujo, y así el `git log --graph` sirve de evidencia de la estrategia. Cada merge a `main` lleva un tag anotado **semver**: MAJOR si hay cambios incompatibles en el esquema o en el contrato del Parquet o la vista, MINOR para funcionalidad nueva compatible y PATCH para correcciones como el hotfix (`v1.0.0 → v1.0.1`).

## Consecuencias
- `main` muestra una línea de releases y hotfixes etiquetados, que es fácil de auditar y de revertir (`git revert -m 1 <merge>`).
- Los mensajes de commit siguen conventional commits (`feat:`, `fix:`, `docs:`, `chore:`), lo que permite generar el changelog y proponer la versión automáticamente.
- Con squash se pierden los commits intermedios de una feature. Es aceptable, porque el detalle queda en el PR.
