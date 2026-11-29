"""Ejecutor de tareas multiplataforma (Windows, macOS, Linux). Reemplaza al Makefile.

Uso:  python tareas.py <tarea> [<tarea> ...] [opciones]
      python tareas.py --lista

Ejemplos:
  python tareas.py setup
  python tareas.py test lint
  python tareas.py db-up db-ddl db-acid
  python tareas.py jrxml reporte-pdf --estados "ADUANA"
  python tareas.py aws-preparar --bucket roldan-prueba-logistica-xyz
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ES_WINDOWS = platform.system() == "Windows"
VENV_PY = RAIZ / ".venv" / ("Scripts/python.exe" if ES_WINDOWS else "bin/python")
JRXML_REPORTE = "reports/costos_operacion_maritima.jrxml"
PDF_REPORTE = "entregables/reporte_costos_maritimos.pdf"
ENTREGABLE = "Prueba_Tecnica_Sebastian_Segura"
IMG_MAVEN = "maven:3.9-eclipse-temurin-17"
ZONA_HORARIA = os.environ.get("TZ_REPORTE", "America/Bogota")  # zona de Roldán Logistics


# ----------------------------------------------------------------- utilidades
def run(
    cmd: list[str], env: dict | None = None, cwd: Path = RAIZ, check: bool = True, secretos: tuple[str, ...] = ()
) -> int:
    """Ejecuta un comando mostrándolo antes; los valores de `secretos` se imprimen como ***."""
    visible = " ".join(cmd)
    for secreto in filter(None, secretos):
        visible = visible.replace(secreto, "***")
    print(f"\n$ {visible}", flush=True)
    r = subprocess.run(cmd, cwd=cwd, env={**os.environ, **(env or {})})
    if check and r.returncode != 0:
        sys.exit(f"La tarea falló (código {r.returncode}).")
    return r.returncode


def py() -> str:
    if not VENV_PY.exists():
        sys.exit("No existe .venv: ejecuta primero  python tareas.py setup")
    return str(VENV_PY)


def leer_env() -> dict[str, str]:
    """Lee .env (KEY=VALOR) sin imprimir valores."""
    ruta = RAIZ / ".env"
    if not ruta.exists():
        sys.exit("Falta .env: copia .env.example a .env y complétalo (nunca lo subas al repo).")
    env = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            k, v = linea.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def docker_usuario() -> list[str]:
    # En Linux/macOS evita archivos creados como root; Docker Desktop en Windows no lo necesita.
    return [] if ES_WINDOWS else ["-u", f"{os.getuid()}:{os.getgid()}"]


def maven(args: list[str], usa_db: bool = False, secretos: tuple[str, ...] = ()) -> int:
    """Ejecuta Maven local si existe; si no, en un contenedor (no hay que instalar Java ni Maven)."""
    proyecto = RAIZ / "scripts" / "validar_jrxml"
    mvn = shutil.which("mvn")
    if mvn:
        return run([mvn, "-q", "-B", *args], cwd=proyecto, check=False, secretos=secretos)
    print("Maven no instalado: se usa Docker (" + IMG_MAVEN + ")")
    extra = ["--add-host=host.docker.internal:host-gateway"] if usa_db else []
    # Sin TZ el contenedor usa UTC y la "Fecha de generación" del PDF saldría 5 h adelantada.
    return run(
        [
            "docker", "run", "--rm", *extra, "-e", f"TZ={ZONA_HORARIA}",
            "-v", f"{RAIZ}:/work", "-v", "roldan-m2:/root/.m2",
            "-w", "/work/scripts/validar_jrxml", IMG_MAVEN, "mvn", "-q", "-B", *args,
        ],
        check=False,
        secretos=secretos,
    )  # fmt: skip


def ruta_java(rel: str) -> str:
    """Ruta de un archivo vista desde Maven (local o contenedor)."""
    return str(RAIZ / rel) if shutil.which("mvn") else f"/work/{rel}"


# ----------------------------------------------------------------- tareas
def t_setup(a):
    run([sys.executable, "-m", "venv", ".venv"])
    run([py(), "-m", "pip", "install", "-U", "pip"])
    run([py(), "-m", "pip", "install", "-e", ".[dev]"])
    run([py(), "-m", "pre_commit", "install"], check=False)
    if not (RAIZ / ".env").exists():
        shutil.copy(RAIZ / ".env.example", RAIZ / ".env")
        print("Se creó .env desde .env.example: complétalo.")


def t_test(a):
    run([py(), "-m", "pytest", "-q"])


def t_lint(a):
    run([py(), "-m", "ruff", "check", "src", "tests", "scripts", "tareas.py"])
    run([py(), "-m", "ruff", "format", "--check", "src", "tests", "scripts", "tareas.py"])


def t_seguridad(a):
    """Secretos en el historial git (gitleaks) + vulnerabilidades de dependencias (pip-audit)."""
    run(["docker", "run", "--rm", "-v", f"{RAIZ}:/repo", "zricethezav/gitleaks:latest",
         "detect", "--source=/repo", "--redact", "-v"])  # fmt: skip
    run([py(), "-m", "pip_audit", "--skip-editable"])


def t_etl_local(a):
    # --hotfix activa en memoria la redirección Buenaventura->Tumaco (config/pipeline.yaml no cambia).
    extra = ["--hotfix"] if a.hotfix else []
    run([py(), "-m", "etl", "--local", *extra], env={"PYTHONPATH": str(RAIZ / "src")})


def t_etl_aws(a):
    env = leer_env()
    print(f"Destino: s3://{env.get('S3_BUCKET', '?')} con perfil {env.get('AWS_PROFILE', '?')}")
    # Hotfix v1.0.1: producción activa la redirección con --hotfix (el YAML versionado la deja apagada).
    extra = ["--hotfix"] if a.hotfix else []
    run([py(), "-m", "etl", *extra], env={**env, "PYTHONPATH": str(RAIZ / "src")})


def t_aws_preparar(a):
    if not a.bucket:
        sys.exit("Indica --bucket <nombre-unico>")
    run([py(), "scripts/aws_preparar.py", "--bucket", a.bucket, "--region", a.region, "--perfil", a.perfil])


def t_aws_verificar(a):
    env = leer_env()
    run([py(), "scripts/aws_verificar.py", env["S3_BUCKET"]], env=env)


def t_db_up(a):
    run(["docker", "compose", "up", "-d", "postgres"])
    for _ in range(30):
        ok = subprocess.run(
            ["docker", "compose", "exec", "-T", "postgres", "pg_isready", "-U", "logistica"],
            cwd=RAIZ, capture_output=True,
        ).returncode == 0  # fmt: skip
        if ok:
            print("PostgreSQL listo en 127.0.0.1:5432")
            return
        time.sleep(1)
    sys.exit("PostgreSQL no respondió a tiempo")


def t_db_down(a):
    run(["docker", "compose", "down"])


def _psql(*archivos: str):
    cmd = ["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "logistica", "-d", "logistica",
           "-v", "ON_ERROR_STOP=1"]  # fmt: skip
    for f in archivos:
        cmd += ["-f", f"/sql/{f}"]
    run(cmd)


def t_db_ddl(a):
    _psql(*sorted(p.name for p in (RAIZ / "sql").glob("0[1-2]_*.sql")))


def t_db_acid(a):
    _psql("03_demo_acid.sql")


def t_db_sql(a):
    """Ejecuta un archivo concreto de sql/:  python tareas.py db-sql --archivo 05_vista_reporte.sql"""
    _psql(a.archivo)


def t_jrxml(a):
    archivos = sorted(str(p.relative_to(RAIZ)).replace("\\", "/") for p in (RAIZ / "reports").glob("*.jrxml"))
    if not archivos:
        sys.exit("No hay reports/*.jrxml")
    rutas = " ".join(f"'{ruta_java(f)}'" for f in archivos)
    if maven(["compile", "exec:java", f"-Dexec.args={rutas}"]) != 0:
        sys.exit("El JRXML tiene FALLAS: revisa la lista anterior.")


def t_reporte_pdf(a):
    env = leer_env()
    clave = env.get("POSTGRES_PASSWORD", "")
    host = "localhost" if shutil.which("mvn") else "host.docker.internal"
    url = f"jdbc:postgresql://{host}:5432/logistica"
    args = f"'{ruta_java(JRXML_REPORTE)}' '{ruta_java(PDF_REPORTE)}' {url} logistica '{clave}' '{a.estados}'"
    # GenerarPdf (juez protegido) recibe la clave como argumento: se oculta al imprimir el comando.
    comando = ["compile", "exec:java", "-Dexec.mainClass=validador.GenerarPdf", f"-Dexec.args={args}"]
    if maven(comando, usa_db=True, secretos=(clave,)):
        sys.exit("No se pudo generar el PDF")
    t_verificar_reporte(a)


def t_verificar_reporte(a):
    cmd = [sys.executable, "scripts/verificar_reporte.py", PDF_REPORTE.replace(".pdf", ".txt"), "--estados", a.estados]
    if a.hotfix:
        cmd.append("--hotfix")
    if run(cmd, check=False):
        sys.exit("El reporte NO coincide con los valores esperados calculados desde el CSV.")


def t_diagramas(a):
    """Renderiza los bloques Mermaid del entregable a PNG (Docker)."""
    run(["docker", "run", "--rm", *docker_usuario(), "-v", f"{RAIZ}:/data", "minlag/mermaid-cli",
         "-i", f"/data/entregables/{ENTREGABLE}.md",
         "-o", "/data/entregables/entregable_render.md", "-e", "png", "-s", "3"])  # fmt: skip


def t_entregable_pdf(a):
    run([py(), "scripts/consolidar_entregable.py"])  # fase1..4.md -> entregables/<ENTREGABLE>.md
    t_diagramas(a)
    run([py(), "scripts/consolidar_entregable.py", "--titular"])  # pie de figura = título de su sección
    run(["docker", "run", "--rm", *docker_usuario(), "-v", f"{RAIZ}:/data", "-w", "/data/entregables",
         "pandoc/extra", "entregable_render.md", "-o", f"{ENTREGABLE}.pdf",
         "--template", "eisvogel", "--toc", "--number-sections", "--listings",
         "-V", "lang=es", "-V", "colorlinks=true"])  # fmt: skip


TAREAS = {
    "setup": t_setup,
    "test": t_test,
    "lint": t_lint,
    "seguridad": t_seguridad,
    "etl-local": t_etl_local,
    "etl-aws": t_etl_aws,
    "aws-preparar": t_aws_preparar,
    "aws-verificar": t_aws_verificar,
    "db-up": t_db_up,
    "db-down": t_db_down,
    "db-ddl": t_db_ddl,
    "db-acid": t_db_acid,
    "db-sql": t_db_sql,
    "jrxml": t_jrxml,
    "reporte-pdf": t_reporte_pdf,
    "verificar-reporte": t_verificar_reporte,
    "diagramas": t_diagramas,
    "entregable-pdf": t_entregable_pdf,
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tareas", nargs="*")
    ap.add_argument("--lista", action="store_true", help="lista las tareas disponibles")
    ap.add_argument("--bucket")
    ap.add_argument("--region", default="us-east-1")
    ap.add_argument("--perfil", default="admin-prueba")
    ap.add_argument("--estados", default="EN TRANSITO,ADUANA", help="filtro del reporte, separado por comas")
    ap.add_argument("--hotfix", action="store_true", help="redirección Buenaventura->Tumaco activa")
    ap.add_argument("--archivo", help="archivo de sql/ para db-sql")
    a = ap.parse_args()
    if a.lista or not a.tareas:
        for nombre, f in TAREAS.items():
            print(f"  {nombre:<18} {(f.__doc__ or '').strip().splitlines()[0] if f.__doc__ else ''}")
        return
    for t in a.tareas:
        if t not in TAREAS:
            sys.exit(f"Tarea desconocida: {t}. Usa --lista")
        TAREAS[t](a)


if __name__ == "__main__":
    main()
