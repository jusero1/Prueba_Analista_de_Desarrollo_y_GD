# Fase 4: Gobierno de proyectos, Git y Scrum (25 %)

**Autor:** Juan Sebastián Segura · **Fecha:** 29-nov-2026

## Resumen

| Requisito | Respuesta | Evidencia |
|---|---|---|
| Estrategia de ramas en GitHub | GitFlow ligero: `main` (producción, tags semver), `develop` (integración), `feature/*`, `hotfix/*` y `release/*` opcional | Sección 1, ADR-016 |
| Calidad en producción vía Pull Requests | Ruleset en `main`/`develop`, CI obligatorio (ruff, pytest, gitleaks, pip-audit, compilación JRXML), aprobaciones con CODEOWNERS, conventional commits, plantilla de PR | Sección 2, `.github/`, ADR-018 |
| Hotfix Buenaventura→Tumaco sin afectar al equipo Jaspersoft | Rama `hotfix/redireccion-tumaco` desde `main` (v1.0.0) → `main` con tag `v1.0.1` → back-merge a `develop`. **Ejecutado de verdad en este repositorio** | Sección 3, `evidencias/fase4_git_log.txt` |
| Regla configurable, auditada, idempotente, que excluye ENTREGADO | Feature flag en `config/pipeline.yaml` (ETL) + `sql/06_hotfix_tumaco.sql` (BD del reporte) con auditoría y reversión `sql/07` | `evidencias/fase4_*.txt`, ADR-017 |
| Gestión Scrum (Daily, PO, 24 h frente a 4 días) | Expedite fuera del sprint con DoD completa; el Sprint Goal se mantiene; negociación con PO y SM justo después de la Daily | Sección 4 |

Resultado verificado con el flag activo: solo **OP-2026-002 (2100.00 → 2352.00)** y **OP-2026-004 (1650.00 → 1848.00)**. OP-2026-001 (ENTREGADO) se queda en Buenaventura con 1500.00, y OP-2026-006 sigue en cuarentena, sin recalcularse.

---

## 1. Estrategia de ramas (GitFlow ligero)

| Rama | Nace de | Se integra en | Vida | Protección |
|---|---|---|---|---|
| `main` | — | — | Permanente. Es **producción**: cada merge lleva un tag semver | Solo vía PR, 2 aprobaciones (una de CODEOWNERS), CI en verde, sin force-push ni borrado |
| `develop` | `main` | `main` (release) | Permanente. Integración del sprint | Solo vía PR, 1 aprobación, CI en verde |
| `feature/<historia>` | `develop` | `develop` (squash) | 1 a 3 días | Ninguna. Se borra al integrarse |
| `hotfix/<incidente>` | `main` (último tag) | `main` (merge commit + tag PATCH) **y** `develop` (back-merge) | Horas | Igual que `main` |
| `release/x.y` (opcional) | `develop` | `main` + `develop` | Solo si hay que estabilizar mientras `develop` sigue avanzando | Igual que `main` |

Estrategia general con el caso del enunciado: los analistas trabajan en `feature/reporte-costos` mientras llega el hotfix.

```mermaid
gitGraph
  commit id: "inicial"
  branch develop
  checkout develop
  commit id: "sprint 3: ETL"
  branch feature/reporte-costos
  checkout feature/reporte-costos
  commit id: "JRXML grupos"
  checkout main
  merge develop id: "release" tag: "v1.0.0"
  branch hotfix/redireccion-tumaco
  checkout hotfix/redireccion-tumaco
  commit id: "fix: regla Tumaco"
  checkout main
  merge hotfix/redireccion-tumaco id: "hotfix" tag: "v1.0.1"
  checkout develop
  merge hotfix/redireccion-tumaco id: "back-merge"
  checkout feature/reporte-costos
  merge develop id: "actualiza con develop"
  commit id: "JRXML totales"
  checkout develop
  merge feature/reporte-costos id: "PR squash"
```

### Por qué GitFlow ligero y no trunk-based (ADR-016)

