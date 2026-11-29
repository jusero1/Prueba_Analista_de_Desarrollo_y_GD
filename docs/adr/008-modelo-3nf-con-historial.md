# ADR-008: Modelo 3NF con catálogos y tabla de historial de estados

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 1

## Contexto
El CSV es una tabla plana de 14 columnas: el transportista (nombre y contacto), los puertos, la bodega y el coordinador se repiten en cada fila. Además, `estado_actual` solo guarda el último estado, sin trazabilidad. La Fase 3 necesita agrupar por puerto de origen y estado, y la Fase 4 necesita cambiar el destino a Tumaco de forma auditable.

## Opciones consideradas
1. **Tabla única** (como el CSV): simple, pero con anomalías de actualización, inserción y borrado, y sin historial.
2. **3NF con catálogos + `operacion` + `historial_estado`**, guardando además `id_estado_actual` en la operación: elimina las dependencias transitivas y añade trazabilidad. A cambio hay más tablas y JOIN.
3. 3NF con el estado actual calculado solo desde el historial (vista "último evento"): sin redundancia, pero cada lectura del reporte tiene que agregar el historial.
4. Modelo dimensional (estrella): útil para analítica, pero el enunciado pide 3NF para la capa operacional.

## Decisión
Opción 2. Además: llaves naturales cuando existe un estándar estable (UN/LOCODE para puertos, ISO 6346 para contenedores, los códigos TR-xx y OP-xxxx-xxx de origen); ids sustitutos `SMALLINT` para catálogos de texto libre; y el coordinador como atributo de la operación (una muestra de 6 filas no prueba que dependa del transportista).

## Consecuencias
`id_estado_actual` es una redundancia controlada: su coherencia con el historial depende de escribir ambos en la misma transacción (ADR-010). Si el reporte creciera a escala analítica, se derivaría un modelo estrella desde este (Fase 2: Parquet + Athena) sin tocar la capa operacional.
