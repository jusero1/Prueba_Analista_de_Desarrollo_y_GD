"""Orquestación extract -> transform -> reglas -> load."""

from __future__ import annotations

from pathlib import Path


def ejecutar(ruta_csv: str | Path, config: dict, s3_client=None) -> dict:
    """Ejecuta el pipeline completo y devuelve un resumen:

    {"leidos": int, "validos": int, "rechazados": int, "redirigidos": int,
     "llaves_curado": list[str], "llaves_cuarentena": list[str]}

    Aplica todas las redirecciones de config["reglas_negocio"]["redirecciones"] (solo las activas
    cambian datos). Escribe válidos en salida.prefijo_curado y rechazados en salida.prefijo_cuarentena.
    """
    raise NotImplementedError("Fase 2")