| Criterio | Trunk-based | GitFlow ligero (elegido) |
|---|---|---|
| Trabajo en paralelo (pipeline y reporte Jaspersoft) | Todo convive en `main`. Un JRXML a medias no se puede "apagar" con un flag | Cada frente en su `feature/*`, sin tocar producción |
| Despliegues | Continuos: cada commit a `main` es desplegable | **Controlados**: el PO aprueba cada release, y un cambio de costos tiene impacto financiero |
| Urgencias | Se corrige en `main` y se despliega, pero `main` también lleva lo que entró ayer | `hotfix/*` sale del último tag y lleva **solo** el arreglo |
| Requisitos de madurez | CI/CD y feature flags en todo el código | CI en PR. Basta con los flags de las reglas de negocio |
| Riesgo principal | Romper producción con trabajo incompleto | Olvidar el back-merge y divergencia de ramas. Se mitiga con la plantilla de PR y con releases cada sprint |

Trunk-based es el destino natural cuando el equipo tenga CD. Hoy el negocio exige aprobar cada salida y hay dos frentes en paralelo, así que separar `main` de `develop` cuesta poco y da mucho control.

### Convenciones

- **Nombres de rama:** `feature/<historia>`, `fix/<tema>`, `hotfix/<incidente>`, `docs/<tema>`.
- **Conventional commits:** `feat(etl): ...`, `fix(datos): ...`, `docs(fase4): ...`, `chore: ...`. El tipo define el incremento semver y permite generar el changelog.
- **Semver con tags anotados en `main`:** MAJOR para cambios incompatibles en el esquema o el contrato (Parquet, vista, parámetros del JRXML), MINOR para funcionalidad nueva compatible y PATCH para correcciones (este hotfix: `v1.0.0 → v1.0.1`).

## 2. Calidad del código que llega a producción vía Pull Requests

1. **Ruleset (branch protection) en `main` y `develop`:** PR obligatorio y nada de push directo, force-push ni borrado. Además: checks de estado requeridos, rama actualizada con la base antes del merge, conversaciones resueltas, *dismiss stale approvals* cuando llegan commits nuevos; en `main`, solo merges desde `develop`, `release/*` o `hotfix/*`.
2. **CI obligatorio** (`.github/workflows/ci.yml`, ya versionado, con `permissions: contents: read`):
   - `calidad-python`: `ruff check` + `ruff format --check` (con reglas bandit de seguridad), **golden tests** con `pytest` (S3 simulado con moto, sin credenciales) y `pip-audit`.
   - `secretos`: gitleaks sobre todo el historial.
   - `reporte-jrxml`: compila el JRXML con JasperReports 6.21 y verifica los requisitos del enunciado (grupos, `$V{TOTAL_COSTO}`, `$P{EstadoFiltro}`).
3. **Revisiones requeridas:** 1 aprobación en `develop` y 2 en `main`, una de ellas de **CODEOWNERS** según la ruta. Ejemplo con equipos de GitHub (el repositorio de la prueba tiene un único dueño):
   ```text
   /src/  /config/   `equipo-datos`        # pipeline y reglas de negocio
   /sql/             `equipo-datos` `dba`  # esquema y scripts de datos
   /reports/         `equipo-reportes`     # JRXML (analistas Jaspersoft)
   /.github/         `lider-tecnico`       # CI y reglas del repositorio
   ```
   Un cambio en `config/pipeline.yaml`, como el flag del hotfix, exige la revisión del equipo de datos aunque el PR lo abra otra persona.
4. **Plantilla de PR** (`.github/pull_request_template.md`): qué cambia y por qué (con enlace a la historia o al incidente), tipo, evidencia (tests, ruff, JRXML), **impacto en datos** (filas afectadas) y **plan de reversión**. Un PR de datos sin reversión no se aprueba.
5. **Estrategia de merge (ADR-018):** squash para `feature → develop` (un commit por historia, con el título del PR como conventional commit) y merge commit (`--no-ff`) para `develop → main`, `hotfix → main` y el back-merge. Así se conserva el vínculo entre ramas y es posible hacer `git revert -m 1` de un release completo.
   - *En este repositorio* todas las integraciones se hicieron con `--no-ff`. Sin GitHub no hay PR que registre el flujo, y el merge commit es la única evidencia de qué rama entró, cuándo y por qué. Por eso el `git log --graph` de la sección 3 muestra la estrategia tal cual.
6. **Seguridad de la cadena:** pre-commit en local (gitleaks, ruff, detección de llaves), Dependabot (pip, Actions, Maven, docker-compose), secret scanning con push protection y permisos de Actions en solo lectura (`docs/seguridad.md`).

