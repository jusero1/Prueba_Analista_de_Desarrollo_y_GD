from decimal import Decimal

import pandas as pd
from conftest import fila

from etl.reglas import aplicar_redireccion


def test_redirige_solo_operaciones_no_entregadas(validos, regla_buenaventura):
    out = aplicar_redireccion(validos, regla_buenaventura)
    assert fila(out, "OP-2026-002")["puerto_destino"] == "TUMACO"
    assert fila(out, "OP-2026-002")["costo_usd"] == Decimal("2352.00")
    assert fila(out, "OP-2026-004")["puerto_destino"] == "TUMACO"
    assert fila(out, "OP-2026-004")["costo_usd"] == Decimal("1848.00")
    # ENTREGADO no se toca
    assert fila(out, "OP-2026-001")["puerto_destino"] == "BUENAVENTURA"
    assert fila(out, "OP-2026-001")["costo_usd"] == Decimal("1500.00")
    # otros puertos no se tocan
    assert fila(out, "OP-2026-003")["costo_usd"] == Decimal("3400.00")


def test_columnas_de_auditoria(validos, regla_buenaventura):
    out = aplicar_redireccion(validos, regla_buenaventura)
    op2 = fila(out, "OP-2026-002")
    assert op2["puerto_destino_original"] == "BUENAVENTURA"
    assert op2["costo_usd_original"] == Decimal("2100.00")
    assert op2["regla_aplicada"] == regla_buenaventura["nombre"]
    assert pd.isna(fila(out, "OP-2026-003")["regla_aplicada"])


def test_es_idempotente(validos, regla_buenaventura):
    una = aplicar_redireccion(validos, regla_buenaventura)
    dos = aplicar_redireccion(una, regla_buenaventura)
    pd.testing.assert_frame_equal(una.reset_index(drop=True), dos.reset_index(drop=True))


def test_regla_inactiva_no_cambia_datos(validos, regla_buenaventura):
    regla_buenaventura["activa"] = False
    out = aplicar_redireccion(validos, regla_buenaventura)
    assert fila(out, "OP-2026-002")["puerto_destino"] == "BUENAVENTURA"
    assert fila(out, "OP-2026-002")["costo_usd"] == Decimal("2100.00")


def test_no_muta_la_entrada(validos, regla_buenaventura):
    copia = validos.copy()
    aplicar_redireccion(validos, regla_buenaventura)
    pd.testing.assert_frame_equal(validos, copia)
