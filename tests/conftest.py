"""Fixtures compartidas. Los tests son la especificación: no editarlos para que pasen."""

from __future__ import annotations

import copy
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from etl.config import cargar_config
from etl.extract import leer_csv
from etl.transform import transformar

RAIZ = Path(__file__).resolve().parents[1]
RUTA_CSV = RAIZ / "data" / "raw" / "operaciones_logisticas.csv"
BUCKET = "bucket-prueba"


@pytest.fixture
def config() -> dict:
    return copy.deepcopy(cargar_config(RAIZ / "config" / "pipeline.yaml"))


@pytest.fixture
def df_raw(config):
    return leer_csv(RUTA_CSV, config["entrada"]["valores_nulos"])


@pytest.fixture
def resultado(df_raw, config):
    return transformar(df_raw, config)


@pytest.fixture
def validos(resultado):
    return resultado.validos


@pytest.fixture
def regla_buenaventura(config) -> dict:
    regla = copy.deepcopy(config["reglas_negocio"]["redirecciones"][0])
    regla["activa"] = True
    return regla


@pytest.fixture
def s3():
    with mock_aws():
        cliente = boto3.client("s3", region_name="us-east-1")
        cliente.create_bucket(Bucket=BUCKET)
        yield cliente


def fila(df, id_operacion):
    sub = df[df["id_operacion"] == id_operacion]
    assert len(sub) == 1, f"se esperaba exactamente una fila {id_operacion}"
    return sub.iloc[0]
