"""Carga de configuración YAML con expansión de variables de entorno (${VAR})."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)


def _expandir(valor: Any) -> Any:
    """Expande ${VAR} recursivamente en cadenas de dicts y listas (función pura salvo os.environ)."""
    if isinstance(valor, str):
        return os.path.expandvars(valor)
    if isinstance(valor, dict):
        return {clave: _expandir(v) for clave, v in valor.items()}
    if isinstance(valor, list):
        return [_expandir(v) for v in valor]
    return valor


def cargar_config(ruta: str | Path) -> dict:
    """Lee config/pipeline.yaml y expande ${VAR} con os.environ (si no existe, se deja literal).

    Los secretos y nombres de recursos (p. ej. S3_BUCKET) nunca se escriben en el YAML:
    llegan por variables de entorno (.env no versionado o el entorno de CI).
    """
    ruta = Path(ruta)
    with ruta.open(encoding="utf-8") as archivo:
        crudo = yaml.safe_load(archivo) or {}
    if not isinstance(crudo, dict):
        raise ValueError(f"La configuración {ruta} debe ser un mapa YAML en la raíz")
    logger.info("Configuración cargada desde %s", ruta)
    return _expandir(crudo)