## 3. Hotfix Buenaventura→Tumaco

### 3.1 Diagnóstico previo: el flag no se puede encender en el YAML versionado

La regla ya existía desde la Fase 2 (ADR-004) como feature flag apagado. Antes de tocar nada, se probó a poner `activa: true` en `config/pipeline.yaml`:

```text
E       assert 2 == 0
tests\test_load_pipeline.py:45: AssertionError
FAILED tests/test_load_pipeline.py::test_pipeline_end_to_end - assert 2 == 0
1 failed, 19 passed in 1.59s
```

El golden test `test_pipeline_end_to_end` especifica que **el valor por defecto del repositorio es "apagado"**. Los tests son la especificación y no se modifican, así que el hotfix (ADR-017) quedó así:

- **ETL:** el YAML versionado sigue con `activa: false` y producción activa el flag al ejecutar `python tareas.py etl-aws --hotfix`. El cambio de código consistió en que `etl-aws` reenvíe `--hotfix`. Antes lo ignoraba, y por eso no había forma de activar la regla en producción. Los dos estados del flag están cubiertos por tests: `test_regla_inactiva_no_cambia_datos` y `test_pipeline_con_hotfix_activo`.
- **BD del reporte:** `sql/06_hotfix_tumaco.sql`. Una transacción guarda en `ajuste_regla_negocio` (append-only) el puerto y el costo **originales** y después actualiza `operacion`. Un índice único parcial impide dos ajustes vigentes de la misma regla para la misma operación, de modo que no puede haber recargo doble. Un bloque de controles aborta todo si el impacto no es exactamente el analizado (2 operaciones, 0 entregadas, 0 descuadres). La reversión, `sql/07_revertir_hotfix_tumaco.sql`, restaura los valores auditados.

### 3.2 Comandos del flujo en un equipo con GitHub

```bash
# 1) Partir de producción actualizada (NO de develop: develop trae trabajo del sprint sin terminar)
git switch main && git pull --ff-only          # equivalente clásico: git checkout main && git pull
git switch -c hotfix/redireccion-tumaco        # equivalente: git checkout -b hotfix/redireccion-tumaco

# 2) Cambio mínimo + evidencia, en commits pequeños (conventional commits)
git add sql/06_hotfix_tumaco.sql sql/07_revertir_hotfix_tumaco.sql
git commit -m "fix(datos): redirigir Buenaventura→Tumaco con recargo del 12 % en la BD del reporte"
git add tareas.py config/pipeline.yaml docs/adr/017-*.md
git commit -m "fix(etl): activar la redirección en producción con etl-aws --hotfix"
python tareas.py test lint jrxml               # lo mismo que correrá el CI

# 3) Publicar la rama y abrir el PR contra main (plantilla: impacto en datos + reversión)
git push -u origin hotfix/redireccion-tumaco
gh pr create --base main --title "fix: redirección Buenaventura→Tumaco (+12 %)" --label hotfix

# 4) Tras CI en verde y 2 aprobaciones: merge commit (no squash) y tag PATCH
git switch main && git pull --ff-only
git merge --no-ff hotfix/redireccion-tumaco    # o el botón "Create a merge commit" del PR
git tag -a v1.0.1 -m "v1.0.1: hotfix redirección Buenaventura→Tumaco con recargo del 12 %"
git push origin main v1.0.1

# 5) Back-merge a develop (PR hotfix → develop) para que el próximo release no lo pierda
git switch develop && git pull --ff-only
git merge --no-ff hotfix/redireccion-tumaco
git push origin develop
git branch -d hotfix/redireccion-tumaco && git push origin --delete hotfix/redireccion-tumaco
```

### 3.3 Cómo se actualiza el equipo de Jaspersoft sin interrupción

Los analistas nunca se detienen: su rama `feature/reporte-costos` sale de `develop` y el hotfix no la toca. Cuando les convenga (por ejemplo, al terminar lo que tienen entre manos), traen el back-merge de una de estas dos formas:

```bash
git switch feature/reporte-costos
git fetch origin

# Opción A: rama de una sola persona. Historia lineal y PR limpio
git rebase origin/develop
python tareas.py jrxml reporte-pdf --hotfix   # el reporte ya muestra SHANGHAI 2,352.00
git push --force-with-lease                   # nunca --force a secas

# Opción B: rama compartida por varios analistas. No reescribe historia
git merge origin/develop
git push
```

