# ADR-005: Decimal con ROUND_HALF_UP para costo_usd

- **Estado:** aceptada
- **Fecha:** 2026-11-29
- **Fase:** 2

## Contexto
`costo_usd` se recalcula (recargo del 12 %) y alimenta un reporte financiero. `float` es binario (`0.1 + 0.2 != 0.3`), y el `round()` de Python redondea "al par" (HALF_EVEN), que no es el redondeo que espera finanzas.

## Opciones consideradas
1. `float64` de pandas: rápido, pero impreciso para dinero.
2. Centavos en `int64`: exacto, pero obliga a convertir en cada borde y es fácil olvidar la escala.
3. **`decimal.Decimal`** construido desde el texto del CSV, con `quantize(Decimal("0.01"), ROUND_HALF_UP)`, y `decimal128(12,2)` en Parquet (equivale a `NUMERIC(12,2)` en PostgreSQL).

## Decisión
Opción 3. El porcentaje del YAML también se convierte con `Decimal(str(0.12))` para no arrastrar el error binario del float.

## Consecuencias
En pandas la columna queda como `object` (más lenta, algo irrelevante con este volumen). Para millones de filas convendría el tipo `decimal128` de Arrow (`pd.ArrowDtype`) o centavos enteros. El tipo decimal se conserva de punta a punta: CSV → pandas → Parquet → Athena/PostgreSQL.
