# ADR-016: GitFlow ligero (main/develop/feature/hotfix) en lugar de trunk-based

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 4

## Contexto
Dos frentes trabajan en paralelo sobre el mismo repositorio: el pipeline de datos (Python, SQL) y los analistas del reporte Jaspersoft. Los despliegues a producción son **controlados**, porque un cambio de datos afecta costos facturables y el PO quiere aprobar cada salida. Además llegan urgencias de negocio, como el bloqueo de Buenaventura, que tienen que salir sin arrastrar el trabajo a medio hacer del sprint. El equipo es pequeño y no hay todavía un despliegue continuo ni feature flags en todo el código.

## Opciones consideradas
1. **Trunk-based** (todo a `main` con ramas de horas y feature flags): integra antes y casi no deja conflictos. A cambio, exige CI/CD maduro, flags en todo el trabajo incompleto (el JRXML a medias no se puede "apagar" con un flag) y desplegar cada commit a `main`, que es justo lo que el negocio no quiere.
2. **GitFlow completo** (con `release/*` obligatorio y ramas de soporte): da mucho control, pero tiene demasiada ceremonia para 4 personas y sprints de 2 semanas.
3. **GitFlow ligero:** `main` (producción, protegida, solo merges con tag semver), `develop` (integración del sprint), `feature/*` desde `develop`, `hotfix/*` desde `main` con back-merge a `develop`, y `release/*` solo cuando haga falta estabilizar.

## Decisión
Opción 3. Separa lo que está en producción (`main`) de lo que se está construyendo (`develop`), así que un hotfix sale desde `main` sin llevarse el trabajo sin terminar del reporte. Las features siguen siendo cortas (de 1 a 3 días) para no perder la integración frecuente que da trunk-based.

## Consecuencias
- Hay que hacer el back-merge de cada hotfix a `develop`. Si se olvida, el siguiente release reintroduce el bug. Se mitiga con un paso en la plantilla de PR y con el CI sobre `develop`.
- Existen dos ramas largas. Para que no diverjan, `develop` se libera a `main` al final de cada sprint.
- Si el equipo madura hacia CD con flags, se puede migrar a trunk-based: basta con eliminar `develop` y desplegar desde `main`.