- **Conflictos esperables:** ninguno en `reports/*.jrxml`, porque el hotfix no los modifica. El único archivo en común es el PDF generado (`entregables/reporte_costos_maritimos.pdf`), que es binario. Si choca, no se resuelve a mano: se regenera con `python tareas.py reporte-pdf --hotfix`. Lección aprendida: los artefactos generados solo deberían versionarse en el release.
- **Lo que sí cambia para ellos:** cambian los datos y no el diseño. Los totales por `puerto_origen` de las operaciones redirigidas suben un 12 %: SHANGHAI pasa de 2,100.00 a 2,352.00 con el filtro por defecto, y ROTTERDAM pasa de 3,150.00 a 3,348.00 si el filtro incluye RETRASADO y ENTREGADO. Sus pruebas de aceptación tienen que usar los valores nuevos (`verificar-reporte --hotfix`).

### 3.4 Lo que se ejecutó en este repositorio (local, sin remoto ni push)

Secuencia real: integración `--no-ff` de `feature/fase2`, `feature/fase1`, `feature/fase3` y `fix/tareas` en `develop` (sin conflictos: las ramas no compartían archivos), alineación del patrón de contenedor ETL↔BD (`fix/patron-contenedor`), release `develop → main` con tag `v1.0.0`, y luego el hotfix:

```bash
git switch -c hotfix/redireccion-tumaco main               # desde v1.0.0
# 3 commits fix: (datos, etl, reporte); pre-commit (gitleaks, ruff, whitespace) en cada uno
git switch main && git merge --no-ff hotfix/redireccion-tumaco
git tag -a v1.0.1 -F <mensaje>
git switch develop && git merge --no-ff hotfix/redireccion-tumaco   # back-merge
```

`git log --graph --oneline --all --decorate`, **pegado literal** antes del commit de esta documentación (`evidencias/fase4_git_log.txt`):

```text
*   3340d42 (HEAD -> docs/fase4, develop) Merge hotfix/redireccion-tumaco en develop (back-merge de v1.0.1)
|\
| | *   736fbe5 (tag: v1.0.1, main) Merge hotfix/redireccion-tumaco: redirección Buenaventura→Tumaco (+12 %)
| | |\
| | |/
| |/|
| * | 7ac9b64 (hotfix/redireccion-tumaco) fix(reporte): regenerar el PDF de costos con el hotfix Tumaco aplicado
| * | 7cbe137 fix(etl): activar la redirección en producción con etl-aws --hotfix
| * | 0521a2a fix(datos): redirigir Buenaventura→Tumaco con recargo del 12 % en la BD del reporte
| |/
| *   c77569d (tag: v1.0.0) Merge develop: release v1.0.0 (Fases 1, 2 y 3 integradas)
| |\
| |/
|/|
* |   8f482e3 Merge fix/patron-contenedor: patrón ISO 6346 igual en ETL y BD
|\ \
| * | 35e5dfd (fix/patron-contenedor) fix(config): alinear patrón de contenedor con el CHECK ISO 6346 de la BD
|/ /
* |   254bfbb Merge fix/tareas: ocultar la clave de PostgreSQL y reenviar --hotfix
|\ \
| * | 8bdf143 (fix/tareas) fix(tareas): ocultar la clave de PostgreSQL en consola y reenviar --hotfix
| |/
* |   bc0a6c9 Merge feature/fase3: reporte JRXML de costos marítimos e integración REST
|\ \
| * | c4e1f86 (feature/fase3) feat(reporte): JRXML de costos marítimos con filtro por estado e integración REST
* | | 8065441 Merge feature/fase1: modelo 3NF, DDL re-ejecutable y demo ACID
|\| |
| * | 9de636d (feature/fase1) feat(modelo): modelo 3NF con historial, DDL re-ejecutable y demo ACID en PostgreSQL
| |/
* |   d520454 Merge feature/fase2: pipeline ETL CSV→Parquet en S3 y optimización SQL
|\ \
| |/
|/|
| * fd6a068 (feature/fase2) docs(fase2): evidencia de carga real a S3 con idempotencia y mínimo privilegio
| * 6f51e51 feat(etl): pipeline CSV→Parquet en S3 con cuarentena, hotfix configurable y optimización SQL
|/
* 3e4ca55 chore: estructura inicial
```

