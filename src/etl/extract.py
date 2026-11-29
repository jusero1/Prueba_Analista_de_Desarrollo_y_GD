"""Extracción: lectura del CSV crudo."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def leer_csv(ruta: str | Path, valores_nulos: list[str] | None = None) -> pd.DataFrame:
    """Lee el CSV como texto (dtype=str) tratando "NULL", "" y similares como nulos reales.

    No convierte tipos: eso ocurre en transform para poder reportar errores de tipo como
    motivos de rechazo en lugar de excepciones.
    """
    raise NotImplementedError("Fase 2")
