"""Extracción: lectura del CSV crudo."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

VALORES_NULOS_POR_DEFECTO = ["NULL", "null", "", "N/A", "NA"]


def leer_csv(ruta: str | Path, valores_nulos: list[str] | None = None) -> pd.DataFrame:
    """Lee el CSV como texto (dtype=str) tratando "NULL", "" y similares como nulos reales.

    No convierte tipos: eso ocurre en transform para poder reportar errores de tipo como
    motivos de rechazo en lugar de excepciones. Un valor con espacios alrededor de un
    marcador de nulo (p. ej. " NULL ") también se considera nulo.
    """
    nulos = list(valores_nulos) if valores_nulos is not None else VALORES_NULOS_POR_DEFECTO
    df = pd.read_csv(
        ruta,
        dtype=str,
        keep_default_na=False,  # solo cuentan como nulos los marcadores configurados
        na_values=nulos,
        encoding="utf-8",
    )
    marcadores = set(nulos)
    df = df.apply(lambda col: col.mask(col.str.strip().isin(marcadores)))
    logger.info("CSV leído: %s (%d filas, %d columnas)", ruta, len(df), df.shape[1])
    return df