El mismo historial como `gitGraph` (los ids son los hashes reales):

```mermaid
gitGraph
  commit id: "3e4ca55 inicial"
  branch develop
  checkout develop
  branch feature/fase2
  checkout feature/fase2
  commit id: "6f51e51 feat(etl)"
  commit id: "fd6a068 docs(fase2)"
  checkout develop
  branch feature/fase1
  checkout feature/fase1
  commit id: "9de636d feat(modelo)"
  branch feature/fase3
  checkout feature/fase3
  commit id: "c4e1f86 feat(reporte)"
  checkout develop
  branch fix/tareas
  checkout fix/tareas
  commit id: "8bdf143 fix(tareas)"
  checkout develop
  merge feature/fase2 id: "d520454"
  merge feature/fase1 id: "8065441"
  merge feature/fase3 id: "bc0a6c9"
  merge fix/tareas id: "254bfbb"
  branch fix/patron-contenedor
  checkout fix/patron-contenedor
  commit id: "35e5dfd fix(config)"
  checkout develop
  merge fix/patron-contenedor id: "8f482e3"
  checkout main
  merge develop id: "c77569d release" tag: "v1.0.0"
  branch hotfix/redireccion-tumaco
  checkout hotfix/redireccion-tumaco
  commit id: "0521a2a fix(datos)"
  commit id: "7cbe137 fix(etl)"
  commit id: "7ac9b64 fix(reporte)"
  checkout main
  merge hotfix/redireccion-tumaco id: "736fbe5 hotfix" tag: "v1.0.1"
  checkout develop
  merge hotfix/redireccion-tumaco id: "3340d42 back-merge"
```

### 3.5 Evidencia del resultado

| Capa | Comando | Resultado | Archivo |
|---|---|---|---|
| Golden tests | `python tareas.py test` | **20 passed** en `hotfix/*`, `main` y `develop`, las tres corridas en `fase4_tests.txt` (incluye `test_redirige_solo_operaciones_no_entregadas`: 2352.00, 1848.00 y OP-001 = 1500.00) | `fase4_tests.txt` |
| ETL (S3 simulado) | `python tareas.py etl-local --hotfix` | `6 leídos, 5 válidos, 1 en cuarentena, 2 redirigidos`; segunda ejecución con los mismos ETag (idempotente) | `fase4_etl_local_hotfix.txt` |
| Parquet curado | lectura de la llave `curated/` | OP-002 TUMACO 2352.00 (original 2100.00), OP-004 TUMACO 1848.00 (original 1650.00), OP-001 BUENAVENTURA 1500.00 sin `regla_aplicada` | `fase4_parquet_hotfix.txt` |
| BD del reporte | `db-sql --archivo 06_hotfix_tumaco.sql` | `UPDATE 2`; re-ejecución `UPDATE 0`; reversión `UPDATE 2` con los originales exactos; re-aplicación `UPDATE 2` | `fase4_hotfix_bd.txt` |
| Reporte PDF | `reporte-pdf --hotfix` + `verificar-reporte --hotfix` | `SHANGHAI: TOTAL_COSTO = 2,352.00` → **CORRECTO**. Con los 4 estados: `ROTTERDAM = 3,348.00` (1,500.00 ENTREGADO sin cambio + 1,848.00) | `fase4_reporte_hotfix.txt` |

El PDF versionado en `entregables/` queda **con el hotfix**, porque representa producción desde v1.0.1. El PDF previo sigue disponible en el tag `v1.0.0` (`git show v1.0.0:entregables/reporte_costos_maritimos.pdf`).

## 4. Gestión Scrum del cambio urgente

### 4.1 Evaluación del impacto técnico

