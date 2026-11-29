"""Carga a Amazon S3 en Parquet."""

from __future__ import annotations

import pandas as pd


def cargar_parquet_s3(
    df: pd.DataFrame,
    bucket: str,
    prefijo: str,
    s3_client=None,
    particiones: list[str] | None = None,
    compresion: str = "snappy",
) -> list[str]:
    """Escribe `df` como Parquet particionado estilo Hive y devuelve las llaves S3 escritas.

    - Llaves: f"{prefijo}/anio_arribo=2026/mes_arribo=8/part-0000.parquet" (nombres deterministas
      para que re-ejecutar sobrescriba en vez de duplicar).
    - costo_usd debe quedar como tipo decimal en el esquema Parquet.
    - s3_client=None -> boto3.client("s3") con credenciales del entorno (nunca en código).
    """
    raise NotImplementedError("Fase 2")
