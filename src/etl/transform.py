"""Transformación y validación de calidad de datos.

Todas las funciones son puras: reciben un DataFrame y la configuración, y devuelven objetos
nuevos sin mutar la entrada. Las reglas (columnas, rangos, estados, patrones) viven en
config/pipeline.yaml, no en el código.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import pandas as pd

logger = logging.getLogger(__name__)

CENTAVOS = Decimal("0.01")
SEPARADOR_MOTIVOS = "; "


@dataclass
class ResultadoTransformacion:
    validos: pd.DataFrame  # registros limpios, tipados, con anio_arribo y mes_arribo
    rechazados: pd.DataFrame  # registros originales + columna motivo_rechazo ("; " separa motivos)


def a_dinero(valor: object) -> Decimal | None:
    """Convierte texto a Decimal con 2 decimales (ROUND_HALF_UP). Devuelve None si no es válido.

    Nunca pasa por float: Decimal("2100.00") se construye desde el texto original.
    """
    if valor is None or (isinstance(valor, float) and pd.isna(valor)) or valor is pd.NA:
        return None
    try:
        numero = Decimal(str(valor).strip())
    except InvalidOperation:
        return None
    if not numero.is_finite():
        return None
    return numero.quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def _limpiar_texto(df: pd.DataFrame, columnas_mayusculas: list[str]) -> pd.DataFrame:
    """Aplica trim a todas las columnas de texto y MAYÚSCULAS a las columnas configuradas.

    Los identificadores (id_operacion, id_transportista, contenedor_num) solo reciben trim.
    """
    salida = df.copy()
    for columna in salida.columns:
        if pd.api.types.is_string_dtype(salida[columna]) or salida[columna].dtype == object:
            salida[columna] = salida[columna].str.strip()
    for columna in columnas_mayusculas:
        if columna in salida.columns:
            salida[columna] = salida[columna].str.upper()
    return salida


def _tipar(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte fecha_arribo a datetime64, peso_kg a float y costo_usd a Decimal(2).

    Los valores imposibles de convertir quedan nulos; la validación los detecta comparando
    con el texto original y los reporta como "formato inválido".
    """
    salida = df.copy()
    salida["fecha_arribo"] = pd.to_datetime(salida["fecha_arribo"], format="%Y-%m-%d", errors="coerce")
    salida["peso_kg"] = pd.to_numeric(salida["peso_kg"], errors="coerce").astype("float64")
    salida["costo_usd"] = pd.Series([a_dinero(v) for v in salida["costo_usd"]], index=salida.index, dtype=object)
    return salida


def _fuera_de_rango(valor: object, regla: dict) -> bool:
    """Indica si `valor` viola la regla {min, min_inclusivo, max, max_inclusivo} (compara en Decimal)."""
    numero = Decimal(str(valor))
    if "min" in regla:
        minimo = Decimal(str(regla["min"]))
        inclusivo = regla.get("min_inclusivo", True)
        if numero < minimo or (not inclusivo and numero == minimo):
            return True
    if "max" in regla:
        maximo = Decimal(str(regla["max"]))
        inclusivo = regla.get("max_inclusivo", True)
        if numero > maximo or (not inclusivo and numero == maximo):
            return True
    return False


def _describir_rango(regla: dict) -> str:
    """Texto legible del rango permitido, p. ej. "> 0 y <= 32500"."""
    partes = []
    if "min" in regla:
        partes.append(f"{'>=' if regla.get('min_inclusivo', True) else '>'} {regla['min']}")
    if "max" in regla:
        partes.append(f"{'<=' if regla.get('max_inclusivo', True) else '<'} {regla['max']}")
    return " y ".join(partes)


def _motivos_por_fila(original: pd.DataFrame, tipado: pd.DataFrame, config: dict) -> list[list[str]]:
    """Evalúa todas las reglas de calidad y devuelve la lista de motivos de cada fila (vacía = válida)."""
    validacion = config["validacion"]
    obligatorias = config["limpieza"]["columnas_obligatorias"]
    rangos = validacion.get("rangos", {})
    estados_validos = set(validacion.get("estados_validos", []))
    patron_contenedor = re.compile(validacion["patron_contenedor"]) if validacion.get("patron_contenedor") else None
    patron_email = re.compile(validacion["patron_email"]) if validacion.get("patron_email") else None

    motivos: list[list[str]] = [[] for _ in range(len(tipado))]
    duplicados = tipado["id_operacion"].notna() & tipado["id_operacion"].duplicated(keep="first")

    for i, (idx, fila) in enumerate(tipado.iterrows()):
        texto = original.loc[idx]
        for columna in obligatorias:
            if pd.isna(texto[columna]):
                motivos[i].append(f"{columna} obligatorio nulo")
            elif columna in ("fecha_arribo", "peso_kg", "costo_usd") and pd.isna(fila[columna]):
                motivos[i].append(f"{columna} con formato inválido ({texto[columna]!r})")
        for columna, regla in rangos.items():
            valor = fila[columna]
            if not pd.isna(valor) and _fuera_de_rango(valor, regla):
                motivos[i].append(f"{columna} fuera de rango ({valor}; permitido {_describir_rango(regla)})")
        estado = fila["estado_actual"]
        if estados_validos and not pd.isna(estado) and estado not in estados_validos:
            motivos[i].append(f"estado_actual no válido ({estado!r})")
        contenedor = fila["contenedor_num"]
        if patron_contenedor and not pd.isna(contenedor) and not patron_contenedor.fullmatch(contenedor):
            motivos[i].append(f"contenedor_num no cumple ISO 6346 ({contenedor!r})")
        contacto = fila["contacto_transportista"]
        if patron_email and not pd.isna(contacto) and not patron_email.fullmatch(contacto):
            motivos[i].append(f"contacto_transportista no es un email válido ({contacto!r})")
        if duplicados.loc[idx]:
            motivos[i].append("id_operacion duplicado (se conserva la primera ocurrencia)")
    return motivos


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
    original = df.reset_index(drop=True).copy()
    limpio = _limpiar_texto(original, config["limpieza"]["columnas_texto_mayusculas"])
    tipado = _tipar(limpio)
    motivos = _motivos_por_fila(original, tipado, config)
    es_valido = pd.Series([not m for m in motivos], index=tipado.index)

    validos = tipado[es_valido].copy()
    validos["anio_arribo"] = validos["fecha_arribo"].dt.year.astype("int64")
    validos["mes_arribo"] = validos["fecha_arribo"].dt.month.astype("int64")
    validos = validos.reset_index(drop=True)

    # La cuarentena guarda el registro tal como llegó (trazabilidad y reproceso) + el porqué.
    rechazados = original[~es_valido].copy()
    rechazados["motivo_rechazo"] = [SEPARADOR_MOTIVOS.join(m) for m in motivos if m]
    rechazados = rechazados.reset_index(drop=True)

    logger.info("Transformación: %d válidos, %d a cuarentena", len(validos), len(rechazados))
    for _, fila in rechazados.iterrows():
        logger.warning("Cuarentena %s: %s", fila["id_operacion"], fila["motivo_rechazo"])
    return ResultadoTransformacion(validos=validos, rechazados=rechazados)
