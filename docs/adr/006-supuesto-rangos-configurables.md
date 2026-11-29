# ADR-006: Validación de rangos configurable (supuesto "calificaciones 0–100")

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 2

## Contexto
El enunciado pide "validar que las calificaciones estén entre 0 y 100", pero el CSV no tiene ninguna columna de calificaciones (el texto parece reutilizado de otra prueba).

## Opciones consideradas
1. Ignorar el requisito: deja sin respuesta un punto del enunciado.
2. Inventar una columna de calificación: fabrica datos.
3. **Aplicar la intención del requisito (validar rangos) a las métricas reales** y dejarla configurable.

## Decisión
Opción 3, declarada como supuesto. `config/pipeline.yaml → validacion.rangos` define `min`, `max` y si cada límite es inclusivo, por columna: `peso_kg` en (0, 32500] kg (peso bruto máximo aproximado de un contenedor de 40') y `costo_usd` en [0, 100000]. Si aparece una columna `calificacion`, basta con agregar `calificacion: {min: 0, max: 100}`, sin tocar código.

## Consecuencias
Los límites de negocio (32 500 kg y 100 000 USD) son supuestos que hay que validar con el área de operaciones. Un costo de 0 se acepta (`min_inclusivo: true`) porque podría tratarse de una operación bonificada. OP-006 se rechaza por el peso y el estado, no por el costo.
