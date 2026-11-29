"""Transformación y validación de calidad de datos."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class ResultadoTransformacion:
    validos: pd.DataFrame  # registros limpios, tipados, con anio_arribo y mes_arribo
    rechazados: pd.DataFrame  # registros originales + columna motivo_rechazo ("; " separa motivos)


def transformar(df: pd.DataFrame, config: dict) -> ResultadoTransformacion:
    """Limpia, tipa y valida. No muta `df`.

    Debe:
    - trim + MAYÚSCULAS en config["limpieza"]["columnas_texto_mayusculas"]
    - tipar: fecha_arribo -> datetime64, peso_kg -> float, costo_usd -> Decimal(2 decimales)
    - validar obligatorios, rangos (config["validacion"]["rangos"]), estados válidos,
      patrón de contenedor, email y duplicados de id_operacion (se conserva el primero)
    - acumular TODOS los motivos por fila, nombrando la columna afectada (p. ej. "peso_kg fuera de rango")
    - agregar anio_arribo y mes_arribo (int) para particionar
    """
    raise NotImplementedError("Fase 2")
