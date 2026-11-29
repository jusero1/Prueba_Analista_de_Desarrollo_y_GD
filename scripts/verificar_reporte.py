"""Oráculo independiente para la Fase 3: compara el texto impreso del reporte con valores
calculados directamente desde el CSV original (no desde el JRXML ni desde la base de datos).

Uso:
  python scripts/verificar_reporte.py entregables/reporte_costos_maritimos.txt
  python scripts/verificar_reporte.py <txt> --estados "ADUANA"
  python scripts/verificar_reporte.py <txt> --hotfix     # si la redirección Buenaventura->Tumaco está activa
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CSV = RAIZ / "data" / "raw" / "operaciones_logisticas.csv"
ESTADOS_VALIDOS = {"EN TRANSITO", "ADUANA", "RETRASADO", "ENTREGADO"}
DOS = Decimal("0.01")


def filas_validas(estados: set[str], hotfix: bool) -> list[dict]:
    """Filas válidas del CSV (sin cuarentena) que cumplen el filtro, con el hotfix aplicado si se pide."""
    out = []
    with CSV.open(encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            estado = fila["estado_actual"].strip().upper()
            peso, costo = Decimal(fila["peso_kg"]), Decimal(fila["costo_usd"])
            if estado not in ESTADOS_VALIDOS or peso <= 0:
                continue  # cuarentena (OP-2026-006)
            if hotfix and fila["puerto_destino"].strip().upper() == "BUENAVENTURA" and estado != "ENTREGADO":
                costo = (costo * Decimal("1.12")).quantize(DOS, ROUND_HALF_UP)
            if estado in estados:
                original = Decimal(fila["costo_usd"]).quantize(DOS)
                out.append(
                    {
                        "puerto": fila["puerto_origen"].strip().upper(),
                        "estado": estado,
                        "costo": costo.quantize(DOS),
                        "costo_original": original,
                        "peso": peso.quantize(DOS),
                    }
                )
    return out


def agregados(filas: list[dict]) -> dict:
    total = sum((f["costo"] for f in filas), Decimal(0)).quantize(DOS)
    prom = (sum((f["peso"] for f in filas), Decimal(0)) / len(filas)).quantize(DOS, ROUND_HALF_UP)
    return {"total": total, "promedio": prom}


def esperados(estados: set[str], hotfix: bool) -> dict[str, dict]:
    """Por puerto_origen: total de costo, promedio de peso y cifras con decimales permitidas."""
    filas = filas_validas(estados, hotfix)
    res: dict[str, dict] = {}
    for puerto in sorted({f["puerto"] for f in filas}):
        fp = [f for f in filas if f["puerto"] == puerto]
        permitidos = set(agregados(fp).values())
        for f in fp:
            permitidos |= {f["costo"], f["costo_original"], f["peso"]}
        for est in {f["estado"] for f in fp}:  # subtotales por estado (grupo anidado)
            permitidos |= set(agregados([f for f in fp if f["estado"] == est]).values())
        res[puerto] = {**agregados(fp), "permitidos": permitidos}
    if filas:
        res["__GLOBAL__"] = {**agregados(filas), "n": len(filas)}
    return res


def numeros(texto: str, solo_decimales: bool = False) -> set[Decimal]:
    """Extrae números aceptando 2,100.00 / 2.100,00 / 2100 / USD 2.100,00."""
    out = set()
    for tok in re.findall(r"\d[\d.,]*\d|\d", texto):
        if "," in tok and "." in tok:
            dec = "," if tok.rfind(",") > tok.rfind(".") else "."
        elif tok.count(",") == 1 and len(tok.split(",")[1]) != 3:
            dec = ","
        elif tok.count(".") == 1 and len(tok.split(".")[1]) != 3:
            dec = "."
        else:
            dec = None
        miles = {",": ".", ".": ",", None: ",."}[dec]
        limpio = tok.translate({ord(c): None for c in miles})
        if dec == ",":
            limpio = limpio.replace(",", ".")
        if solo_decimales and dec is None:
            continue
        with contextlib.suppress(Exception):
            out.add(Decimal(limpio))
    return out


def presente(valor: Decimal, encontrados: set[Decimal]) -> bool:
    # se acepta el valor con 2 decimales o redondeado a entero (si el patrón no muestra decimales)
    return valor in encontrados or valor.quantize(Decimal(1), ROUND_HALF_UP) in encontrados


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("texto", type=Path)
    ap.add_argument("--estados", default="EN TRANSITO,ADUANA")
    ap.add_argument("--hotfix", action="store_true")
    a = ap.parse_args()

    estados = {e.strip().upper() for e in a.estados.split(",") if e.strip()}
    texto = a.texto.read_text(encoding="utf-8")
    texto_may = texto.upper()
    encontrados = numeros(texto)
    esp = esperados(estados, a.hotfix)
    glob = esp.pop("__GLOBAL__", None)
    fallas = 0

    def check(ok: bool, msg: str) -> None:
        nonlocal fallas
        fallas += not ok
        print(f"  [{'OK' if ok else 'FALLA'}] {msg}")

    print(f"Filtro: {sorted(estados)} | hotfix: {a.hotfix}")
    for puerto, v in sorted(esp.items()):
        check(puerto in texto_may, f"Aparece el puerto {puerto}")
        check(presente(v["total"], encontrados), f"{puerto}: TOTAL_COSTO = {v['total']:,}")
        check(presente(v["promedio"], encontrados), f"{puerto}: promedio peso_kg = {v['promedio']:,}")
    check(
        "NULL" not in texto_may.split(),
        "No se imprime 'null' (típico de un total en encabezado sin evaluationTime=Group)",
    )

    # Cada cifra con decimales dentro del bloque de un puerto debe pertenecer a ese puerto.
    # Detecta totales acumulados (resetType=Report) o mal ubicados aunque el número exista en otro lado.
    lineas = texto.splitlines()
    posiciones = sorted(
        (i, p) for p in esp for i, ln in enumerate(lineas) if re.search(rf"\b{re.escape(p)}\b", ln.upper())
    )
    globales = {glob["total"], glob["promedio"]} if glob else set()
    for k, (ini, puerto) in enumerate(posiciones):
        fin = posiciones[k + 1][0] if k + 1 < len(posiciones) else len(lineas)
        bloque = "\n".join(lineas[ini:fin])
        extra = globales if k + 1 == len(posiciones) else set()  # el summary queda tras el último puerto
        permitidos = esp[puerto]["permitidos"] | extra
        intrusos = sorted(n for n in numeros(bloque, solo_decimales=True) if n not in permitidos)
        detalle = f" (sobran: {[str(n) for n in intrusos]})" if intrusos else ""
        check(not intrusos, f"Bloque {puerto} sin cifras ajenas{detalle}")
    if not posiciones:
        print("  [AVISO] Ningún puerto aparece en el texto; no se pudo revisar por bloques")
    if glob and not presente(glob["total"], encontrados):
        print(f"  [AVISO] No se encontró el total general {glob['total']:,} (recomendado en el summary)")

    excluidos = {f["puerto"] for f in filas_validas(ESTADOS_VALIDOS, a.hotfix)} - set(esp)
    for puerto in sorted(excluidos):
        check(puerto not in texto_may, f"{puerto} NO aparece (ninguna operación suya cumple el filtro)")
    for estado in sorted(ESTADOS_VALIDOS - estados):
        check(estado not in texto_may, f"El estado {estado} NO aparece en el reporte")

    print(f"\nResultado: {'CORRECTO' if not fallas else f'{fallas} falla(s)'}")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
