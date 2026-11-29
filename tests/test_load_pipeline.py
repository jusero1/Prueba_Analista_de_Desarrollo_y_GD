import copy
import io

import pyarrow as pa
import pyarrow.parquet as pq
from conftest import BUCKET, RUTA_CSV

from etl.load import cargar_parquet_s3
from etl.pipeline import ejecutar

PARTICIONES = ["anio_arribo", "mes_arribo"]


def _listar(s3, prefijo):
    resp = s3.list_objects_v2(Bucket=BUCKET, Prefix=prefijo)
    return [o["Key"] for o in resp.get("Contents", [])]


def _leer(s3, llave):
    cuerpo = s3.get_object(Bucket=BUCKET, Key=llave)["Body"].read()
    return pq.read_table(io.BytesIO(cuerpo))


def test_carga_parquet_particionado(s3, validos):
    llaves = cargar_parquet_s3(validos, BUCKET, "curated/operaciones", s3_client=s3, particiones=PARTICIONES)
    assert llaves and all(k.endswith(".parquet") for k in llaves)
    assert all("anio_arribo=2026/mes_arribo=8/" in k for k in llaves)
    assert sorted(llaves) == sorted(_listar(s3, "curated/operaciones"))
    tablas = [_leer(s3, k) for k in llaves]
    assert sum(t.num_rows for t in tablas) == 5
    assert pa.types.is_decimal(tablas[0].schema.field("costo_usd").type)


def test_carga_es_idempotente(s3, validos):
    cargar_parquet_s3(validos, BUCKET, "curated/operaciones", s3_client=s3, particiones=PARTICIONES)
    primera = _listar(s3, "curated/operaciones")
    cargar_parquet_s3(validos, BUCKET, "curated/operaciones", s3_client=s3, particiones=PARTICIONES)
    assert _listar(s3, "curated/operaciones") == primera


def test_pipeline_end_to_end(s3, config):
    config["salida"]["bucket"] = BUCKET
    resumen = ejecutar(RUTA_CSV, config, s3_client=s3)
    assert (resumen["leidos"], resumen["validos"], resumen["rechazados"]) == (6, 5, 1)
    assert resumen["redirigidos"] == 0  # la regla viene desactivada por defecto
    assert resumen["llaves_cuarentena"]
    assert all(k.startswith("quarantine/operaciones") for k in resumen["llaves_cuarentena"])


def test_pipeline_con_hotfix_activo(s3, config):
    config = copy.deepcopy(config)
    config["salida"]["bucket"] = BUCKET
    config["reglas_negocio"]["redirecciones"][0]["activa"] = True
    resumen = ejecutar(RUTA_CSV, config, s3_client=s3)
    assert resumen["redirigidos"] == 2
