"""CLI: python -m etl [--local] [--config config/pipeline.yaml]

--local ejecuta contra un S3 simulado en memoria (moto): útil para la demo sin cuenta AWS.
"""

from __future__ import annotations

import argparse
import json
import logging

from etl.config import cargar_config
from etl.pipeline import ejecutar


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline ETL logístico -> S3 Parquet")
    parser.add_argument("--config", default="config/pipeline.yaml")
    parser.add_argument("--local", action="store_true", help="usar S3 simulado (moto)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    config = cargar_config(args.config)
    ruta = config["entrada"]["ruta_csv"]
    if args.local:
        import boto3
        from moto import mock_aws

        with mock_aws():
            cliente = boto3.client("s3", region_name="us-east-1")
            config["salida"]["bucket"] = "bucket-demo-local"
            cliente.create_bucket(Bucket="bucket-demo-local")
            resumen = ejecutar(ruta, config, s3_client=cliente)
    else:
        resumen = ejecutar(ruta, config)
    print(json.dumps(resumen, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
