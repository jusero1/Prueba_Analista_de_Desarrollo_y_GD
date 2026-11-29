# ADR-009: Tipos exactos y restricciones de integridad en la base de datos

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 1

## Contexto
La ETL (Fase 2) ya valida los datos, pero la BD puede recibir escrituras por otras vías (scripts, la aplicación, un job heredado de Talend). OP-2026-006 demuestra que llegan datos inválidos. El dinero se recalcula (recargo del 12 %) y se reporta.

## Opciones consideradas
1. Validar solo en la ETL: un único lugar, pero la BD queda indefensa ante cualquier otro escritor.
2. **Invariantes en la BD + reglas configurables en la ETL**: dos capas de defensa sin duplicar lo que cambia.
3. Todas las reglas en la BD (incluidos los máximos de peso y costo): un cambio de política obligaría a hacer una migración del esquema.

## Decisión
Opción 2. La BD impone lo que nunca cambia: `NUMERIC(12,2)` para el costo (exacto; ni `FLOAT` ni `MONEY`), `peso_kg > 0`, `costo_usd >= 0`, `origen <> destino`, el formato ISO 6346 y la FK a catálogos (que rechaza a TR-99 y el estado "DESCONOCIDO"). Las FK van con `ON DELETE RESTRICT` y todas tienen índice. Los límites de negocio (peso máximo 32 500 kg, costo máximo) quedan en `config/pipeline.yaml`. Complementa el ADR-005 (Decimal en Python).

## Consecuencias
Un dato inválido no entra aunque se salte la ETL (`02_datos.sql` lo comprueba con OP-2026-006). El dígito de control ISO 6346 no se valida porque los 6 contenedores del CSV no lo cumplen (datos ficticios); en producción sería una alerta de calidad en la ETL. Nota: el patrón de la BD (`^[A-Z]{3}[UJZ][0-9]{7}$`) es más estricto que el del YAML (`^[A-Z]{4}[0-9]{7}$`); conviene alinear el YAML.
