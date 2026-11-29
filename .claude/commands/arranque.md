---
description: Primer paso. Verifica entorno, fija la hora límite y prepara el repo.
argument-hint: <hora límite de entrega, ej. "2026-11-30 08:00">
---
La hora límite de entrega es: $ARGUMENTS

0. Recuérdale a Sebas que inicie YA la creación de la cuenta AWS (docs/guia_aws.md, paso 1), porque la activación puede tardar; sigue con lo demás mientras tanto.
1. Lee CLAUDE.md, docs/plan_24h.md y docs/analisis_inicial.md.
2. Sebas usa **Windows**. Verifica: `python --version` (≥3.11), `git --version`, `docker info` (Docker Desktop encendido), `aws --version`, `gh --version`. Java/Maven no son necesarios (tareas.py usa Docker). Indica qué falta y cómo instalarlo en Windows.
3. Ejecuta `python tareas.py setup` y `python tareas.py test` (se espera que fallen con NotImplementedError: es lo normal). Genera una clave aleatoria para POSTGRES_PASSWORD en `.env` **sin mostrarla** (pídele a Sebas que la pegue él o usa un comando que escriba directo al archivo).
4. Si no hay repo git: propón `git init -b main`, primer commit ("chore: estructura inicial") y rama `develop`, y trabaja en ramas `feature/faseN` desde `develop` (pide confirmación). El historial es evidencia de la Fase 4.
5. Recalcula docs/plan_24h.md con horas reales de reloj a partir de ahora y la hora límite, conservando el orden y los timeboxes proporcionales. Muéstrame el plan en una tabla.
