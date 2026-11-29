"""Carga de configuración YAML con expansión de variables de entorno (${VAR})."""

from __future__ import annotations

from pathlib import Path


def cargar_config(ruta: str | Path) -> dict:
    """Lee config/pipeline.yaml y expande ${VAR} con os.environ (si no existe, se deja literal)."""
    raise NotImplementedError("Fase 2: implementar con PyYAML + os.path.expandvars")
