"""Reglas de negocio configurables (p. ej. redirección de puertos por contingencia)."""

from __future__ import annotations

import pandas as pd


def aplicar_redireccion(df: pd.DataFrame, regla: dict) -> pd.DataFrame:
    """Redirige operaciones de regla["puerto_original"] a regla["puerto_nuevo"] con recargo.

    - Si regla["activa"] es False, devuelve una copia sin cambios de negocio.
    - Excluye estados en regla["estados_excluidos"] (p. ej. ENTREGADO).
    - Recargo: costo_usd_original * (1 + recargo_pct), Decimal con ROUND_HALF_UP a 2 decimales.
    - Agrega columnas de auditoría: puerto_destino_original, costo_usd_original, regla_aplicada
      (nombre de la regla o nulo si no aplicó).
    - Idempotente: si las columnas *_original ya existen, recalcula desde ellas (nunca recargo doble).
    - No muta `df`.
    """
    raise NotImplementedError("Fase 4")
