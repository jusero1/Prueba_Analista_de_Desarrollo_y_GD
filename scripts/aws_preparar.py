"""Crea y endurece el bucket S3 del pipeline (multiplataforma, usa boto3).

Uso: python scripts/aws_preparar.py --bucket roldan-prueba-logistica-xyz [--region us-east-1] [--perfil admin-prueba]

Controles aplicados (idempotente, se puede re-ejecutar):
  1. Bloqueo total de acceso público
  2. Propiedad de objetos "BucketOwnerEnforced" (ACL deshabilitadas)
  3. Cifrado por defecto SSE-S3 con Bucket Key
  4. Versionado
  5. Política que rechaza conexiones sin TLS (aws:SecureTransport=false)
  6. Ciclo de vida: cuarentena expira a 90 días; versiones antiguas a 30
  7. Etiquetas de gobierno
y genera la política IAM de mínimo privilegio para el usuario del ETL.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

RAIZ = Path(__file__).resolve().parents[1]
PLANTILLA_IAM = RAIZ / "infra" / "aws" / "politica_iam_etl.json"


def politica_solo_tls(bucket: str) -> str:
    return json.dumps(
        {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "DenegarSinTLS",
                    "Effect": "Deny",
                    "Principal": "*",
                    "Action": "s3:*",
                    "Resource": [f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"],
                    "Condition": {"Bool": {"aws:SecureTransport": "false"}},
                }
            ],
        }
    )


def preparar(bucket: str, region: str, s3=None) -> Path:
    s3 = s3 or boto3.client("s3", region_name=region)
    try:
        s3.head_bucket(Bucket=bucket)
        print(f"El bucket {bucket} ya existe: solo se aplican controles.")
    except ClientError:
        kwargs = {"Bucket": bucket}
        if region != "us-east-1":
            kwargs["CreateBucketConfiguration"] = {"LocationConstraint": region}
        s3.create_bucket(**kwargs)
        print(f"Bucket creado: {bucket} ({region})")

    s3.put_public_access_block(
        Bucket=bucket,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    s3.put_bucket_ownership_controls(
        Bucket=bucket, OwnershipControls={"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}
    )
    s3.put_bucket_encryption(
        Bucket=bucket,
        ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}, "BucketKeyEnabled": True}]
        },
    )
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    s3.put_bucket_policy(Bucket=bucket, Policy=politica_solo_tls(bucket))
    s3.put_bucket_lifecycle_configuration(
        Bucket=bucket,
        LifecycleConfiguration={
            "Rules": [
                {
                    "ID": "expirar-cuarentena",
                    "Status": "Enabled",
                    "Filter": {"Prefix": "quarantine/"},
                    "Expiration": {"Days": 90},
                },
                {
                    "ID": "limpiar-versiones",
                    "Status": "Enabled",
                    "Filter": {"Prefix": ""},
                    "NoncurrentVersionExpiration": {"NoncurrentDays": 30},
                },
            ]
        },
    )
    s3.put_bucket_tagging(
        Bucket=bucket,
        Tagging={
            "TagSet": [
                {"Key": "proyecto", "Value": "prueba-tecnica-logistica"},
                {"Key": "clasificacion", "Value": "interna"},
                {"Key": "propietario", "Value": "sebastian-segura"},
            ]
        },
    )
    salida = PLANTILLA_IAM.with_name("politica_iam_etl.generada.json")
    salida.write_text(PLANTILLA_IAM.read_text(encoding="utf-8").replace("BUCKET_NAME", bucket), encoding="utf-8")
    print("Controles aplicados: bloqueo público, ACL off, SSE-S3, versionado, solo TLS, ciclo de vida, etiquetas.")
    print(f"Política IAM de mínimo privilegio para el usuario del ETL: {salida.relative_to(RAIZ)}")
    return salida


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--perfil", default="admin-prueba", help="perfil AWS CLI con permisos para crear el bucket")
    a = ap.parse_args()
    sesion = boto3.Session(profile_name=a.perfil, region_name=a.region)
    print("Identidad:", sesion.client("sts").get_caller_identity()["Arn"])
    preparar(a.bucket, a.region, sesion.client("s3"))


if __name__ == "__main__":
    main()
