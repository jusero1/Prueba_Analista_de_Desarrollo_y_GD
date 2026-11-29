"""Carga a Amazon S3 en Parquet."""

from __future__ import annotations

import io
import logging

import boto3
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

logger = logging.getLogger(__name__)

# Mismo tipo que NUMERIC(12,2) en PostgreSQL (Fase 1): hasta 9.999.999.999,99 USD.
TIPO_DINERO = pa.decimal128(12, 2)
NOMBRE_ARCHIVO = "part-0000.parquet"


def _a_tabla_arrow(df: pd.DataFrame) -> pa.Table:
    """Convierte a Arrow fijando un esquema estable entre ejecuciones.

    - Columnas Decimal -> decimal128(12, 2) (no float: el dinero conserva su precisión).
    - Columnas totalmente nulas -> string (evita el tipo `null`, que Athena/Glue no aceptan).
    """
    tabla = pa.Table.from_pandas(df, preserve_index=False)
    campos = []
    for campo in tabla.schema:
        if pa.types.is_decimal(campo.type):
            campos.append(pa.field(campo.name, TIPO_DINERO))
        elif pa.types.is_null(campo.type):
            campos.append(pa.field(campo.name, pa.string()))
        else:
            campos.append(campo)
    return tabla.cast(pa.schema(campos, metadata=tabla.schema.metadata))


def _serializar_parquet(df: pd.DataFrame, compresion: str) -> bytes:
    """Serializa a Parquet en memoria (determinista: mismos datos -> mismos bytes)."""
    buffer = io.BytesIO()
    pq.write_table(
        _a_tabla_arrow(df),
        buffer,
        compression=compresion,
        coerce_timestamps="ms",  # milisegundos: compatible con Athena/Glue/Spark
        allow_truncated_timestamps=True,
    )
    return buffer.getvalue()


def _grupos_por_particion(df: pd.DataFrame, particiones: list[str] | None) -> list[tuple[str, pd.DataFrame]]:
    """Devuelve [(ruta_hive, datos_sin_columnas_de_particion)] ordenado de forma determinista.

    Las columnas de partición se omiten del archivo (convención Hive): su valor vive en la
    ruta `anio_arribo=2026/mes_arribo=8/`; repetirlas en el archivo causa columnas
    duplicadas en Glue/Athena.
    """
    if not particiones:
        return [("", df)]
    grupos = []
    for valores, sub in df.groupby(particiones, sort=True):
        valores = valores if isinstance(valores, tuple) else (valores,)
        ruta = "/".join(f"{col}={val}" for col, val in zip(particiones, valores, strict=True))
        grupos.append((ruta, sub.drop(columns=particiones).reset_index(drop=True)))
    return grupos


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

    Semántica: "sobrescritura dinámica de partición". Cada ejecución reemplaza por completo las
    particiones presentes en `df` (un único archivo por partición) y no toca las demás. No se
    necesita s3:DeleteObject, lo que permite una política IAM de mínimo privilegio.
    """
    if df.empty:
        logger.info("Sin filas para %s: no se escribe nada", prefijo)
        return []
    s3 = s3_client or boto3.client("s3")
    base = prefijo.rstrip("/")
    llaves: list[str] = []
    for ruta, sub in _grupos_por_particion(df, particiones):
        llave = "/".join(p for p in (base, ruta, NOMBRE_ARCHIVO) if p)
        cuerpo = _serializar_parquet(sub, compresion)
        s3.put_object(Bucket=bucket, Key=llave, Body=cuerpo, ContentType="application/vnd.apache.parquet")
        logger.info("Escrito s3://%s/%s (%d filas, %d bytes)", bucket, llave, len(sub), len(cuerpo))
        llaves.append(llave)
    return llaves
