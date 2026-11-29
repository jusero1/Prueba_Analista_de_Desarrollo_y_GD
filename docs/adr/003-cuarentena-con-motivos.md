# ADR-003: Cuarentena de registros inválidos con motivos acumulados

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 2

## Contexto
OP-2026-006 trae peso negativo, estado "Desconocido", transportista TR-99 y contacto `"NULL"`. Hay que decidir qué hacer con los registros que no cumplen las reglas de calidad.

## Opciones consideradas
1. **Borrar o filtrar en silencio**: es simple, pero se pierde información y nadie corrige el origen.
2. **Hacer fallar todo el lote**: es seguro, pero un registro malo bloquea cinco buenos.
3. **Corregir automáticamente** (p. ej. `abs(peso)`): inventa datos, algo inaceptable tratándose de costos.
4. **Cuarentena**: el registro original (texto tal como llegó) va a `quarantine/operaciones/lote=.../` con una columna `motivo_rechazo` que acumula *todos* los motivos, separados por `"; "` y nombrando la columna afectada.

## Decisión
Cuarentena. Los válidos siguen a la capa curada; los inválidos quedan auditables y se pueden reprocesar. El resumen del pipeline los cuenta y el log los registra como `WARNING`.

## Consecuencias
- Los duplicados de `id_operacion` también van a cuarentena (se conserva la primera ocurrencia).
- TR-99 no se rechaza por sí solo, porque el CSV no trae un catálogo maestro de transportistas. En la base de datos (Fase 1) lo detecta la FK a `transportista`. El contacto nulo tampoco es motivo de rechazo (no es obligatorio).
- Pendiente operativo: definir un responsable y un SLA de revisión de la cuarentena. El ciclo de vida del bucket la expira a los 90 días.
