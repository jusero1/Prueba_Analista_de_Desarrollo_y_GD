"""Verifica la carga en S3: lista objetos del pipeline y relee los Parquet (evidencia para la entrega).

Uso: python scripts/aws_verificar.py <bucket>   (usa AWS_PROFILE / AWS_REGION del entorno)
"""

from __future__ import annotations

import io
import sys

import boto3
import pyarrow.parquet as pq

PREFIJOS = ("curated/operaciones", "quarantine/operaciones")


def verificar(bucket: str, s3=None) -> dict[str, int]:
    s3 = s3 or boto3.client("s3")
    filas: dict[str, int] = {}
    for prefijo in PREFIJOS:
        resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefijo)
        total = 0
        for obj in resp.get("Contents", []):
            cuerpo = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read()
            tabla = pq.read_table(io.BytesIO(cuerpo))
            total += tabla.num_rows
            print(f"s3://{bucket}/{obj['Key']}  {obj['Size']:>7} bytes  {tabla.num_rows} filas")
        filas[prefijo] = total
        print(f"  -> {prefijo}: {total} filas\n")
    return filas


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python scripts/aws_verificar.py <bucket>")
    verificar(sys.argv[1])