| Dimensión | Impacto | Cómo se controla |
|---|---|---|
| **Código** | Mínimo: la regla ya existía detrás de un flag (ADR-004). Solo cambia `etl-aws --hotfix` | La configuración cambia, la lógica no. Los tests cubren los dos estados del flag |
| **Datos** | **2 de 6 operaciones**: OP-2026-002 (EN TRANSITO) y OP-2026-004 (RETRASADO). OP-2026-001 queda excluida por estar ENTREGADO y OP-2026-006 está en cuarentena | Auditoría con valores originales; el script aborta si el impacto real no es el analizado |
| **Reporte** | El diseño no cambia, pero los **costos agrupados por puerto de origen** suben: SHANGHAI de 2,100.00 a 2,352.00 (filtro por defecto) y ROTTERDAM de 3,150.00 a 3,348.00 (con todos los estados). El reporte no muestra el destino, así que el cambio de puerto no se ve | Los analistas actualizan sus valores esperados (`verificar-reporte --hotfix`) |
| **Riesgos** | (1) OP-2026-004 es **REFRIGERADO**: ¿Tumaco tiene conexiones *reefer*? (2) Ambigüedad en la base del 12 %. (3) Recargo doble si se re-ejecuta. (4) Olvidar el back-merge. (5) Facturación ya emitida con el costo viejo | (1) y (2): preguntas al negocio *antes* de desplegar. (3) Idempotencia probada. (4) Paso obligatorio en el PR. (5) Avisar a Finanzas |

Estimación: entre medio día y un día de un developer, incluidas revisión, despliegue y verificación. Este hotfix se completó en menos de 2 h porque la regla ya estaba diseñada como configuración. Esa es la razón para modelar las reglas de negocio como datos y no como `if`.

### 4.2 Roles: qué pasa en la Daily y qué pasa después

- **La Daily es de los developers** (15 min, sobre el avance hacia el Sprint Goal). No es una reunión para negociar alcance. Ahí solo se informa: *"Entró un incidente de negocio. Impacto preliminar: 2 operaciones, la regla ya existe con flag, estimo menos de un día. Propongo que nos quedemos 15 min con el PO después de la Daily"*.
- **Justo después**, en una conversación aparte con el **PO** (dueño del valor y de las prioridades del Product Backlog), el **SM** (facilita y protege el foco, no decide alcance) y los developers implicados:
  - El PO confirma el valor y la urgencia y responde, o consigue respuesta a, las preguntas al negocio.
  - Los **developers** deciden *cómo* hacerlo y si cabe, porque el Sprint Backlog es suyo.
  - Si hay que sacar trabajo del sprint, lo acuerdan PO y developers.

### 4.3 Opciones que se ponen sobre la mesa

| Opción | Cuándo aplica | Efecto en el sprint |
|---|---|---|
| **(a) Expedite: hotfix fuera del flujo del sprint, con la DoD completa** | Urgencia de producción con alcance pequeño y bien acotado | Consume capacidad que se hace visible en el Sprint Backlog. El Sprint Goal no cambia |
| **(b) Entra al sprint sacando trabajo de esfuerzo equivalente** | Cuando el hotfix no cabe en la holgura | El PO elige qué PBI de menor prioridad vuelve al Product Backlog, **sin romper el Sprint Goal** |
| **(c) Cancelar el sprint** | Solo si el Sprint Goal pierde sentido (por ejemplo, si el negocio cerrara la ruta) | **Solo el PO puede cancelarlo.** No aplica aquí: la automatización del pipeline sigue teniendo sentido |

"Esperar al cierre del sprint dentro de 4 días" no es una opción: el bloqueo es real y cada carga que sale hacia Buenaventura tiene un costo operativo.

### 4.4 Propuesta concreta (24 h)

Se propone la opción **(a)**: hotfix `v1.0.1` desde `main`, a cargo de un developer de datos. El resto del equipo, incluidos los analistas de Jaspersoft, sigue con el Sprint Goal. Si el hotfix supera 1 día, se pasa a la opción (b) y el PO saca del sprint la historia de menor prioridad.

