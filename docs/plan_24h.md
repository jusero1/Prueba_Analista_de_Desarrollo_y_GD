# Plan de ejecución — domingo 29-nov-2026 (entrega límite: lunes 30-nov 8:00 a. m.)

Meta: **terminar hoy a las 23:30**, con la mañana del lunes como colchón. Orden por **peso en la nota** y **dependencias**: la Fase 2 (30 %) va primero y no depende de nada; la Fase 1 produce el DDL que alimenta la vista del reporte (Fase 3); la Fase 4 reutiliza la regla de redirección de la Fase 2.

> **Recalculado el domingo 29-nov a las 12:56** (inicio real, 1 h 56 min tarde). Se mantiene el cierre a las 23:30 y se comprimen los bloques restantes al 87 % (620 de 710 min), conservando orden y proporciones. Columna "Antes" = horario original.

| Hora | Min | Antes | Bloque | Comando | Salida mínima aceptable |
|---|---|---|---|---|---|
| 12:55–13:10 | 15 | 11:00–11:40 | Arranque: crear cuenta AWS **primero**, entorno, git, ramas | `/arranque` | `python tareas.py test` corre; repo con `main` y `develop` |
| 13:10–16:05 | 175 | 11:40–15:00 | Fase 2: ETL, carga real a S3, optimización SQL | `/fase2` | 20/20 tests, `python tareas.py etl-aws` + `python tareas.py aws-verificar`, fase2.md |
| 16:05–16:45 | 40 | 15:00–15:45 | Almuerzo / pausa | — | — |
| 16:45–18:15 | 90 | 15:45–17:30 | Fase 1: 3NF, DDL, ACID ejecutado en Docker, Talend | `/fase1` | ER Mermaid + DDL + demo ACID + fase1.md |
| 18:15–20:25 | 130 | 17:30–20:00 | Fase 3: JRXML + PDF real + REST | `/fase3` | JRXML compila, `python tareas.py reporte-pdf`, fase3.md |
| 20:25–20:50 | 25 | 20:00–20:30 | Pausa | — | — |
| 20:50–22:10 | 80 | 20:30–22:00 | Fase 4: ramas, hotfix real en git, Scrum | `/fase4` | gitGraph + log real + fase4.md |
| 22:10–22:50 | 40 | 22:00–22:45 | Evaluación independiente y correcciones top-5 | `/evaluar` | brechas cerradas |
| 22:50–23:30 | 40 | 22:45–23:30 | PDF final + publicación en GitHub | `/entregable` → `/publicar` | PDF + repo + tag v1.0.0 |
| Lunes 6:30–7:30 | 60 | igual | Simulacro de sustentación y envío | `/simulacro` | correo enviado antes de las 8:00 |

Colchón real: 23:30 → 06:30 (sueño) y 07:30 → 08:00. Si algún bloque se pasa de +30 min, aplicar recortes (abajo) antes de tocar el colchón.

Usa `/estado` al cerrar cada bloque.

## Si vas atrasado (recortes en este orden)
1. Benchmark con 1M de filas (Fase 2) → explicar la estrategia con un EXPLAIN de ejemplo.
2. Consulta en Athena → solo `aws-verificar`.
3. Anexo Power BI → no se hace.
4. Ejecución real del hotfix en git → solo comandos documentados (pero intenta conservarla: es evidencia fuerte).
5. Plantilla Eisvogel → PDF simple de pandoc.

**No recortar nunca:** tests en verde, carga real a S3 (o, si AWS no activa la cuenta a tiempo, `python tareas.py etl-local` + explicación), JRXML que compile, supuestos declarados y respuesta Scrum con roles correctos.

## Reglas para no perder tiempo
- Una fase a la vez; commit al cerrar cada bloque (si algo se rompe, vuelves atrás en segundos).
- Si un bloque supera su tiempo en más de 30 min, aplica el recorte y sigue.
- Lee lo que Claude produce mientras se ejecutan los tests: la sustentación es tuya.
