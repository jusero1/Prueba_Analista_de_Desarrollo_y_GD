# ADR-013: `$P{EstadoFiltro}` como `java.util.Collection` con `$X{IN}`

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 3

## Contexto
El enunciado pide que el usuario de JasperReports Server pueda filtrar el reporte para ver "únicamente los contenedores en estado 'EN TRANSITO' o 'ADUANA'". La "o" admite ver uno de los dos o los dos a la vez. Los estados de la BD están en MAYÚSCULAS porque la ETL los estandariza, y ese es el motivo por el que el filtro funciona.

## Opciones consideradas
1. **`String` con `WHERE estado_actual = $P{EstadoFiltro}`:** simple, pero solo permite un estado a la vez. Para ver los dos habría que inventar un valor "TODOS" con lógica extra.
2. **`String` con `$P!{EstadoFiltro}` (sustitución literal):** permite armar listas a mano, pero pega texto en el SQL, lo que abre la puerta a la inyección SQL. Queda descartada.
3. **`java.util.Collection` con `$X{IN, estado_actual, EstadoFiltro}`:** Jasper genera `estado_actual IN (?, ?)` con parámetros enlazados (*bind*). Admite uno o varios valores y en el servidor se conecta a un input control multiselección.

## Decisión
Opción 3. El valor por defecto es `Arrays.asList("EN TRANSITO", "ADUANA")`. En JasperReports Server, el input control es de tipo *Multi-select List of Values*, obligatorio, con esos dos valores y ambos marcados por defecto.

## Consecuencias
- Se elimina la inyección SQL y la selección múltiple queda resuelta.
- Riesgo conocido: `$X{IN}` con una colección **vacía o nula** no filtra y devuelve todos los estados (genera `0 = 0`). Se mitiga en tres capas: el JRXML trae un valor por defecto, el control es obligatorio en el servidor y el backend valida contra una lista blanca (`EN TRANSITO`, `ADUANA`) antes de llamar a la REST API.
- El subtítulo del reporte imprime el filtro aplicado. Así queda constancia del filtro en el PDF exportado, lo que sirve para auditoría.
