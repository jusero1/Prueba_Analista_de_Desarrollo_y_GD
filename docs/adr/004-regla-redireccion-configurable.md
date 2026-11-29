# ADR-004: Redirección de puertos como regla configurable con feature flag

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 2 (se activa en la Fase 4)

## Contexto
El negocio pide, con urgencia y por un tiempo indefinido, redirigir Buenaventura→Tumaco con un 12 % de sobrecosto.

## Opciones consideradas
1. **`if` hardcodeado** en la transformación: es rápido, pero revertirlo exige otro despliegue y no deja auditoría.
2. **UPDATE directo en la base de datos**: pierde el valor original y no es reproducible.
3. **Regla declarativa en `config/pipeline.yaml`** (`activa`, `puerto_original`, `puerto_nuevo`, `recargo_pct`, `estados_excluidos`), aplicada por `etl.reglas.aplicar_redireccion`.

## Decisión
Opción 3. La función es pura y siempre calcula **desde `puerto_destino_original` y `costo_usd_original`**: primero deshace lo que la misma regla hubiera aplicado y luego, si está activa, la vuelve a aplicar. Por eso es idempotente (nunca hay recargo doble) y reversible (apagar el flag restaura los valores). Excluye `ENTREGADO` y solo corre sobre los válidos, así que la cuarentena nunca se recalcula.

## Consecuencias
- Resultado esperado con el flag activo: solo OP-002 (2100.00→2352.00) y OP-004 (1650.00→1848.00).
- Las columnas de auditoría se agregan siempre, con el flag encendido o apagado, para que el esquema Parquet sea estable.
- Las reglas no se encadenan (A→B→C): cada una evalúa el destino original. Si hiciera falta encadenarlas, se definiría un orden explícito.