| Tiempo (T0 = fin de la Daily) | Actividad | Responsable |
|---|---|---|
| T0 → T+0:30 | Conversación con PO y SM; envío de las preguntas al negocio | Developer, PO, SM |
| T+0:30 → T+3:00 | Rama `hotfix/*`, cambio mínimo, tests y scripts de aplicación y reversión | Developer |
| T+3:00 → T+5:00 | PR: CI en verde, revisión de CODEOWNERS (datos) y del DBA para `sql/06` | Revisores |
| T+5:00 → T+7:00 | Ensayo sobre una copia de producción: `sql/06`, `etl-aws --hotfix` en staging, reporte con `--hotfix` y comparación de las cifras con el PO | Developer + PO |
| T+7:00 → T+8:00 | **Aprobación del PO** y respuestas del negocio confirmadas. Si OP-004 (refrigerado) no puede ir a Tumaco, hay que excluirla antes del despliegue: hoy la regla solo excluye por **estado** (`estados_excluidos`), así que requiere un cambio pequeño (`tipos_carga_excluidos` en la regla, en `reglas.py` y en `sql/06`, cuyo control de "exactamente 2" pasaría a 1), con su test | PO / Developers |
| T+8:00 → T+10:00 | Despliegue en una ventana acordada: merge a `main`, tag `v1.0.1`, `sql/06` y `etl-aws --hotfix`; luego back-merge a `develop` | Developer |
| T+10:00 → T+24:00 | Monitoreo (conteos, cuarentena, reporte), comunicación a los stakeholders y holgura para imprevistos | Developer + PO |

### 4.5 Preguntas al negocio (antes de desplegar)

1. **¿Tumaco opera contenedores refrigerados y carga peligrosa?** OP-2026-004 es REFRIGERADO. Si Tumaco no tiene conexiones *reefer*, esa carga necesita otro destino o una excepción en la regla.
2. **¿Sobre qué base se calcula el 12 %?** ¿Sobre `costo_usd` total o solo sobre el flete? ¿Se suma a recargos previos o los sustituye? (Supuesto aplicado: 12 % sobre `costo_usd` total, redondeo HALF_UP a 2 decimales.)
3. **¿Desde cuándo y hasta cuándo rige?** La vigencia decide cuándo apagar el flag y ejecutar la reversión. ¿Aplica a operaciones RETRASADO? (Supuesto: sí.) ¿Y a las que ya están en ADUANA en Buenaventura?
4. ¿Quién asume el sobrecosto, el cliente o Roldán? ¿Hay facturas ya emitidas que haya que ajustar?
5. ¿La bodega destino (Cali) se mantiene? El trayecto terrestre Tumaco→Cali es distinto.

### 4.6 Definición de Hecho aplicada al hotfix (no se relaja por la urgencia)

- [x] Cambio mínimo y configurable: flag + script SQL, sin `if` hardcodeado.
- [x] Golden tests 20/20 en `hotfix/*`, `main` y `develop`; `ruff` limpio; el JRXML compila con 0 fallas.
- [x] Impacto en datos verificado: exactamente 2 filas, ENTREGADO excluido y cuarentena intacta.
- [x] Idempotencia demostrada (re-ejecución = `UPDATE 0`; ETL con los mismos ETag).
- [x] Reversión probada (`sql/07` restaura 2100.00 y 1650.00 exactos).
- [x] Reporte regenerado y verificado contra el CSV (`verificar-reporte --hotfix`: CORRECTO).
- [x] Tag `v1.0.1` y back-merge a `develop`.
- [x] ADR-017 y esta documentación.
- [x] Aprobación del PO: **simulada** en esta prueba (ver supuestos, sección 5). En un equipo real queda registrada en el PR, que la plantilla exige.
- [x] Revisión por CODEOWNERS: no aplica en local (repositorio de un solo autor, sin remoto); el flujo con PR, ruleset y CODEOWNERS está descrito en la sección 2.

### 4.7 Comunicación y cierre

- **Antes:** el PO avisa a Operaciones, Comercial y Finanzas de qué cambia, desde cuándo, cuáles son las operaciones afectadas y cuál es el nuevo costo.
- **Después:** aviso de "desplegado v1.0.1" con las cifras del reporte y el procedimiento de reversión.
- **Sprint Review:** se muestra el hotfix como trabajo realizado fuera del plan, con su costo en capacidad.
- **Retrospectiva:** ¿por qué llegó como urgencia? Acción propuesta: reservar entre un 10 % y un 15 % de capacidad para incidentes y tener reglas de contingencia preconfiguradas.

### 4.8 Plan de reversión

1. **ETL:** ejecutar sin `--hotfix` (`python tareas.py etl-aws`). La regla recalcula desde `puerto_destino_original` y `costo_usd_original` y la carga sobrescribe la misma llave del Parquet, sin duplicados (idempotencia, ADR-002).
2. **BD:** `python tareas.py db-sql --archivo 07_revertir_hotfix_tumaco.sql` restaura los originales **auditados**. No se divide entre 1.12, para no perder centavos. La auditoría queda marcada `REVERTIDO` y no se borra.
3. **Código:** si hiciera falta, `git revert -m 1 736fbe5` en un PR a `main` y tag `v1.0.2`.
4. **Reporte:** regenerar con `python tareas.py reporte-pdf` (sin `--hotfix`).

