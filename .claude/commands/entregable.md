---
description: Consolida el documento final de entrega y el paquete del repositorio.
---
1. Verifica que existen docs/entrega/fase1.md…fase4.md; si falta algo, lista qué y detente.
2. Corre `python tareas.py test`, `python tareas.py lint` y `python tareas.py jrxml`; incluye los resultados en la sección de evidencias.
3. Genera `entregables/Prueba_Tecnica_Sebastian_Segura.md` con: portada (cargo, fecha, autor), resumen ejecutivo (media página), supuestos y hallazgos del enunciado (calificaciones 0–100, OP-2026-006, NULL en texto, mayúsculas vs filtro), las 4 fases (contenido de faseN.md sin las "Preguntas probables"), evidencias y cómo reproducir.
   Agrega el front matter YAML para Eisvogel (title, subtitle "Analista de Desarrollo y Gobierno de Datos — Roldán Logistics", author, date, titlepage: true, toc-own-page: true).
4. Ejecuta `python tareas.py entregable-pdf` (Docker: mermaid-cli + pandoc/extra con Eisvogel). Si la plantilla o el render de Mermaid fallan, prueba sin `--template eisvogel` y, en último caso, deja los diagramas como código. Abre el PDF resultante y revisa que los diagramas, tablas y bloques de código se vean bien.
5. Actualiza README.md (cómo ejecutar en < 10 min) y muestra el árbol final del repo.
6. Revisa ortografía y que no haya credenciales: `git grep -nE "AKIA|aws_secret|password"`.
