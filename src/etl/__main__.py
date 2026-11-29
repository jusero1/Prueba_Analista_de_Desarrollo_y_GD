"""CLI: python -m etl [--local] [--hotfix] [--config config/pipeline.yaml]

--local ejecuta contra un S3 simulado en memoria (moto): útil para la demo sin cuenta AWS.
        Ejecuta el pipeline dos veces y verifica idempotencia (mismas llaves, mismos ETags).
--hotfix activa en memoria las redirecciones configuradas (no modifica el YAML).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from etl.config import cargar_config
from etl.pipeline import ejecutar

logger = logging.getLogger("etl")


def _inventario(cliente, bucket: str) -> dict[str, str]:
    """{llave: ETag} de todo el bucket (para comparar ejecuciones)."""
    resp = cliente.list_objects_v2(Bucket=bucket)
    return {o["Key"]: o["ETag"] for o in resp.get("Contents", [])}


def _ejecutar_local(ruta: str, config: dict) -> dict:
    """Ejecuta dos veces contra moto y deja constancia de la idempotencia en el log."""
    import boto3
    from moto import mock_aws

    with mock_aws():
        cliente = boto3.client("s3", region_name="us-east-1")
        config["salida"]["bucket"] = "bucket-demo-local"
        cliente.create_bucket(Bucket="bucket-demo-local")
        resumen = ejecutar(ruta, config, s3_client=cliente)
        primera = _inventario(cliente, "bucket-demo-local")
        logger.info("Prueba de idempotencia: segunda ejecución con los mismos datos")
        ejecutar(ruta, config, s3_client=cliente)
        segunda = _inventario(cliente, "bucket-demo-local")
        idempotente = primera == segunda
        logger.info(
            "Idempotencia: %d objetos tras la 1.a ejecución, %d tras la 2.a, ETags iguales=%s",
            len(primera),
            len(segunda),
            idempotente,
        )
        resumen["idempotencia"] = {
            "objetos_ejecucion_1": len(primera),
            "objetos_ejecucion_2": len(segunda),
            "mismas_llaves_y_etags": idempotente,
        }
    return resumen


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline ETL logístico -> S3 Parquet")
    parser.add_argument("--config", default="config/pipeline.yaml")
    parser.add_argument("--local", action="store_true", help="usar S3 simulado (moto)")
    parser.add_argument("--hotfix", action="store_true", help="activar las redirecciones configuradas")
    args = parser.parse_args()
    for flujo in (sys.stdout, sys.stderr):  # consolas Windows (cp1252) y acentos del log
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    config = cargar_config(args.config)
    if args.hotfix:
        for regla in config.get("reglas_negocio", {}).get("redirecciones", []):
            regla["activa"] = True
    ruta = config["entrada"]["ruta_csv"]
    resumen = _ejecutar_local(ruta, config) if args.local else ejecutar(ruta, config)
    print(json.dumps(resumen, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
