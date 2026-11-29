from decimal import Decimal

import pandas as pd
from conftest import fila

from etl.transform import transformar


def test_lee_todos_los_registros(df_raw):
    assert len(df_raw) == 6
    assert df_raw.shape[1] == 14


def test_null_en_texto_se_trata_como_nulo(df_raw):
    assert pd.isna(fila(df_raw, "OP-2026-006")["contacto_transportista"])


def test_separa_validos_y_rechazados(resultado):
    assert len(resultado.validos) == 5
    assert resultado.rechazados["id_operacion"].tolist() == ["OP-2026-006"]


def test_rechazo_acumula_motivos_con_columna(resultado):
    motivo = fila(resultado.rechazados, "OP-2026-006")["motivo_rechazo"]
    assert "peso_kg" in motivo
    assert "estado_actual" in motivo


def test_texto_estandarizado_a_mayusculas(validos):
    assert set(validos["estado_actual"]) == {"ENTREGADO", "EN TRANSITO", "ADUANA", "RETRASADO"}
    assert set(validos["puerto_destino"]) == {"BUENAVENTURA", "CARTAGENA"}
    assert fila(validos, "OP-2026-001")["nombre_transportista"] == "LOGISTICA DEL PACIFICO S.A."


def test_ids_no_se_alteran(validos):
    assert fila(validos, "OP-2026-002")["id_transportista"] == "TR-02"


def test_tipos(validos):
    assert pd.api.types.is_datetime64_any_dtype(validos["fecha_arribo"])
    assert pd.api.types.is_float_dtype(validos["peso_kg"])
    costo = fila(validos, "OP-2026-001")["costo_usd"]
    assert isinstance(costo, Decimal) and costo == Decimal("1500.00")


def test_columnas_de_particion(validos):
    assert set(validos["anio_arribo"]) == {2026}
    assert set(validos["mes_arribo"]) == {8}


def test_ids_unicos(validos):
    assert validos["id_operacion"].is_unique


def test_duplicados_van_a_cuarentena(df_raw, config):
    con_duplicado = pd.concat([df_raw, df_raw.iloc[[1]]], ignore_index=True)
    res = transformar(con_duplicado, config)
    assert len(res.validos) == 5
    motivos = res.rechazados.loc[res.rechazados["id_operacion"] == "OP-2026-002", "motivo_rechazo"]
    assert len(motivos) == 1 and "duplicad" in motivos.iloc[0]


def test_no_muta_la_entrada(df_raw, config):
    copia = df_raw.copy()
    transformar(df_raw, config)
    pd.testing.assert_frame_equal(df_raw, copia)
