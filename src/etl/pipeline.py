"""Orquestación extract -> transform -> reglas -> load."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from etl.extract import leer_csv
from etl.load import cargar_parquet_s3
from etl.reglas import aplicar_redireccion
from etl.transform import transformar

logger = logging.getLogger(__name__)


def huella_lote(ruta_csv: str | Path) -> str:
    """Identificador determinista del lote: primeros 12 caracteres del SHA-256 del archivo.

    Mismo archivo -> mismo lote -> misma llave de cuarentena (re-ejecutar no duplica); un archivo
    distinto genera otro lote, así la cuarentena conserva el historial de cada entrega.
    """
    return hashlib.sha256(Path(ruta_csv).read_bytes()).hexdigest()[:12]


def _validar_bucket(bucket: str | None) -> str:
    """Falla temprano si el bucket no se resolvió desde el entorno (p. ej. falta S3_BUCKET)."""
    if not bucket or "${" in bucket:
        raise ValueError("Bucket S3 no definido: exporta S3_BUCKET (archivo .env) o ajusta salida.bucket")
    return bucket


def ejecutar(ruta_csv: str | Path, config: dict, s3_client=None) -> dict:
    """Ejecuta el pipeline completo y devuelve un resumen:

    {"leidos": int, "validos": int, "rechazados": int, "redirigidos": int,
     "llaves_curado": list[str], "llaves_cuarentena": list[str]}

    Aplica todas las redirecciones de config["reglas_negocio"]["redirecciones"] (solo las activas
    cambian datos). Escribe válidos en salida.prefijo_curado y rechazados en salida.prefijo_cuarentena.
    """
    salida = config["salida"]
    bucket = _validar_bucket(salida.get("bucket"))
    compresion = salida.get("compresion", "snappy")
    lote = huella_lote(ruta_csv)
    logger.info("Inicio del pipeline: %s (lote %s) -> s3://%s", ruta_csv, lote, bucket)

    crudo = leer_csv(ruta_csv, config["entrada"].get("valores_nulos"))
    resultado = transformar(crudo, config)

    # Las reglas solo se aplican a válidos: la cuarentena nunca se recalcula ni se redirige.
    validos = resultado.validos
    for regla in config.get("reglas_negocio", {}).get("redirecciones", []):
        validos = aplicar_redireccion(validos, regla)
    redirigidos = int(validos["regla_aplicada"].notna().sum()) if "regla_aplicada" in validos else 0

    llaves_curado = cargar_parquet_s3(
        validos,
        bucket,
        salida["prefijo_curado"],
        s3_client=s3_client,
        particiones=salida.get("particiones"),
        compresion=compresion,
    )
    llaves_cuarentena = cargar_parquet_s3(
        resultado.rechazados,
        bucket,
        f"{salida['prefijo_cuarentena'].rstrip('/')}/lote={lote}",
        s3_client=s3_client,
        compresion=compresion,
    )

    resumen = {
        "lote": lote,
        "leidos": len(crudo),
        "validos": len(validos),
        "rechazados": len(resultado.rechazados),
        "redirigidos": redirigidos,
        "llaves_curado": llaves_curado,
        "llaves_cuarentena": llaves_cuarentena,
        "motivos_rechazo": dict(
            zip(resultado.rechazados["id_operacion"], resultado.rechazados["motivo_rechazo"], strict=True)
        ),
    }
    logger.info(
        "Fin del pipeline: %d leídos, %d válidos, %d en cuarentena, %d redirigidos",
        resumen["leidos"],
        resumen["validos"],
        resumen["rechazados"],
        resumen["redirigidos"],
    )
    return resumen
