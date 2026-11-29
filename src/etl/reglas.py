"""Reglas de negocio configurables (p. ej. redirección de puertos por contingencia).

La regla es una función pura de (datos originales + configuración): el resultado no depende
de cuántas veces se ejecute ni de ejecuciones previas. Por eso es idempotente y reversible
(desactivar el feature flag devuelve los valores originales).
"""

from __future__ import annotations

import logging
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

logger = logging.getLogger(__name__)

CENTAVOS = Decimal("0.01")
COLUMNAS_AUDITORIA = ("puerto_destino_original", "costo_usd_original", "regla_aplicada")


def calcular_recargo(costo: Decimal, recargo_pct: float | str | Decimal) -> Decimal:
    """Devuelve costo * (1 + recargo_pct) redondeado a 2 decimales con ROUND_HALF_UP.

    recargo_pct se convierte vía str() para no arrastrar el error binario del float del YAML.
    """
    factor = Decimal("1") + Decimal(str(recargo_pct))
    return (costo * factor).quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def _con_columnas_auditoria(df: pd.DataFrame) -> pd.DataFrame:
    """Copia de `df` con las columnas de auditoría; si no existían, guarda los valores actuales como originales."""
    salida = df.copy()
    if "puerto_destino_original" not in salida.columns:
        salida["puerto_destino_original"] = salida["puerto_destino"]
    if "costo_usd_original" not in salida.columns:
        salida["costo_usd_original"] = salida["costo_usd"]
    if "regla_aplicada" not in salida.columns:
        salida["regla_aplicada"] = pd.Series([None] * len(salida), index=salida.index, dtype=object)
    return salida


def aplicar_redireccion(df: pd.DataFrame, regla: dict) -> pd.DataFrame:
    """Redirige operaciones de regla["puerto_original"] a regla["puerto_nuevo"] con recargo.

    - Si regla["activa"] es False, devuelve una copia sin cambios de negocio.
    - Excluye estados en regla["estados_excluidos"] (p. ej. ENTREGADO).
    - Recargo: costo_usd_original * (1 + recargo_pct), Decimal con ROUND_HALF_UP a 2 decimales.
    - Agrega columnas de auditoría: puerto_destino_original, costo_usd_original, regla_aplicada
      (nombre de la regla o nulo si no aplicó).
    - Idempotente: si las columnas *_original ya existen, recalcula desde ellas (nunca recargo doble).
    - No muta `df`.

    Las columnas de auditoría se agregan siempre (aunque la regla esté inactiva) para que el
    esquema Parquet sea estable con el flag encendido o apagado.
    """
    nombre = regla["nombre"]
    salida = _con_columnas_auditoria(df)

    # 1) Deshacer lo que esta misma regla hubiera aplicado antes (idempotencia y reversión).
    previas = salida["regla_aplicada"] == nombre
    salida.loc[previas, "puerto_destino"] = salida.loc[previas, "puerto_destino_original"]
    salida.loc[previas, "costo_usd"] = salida.loc[previas, "costo_usd_original"]
    salida.loc[previas, "regla_aplicada"] = None

    if not regla.get("activa", False):
        logger.info("Regla %s inactiva (feature flag apagado): sin cambios", nombre)
        return salida

    # 2) Aplicar siempre desde los valores originales, nunca sobre un costo ya recargado.
    excluidos = set(regla.get("estados_excluidos", []))
    aplica = (
        (salida["puerto_destino_original"] == regla["puerto_original"])
        & ~salida["estado_actual"].isin(excluidos)
        & salida["regla_aplicada"].isna()
    )
    salida.loc[aplica, "puerto_destino"] = regla["puerto_nuevo"]
    salida.loc[aplica, "costo_usd"] = pd.Series(
        [calcular_recargo(c, regla["recargo_pct"]) for c in salida.loc[aplica, "costo_usd_original"]],
        index=salida.index[aplica],
        dtype=object,
    )
    salida.loc[aplica, "regla_aplicada"] = nombre
    logger.info(
        "Regla %s: %d operaciones redirigidas %s -> %s (+%s)",
        nombre,
        int(aplica.sum()),
        regla["puerto_original"],
        regla["puerto_nuevo"],
        regla["recargo_pct"],
    )
    return salida