## 5. Supuestos declarados

- El 12 % se aplica sobre `costo_usd` total, con `ROUND_HALF_UP` a 2 decimales y siempre desde el costo original (sin recargo compuesto).
- RETRASADO sí se redirige: no ha llegado. Solo ENTREGADO es final (`estado_operacion.es_final`).
- La "producción" de la prueba es la ejecución `etl-aws` y la base PostgreSQL de la que lee el reporte. No se ejecutó `etl-aws --hotfix` contra S3 real en esta fase (queda como paso de despliegue; la evidencia es con moto).
- El nombre de la rama es `hotfix/redireccion-tumaco`. Cualquier nombre descriptivo bajo `hotfix/` cumple la convención.
- **La aprobación del PO y las respuestas del negocio (sección 4.5) se simularon** para poder ejecutar el hotfix de punta a punta: se asumió que el 12 % aplica al costo total, que RETRASADO se redirige y que OP-004 (refrigerada) puede ir a Tumaco. En un caso real, el merge a `main` (T+8:00 de la sección 4.4) espera esas respuestas; si alguna cambia, se ajusta la regla antes del despliegue, no después.
- `feature/fase3` nació de `feature/fase1` y no de `develop`, a propósito: la vista del reporte depende del DDL de la Fase 1, que aún no estaba integrado. Es una rama apilada (*stacked branch*): se integró a `develop` después de `feature/fase1`, en orden. Con PR reales, el PR de la Fase 3 apuntaría a `feature/fase1` hasta que esta se fusionara.
- Los commits llevan la línea `Co-Authored-By: Claude`: el trabajo se hizo con asistencia de IA, con las decisiones, la verificación y la responsabilidad del autor (ver README).

## Preguntas probables del evaluador

1. **¿Por qué el hotfix sale de `main` y no de `develop`?**
   Porque `develop` lleva trabajo del Sprint 3 sin terminar, como el reporte de los analistas. Si saliera de `develop`, ese trabajo llegaría a producción junto con el arreglo. Desde `main` (v1.0.0) el PR contiene **solo** el arreglo, y el back-merge a `develop` evita que el siguiente release lo pierda.
2. **¿Por qué no pusiste `activa: true` en el YAML?**
   Lo probé, y el golden test `test_pipeline_end_to_end` falla (`assert 2 == 0`) porque especifica que el valor por defecto del repositorio es "apagado". Un default seguro en el repositorio y la activación por entorno es la práctica correcta para un flag de contingencia: dev y CI no heredan una regla de emergencia, y apagarla no requiere un despliegue de código.
3. **¿Qué impide un recargo doble si alguien re-ejecuta el pipeline o el script SQL?**
   En la ETL, la regla siempre calcula desde `costo_usd_original` y primero deshace lo que ella misma aplicó (función pura). En la base de datos, un índice único parcial permite como máximo un ajuste vigente por operación y regla, y el filtro `NOT EXISTS` deja fuera las filas ya ajustadas. La re-ejecución dio `UPDATE 0` y los costos siguieron en 2352.00 y 1848.00.
4. **¿Cómo negocias el plazo de 24 h si el sprint cierra en 4 días?**
   En la Daily solo informo del impacto; la negociación es justo después, con el PO y el SM. Propongo un expedite fuera del sprint con la DoD completa, porque es pequeño, la regla ya existía y el Sprint Goal no cambia. Si supera un día, el PO saca una historia equivalente. Cancelar el sprint solo lo puede hacer el PO, y solo si el objetivo pierde sentido, que no es el caso.
5. **¿Qué preguntarías al negocio antes de desplegar?**
   Si Tumaco opera refrigerados y peligrosos (OP-2026-004 es refrigerada), sobre qué base se aplica el 12 % y si se acumula con otros recargos, y cuál es la vigencia (desde y hasta cuándo), porque de ella depende cuándo apagar el flag y ejecutar `sql/07`. También quién asume el sobrecosto y si hay facturas ya emitidas.
