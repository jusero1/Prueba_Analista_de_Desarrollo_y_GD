# ruff: noqa: E501  (el archivo incluye tablas Markdown: partir sus filas rompería la tabla)
"""Consolida docs/entrega/fase1..4.md en entregables/Prueba_Tecnica_Sebastian_Segura.md (fuente del PDF).

Uso:  python scripts/consolidar_entregable.py   (luego: python tareas.py entregable-pdf)

- Quita de cada fase la sección "Preguntas probables del evaluador" (son material de preparación).
- Convierte enlaces relativos del repo en texto (en un PDF no son navegables).
- Dentro de bloques de código sustituye símbolos Unicode que `listings` + pdflatex no sabe dibujar;
  en el texto normal se resuelven con DeclareUnicodeCharacter (front matter). El código en línea también
  pasa por listings (`\\lstinline`), así que recibe las mismas sustituciones.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ENTREGA = RAIZ / "docs" / "entrega"
SALIDA = RAIZ / "entregables" / "Prueba_Tecnica_Sebastian_Segura.md"

FRONT_MATTER = r"""---
title: "Prueba Técnica Avanzada"
subtitle: "Analista de Desarrollo y Gobierno de Datos — Roldán Logistics"
author: "Juan Sebastián Segura"
date: "29 de noviembre de 2026"
lang: es
titlepage: true
titlepage-rule-color: "1F3864"
toc-own-page: true
listings-break-lines: true
table-use-row-colors: false
papersize: a4
geometry: "margin=2.2cm"
include-before:
  - \lstset{basicstyle=\footnotesize\ttfamily}
header-includes:
  - \usepackage{etoolbox}
  - \AtBeginEnvironment{longtable}{\footnotesize}
  - \DeclareUnicodeCharacter{2192}{\ensuremath{\rightarrow}}
  - \DeclareUnicodeCharacter{2194}{\ensuremath{\leftrightarrow}}
  - \DeclareUnicodeCharacter{2260}{\ensuremath{\neq}}
  - \DeclareUnicodeCharacter{2265}{\ensuremath{\geq}}
  - \DeclareUnicodeCharacter{2264}{\ensuremath{\leq}}
  - \DeclareUnicodeCharacter{2208}{\ensuremath{\in}}
  - \DeclareUnicodeCharacter{2248}{\ensuremath{\approx}}
---
"""

# Sustituciones solo dentro de bloques de código (listings no soporta estos caracteres con pdflatex).
EN_CODIGO = {
    "→": "->",
    "↔": "<->",
    "≠": "!=",
    "≥": ">=",
    "≤": "<=",
    "∈": "in",
    "≈": "~",
    "…": "...",
    "×": "x",
    "·": "-",
    "—": "--",
    "–": "-",
    "✅": "OK",
    "¤": "$",
}
# En texto normal, el emoji no existe en las fuentes de LaTeX.
EN_TEXTO = {"✅": "Sí"}

ENLACE_RELATIVO = re.compile(r"\[([^\]]+)\]\((?!https?://|#)([^)]+)\)")


def limpiar_fase(texto: str) -> str:
    texto = texto.split("\n## Preguntas probables del evaluador", 1)[0].rstrip() + "\n"
    texto = re.sub(r"^\*\*Autor:\*\*.*\n", "", texto, flags=re.MULTILINE)
    # pandoc --number-sections ya numera: "## 1. Fuente" quedaría "3.1 1. Fuente".
    texto = re.sub(r"^(#{2,4}) \d+(?:\.\d+)*\.? ", r"\1 ", texto, flags=re.MULTILINE)
    return ENLACE_RELATIVO.sub(r"\1", texto)


def _reemplazar(texto: str, tabla: dict[str, str]) -> str:
    for viejo, nuevo in tabla.items():
        texto = texto.replace(viejo, nuevo)
    return texto


def sanear_unicode(texto: str) -> str:
    partes = re.split(r"(^```.*?^```)", texto, flags=re.MULTILINE | re.DOTALL)
    salida = []
    for parte in partes:
        if parte.startswith("```mermaid"):
            salida.append(parte)
        elif parte.startswith("```"):
            salida.append(_reemplazar(parte, EN_CODIGO))
        else:
            parte = re.sub(r"`[^`\n]+`", lambda m: _reemplazar(m.group(0), EN_CODIGO), parte)
            salida.append(_reemplazar(parte, EN_TEXTO))
    return "".join(salida)


def seccion_readme(titulo: str) -> str:
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    bloque = readme.split(f"\n## {titulo}", 1)[1]
    return bloque.split("\n## ", 1)[0].split("\n", 1)[1].strip()


RESUMEN = """# Resumen ejecutivo

Se construyó una solución completa y ejecutable para el flujo de operaciones logísticas de Roldán, desde el
CSV de origen hasta el reporte gerencial, con gobierno de datos en cada paso.

- **Modelo de datos (Fase 1).** Modelo relacional en 3NF con catálogos e `historial_estado` para trazabilidad,
  implementado en PostgreSQL 16 con restricciones (PK, FK, CHECK, `NUMERIC(12,2)`) que impiden por sí mismas
  el ingreso del registro inválido OP-2026-006. La demostración ACID se ejecutó de verdad: confirmación,
  reversión por fallo en el segundo paso y una segunda sesión concurrente que evidencia el bloqueo y MVCC.
  Talend Open Studio está retirado desde el 31-ene-2024, por lo que se recomienda migrar a Python con un
  orquestador.
- **Pipeline (Fase 2).** ETL modular en Python (pandas, `Decimal` con `ROUND_HALF_UP`) que limpia,
  estandariza, valida y separa en cuarentena con motivos acumulados: de 6 registros, 5 válidos y 1 en
  cuarentena. Carga Parquet (Snappy, particionado Hive, `decimal(12,2)`) en Amazon S3 **real**, idempotente
  (dos ejecuciones dejan 2 objetos con el mismo ETag) y con un usuario IAM de mínimo privilegio que no puede
  borrar. 20 pruebas automatizadas en verde. La optimización SQL se midió con 1 M de filas sintéticas.
- **Reporte (Fase 3).** Plantilla JRXML (JasperReports 6.x) con grupos por puerto y estado, `TOTAL_COSTO` y
  promedio de peso por puerto y filtro multiselección `EstadoFiltro`. Compila sin fallas, genera un PDF real
  desde PostgreSQL y un verificador independiente compara cada cifra con el CSV. La integración REST pasa por
  un backend propio con usuario de servicio, nunca desde el navegador.
- **Gobierno del cambio (Fase 4).** Git Flow ligero con el hotfix Buenaventura→Tumaco ejecutado en el
  historial real (`v1.0.0` → `v1.0.1` y back-merge), regla configurable por *feature flag*, script SQL
  auditado, idempotente y reversible, y una gestión Scrum con roles correctos (la Daily informa; el PO decide).

Todas las decisiones no triviales están registradas en 18 ADR, y todas las cifras de este documento provienen
de ejecuciones reales guardadas en `docs/entrega/evidencias/`.
"""

HALLAZGOS = """# Supuestos y hallazgos del enunciado

| Hallazgo | Decisión | Dónde |
|---|---|---|
| La Fase 2 pide validar "calificaciones entre 0 y 100", pero el CSV no tiene calificaciones | Validación de rangos **configurable** (`config/pipeline.yaml`) aplicada a `peso_kg` (> 0 y ≤ 32 500) y `costo_usd` (≥ 0); el supuesto se declara | Fase 2, ADR-006 |
| OP-2026-006 es un registro trampa: peso -500, transportista TR-99 "Desconocidos", contacto `"NULL"`, estado "Desconocido", costo 0 | Va a **cuarentena** con todos sus motivos y el registro original; no se borra en silencio. La BD también lo rechaza (FK y CHECK) | Fases 1 y 2, ADR-003 |
| `"NULL"` llega como texto, no como nulo | Se normaliza a nulo real al leer (`"NULL"` y `""`) | Fase 2 |
| `estado_actual` viene como "En Transito" y el reporte filtra por `'EN TRANSITO'` | La ETL estandariza los textos a MAYÚSCULAS (sin tocar los IDs); por eso el filtro del reporte funciona | Fases 2 y 3 |
| Redirección Buenaventura→Tumaco con +12 % | Solo aplica a OP-2026-002 (2100.00 → 2352.00) y OP-2026-004 (1650.00 → 1848.00); excluye ENTREGADO (OP-001) y la cuarentena (OP-006) | Fase 4, ADR-004 y ADR-017 |
| Talend Open Studio fue retirado por Qlik el 31-ene-2024 | Riesgo sin parches de seguridad → plan de migración a Python + orquestador | Fase 1, ADR-011 |
| JasperReports 7 cambió el formato del JRXML (incompatible con 6.x) | Se entrega en formato 6.x; la versión del servidor del evaluador queda por confirmar | Fase 3, ADR-014 |
| Ningún contenedor tiene un dígito de control ISO 6346 válido | Se valida el formato (`^[A-Z]{3}[UJZ][0-9]{7}$`), no el dígito de control | Fase 1 |
| La BD del reporte no se alimenta automáticamente desde el Parquet | Se siembra con la salida curada de la ETL; en producción, `COPY` desde el Parquet o Athena | Fase 3 |
| La cuenta AWS prevista estaba bajo una SCP que denegaba S3 | Se usó la cuenta de gestión con dos identidades separadas (preparación y ETL de mínimo privilegio) | Fase 2 |
| Aprobación del PO y respuestas del negocio para el hotfix | Simuladas para ejecutar el flujo de punta a punta; en un caso real el despliegue las espera | Fase 4 |
"""


def evidencias() -> str:
    verificacion = (ENTREGA / "evidencias" / "entregable_verificaciones.txt").read_text(encoding="utf-8")
    lineas = [ln for ln in verificacion.splitlines() if ln.strip()]
    return f"""# Evidencias

Verificaciones ejecutadas al generar este documento (`python tareas.py test lint jrxml`):

```text
{chr(10).join(lineas)}
```

| Evidencia (en `docs/entrega/evidencias/`) | Qué demuestra |
|---|---|
| `fase1_ddl.txt`, `fase1_acid.txt` | DDL re-ejecutable; OP-006 rechazada por FK y CHECK; COMMIT, ROLLBACK y concurrencia |
| `fase2_etl_local.txt`, `fase2_etl_local_hotfix.txt` | 6 / 5 / 1 e idempotencia con S3 simulado; redirección de 2 operaciones |
| `fase2_s3.txt` | Carga en S3 real: 2 objetos con el mismo ETag, Parquet releído, `DeleteObject` denegado |
| `fase2_esquema_parquet.txt`, `fase2_explain.txt` | Tipos del Parquet (`decimal128(12,2)`); antes y después de cada técnica SQL |
| `fase3_jrxml.txt`, `fase3_validacion.txt`, `fase3_verificar.txt`, `fase3_nodata.txt` | JRXML con 0 fallas; PDF verificado contra el CSV; filtro y banda sin datos |
| `fase4_hotfix_bd.txt`, `fase4_reporte_hotfix.txt`, `fase4_tests.txt`, `fase4_git_log.txt` | Hotfix aplicado, idempotente y reversible; reporte con 2,352.00; 20/20 en las tres ramas; historial real |

El PDF del reporte generado desde PostgreSQL está en `entregables/reporte_costos_maritimos.pdf` (versión v1.0.1).
"""


def titular_diagramas() -> None:
    """mermaid-cli deja `![diagram](./…-N.png)`: se usa como pie el título de la sección que contiene cada diagrama."""
    titulos, actual, en_codigo = [], "", False
    for linea in SALIDA.read_text(encoding="utf-8").splitlines():
        if linea.startswith("```"):
            if linea.startswith("```mermaid"):
                titulos.append(actual)
            en_codigo = not en_codigo
        elif not en_codigo and re.match(r"^#{1,4} ", linea):
            actual = linea.lstrip("#").strip()
    render = SALIDA.with_name("entregable_render.md")
    texto = render.read_text(encoding="utf-8")
    for n, titulo in enumerate(titulos, start=1):
        texto = texto.replace(f"![diagram](./entregable_render-{n}.png)", f"![{titulo}](./entregable_render-{n}.png)")
    render.write_text(texto, encoding="utf-8", newline="\n")
    print(f"Pies de figura: {len(titulos)} diagramas")


def main() -> None:
    if "--titular" in sys.argv:
        titular_diagramas()
        return
    partes = [FRONT_MATTER, RESUMEN, HALLAZGOS]
    for n in range(1, 5):
        partes.append(limpiar_fase((ENTREGA / f"fase{n}.md").read_text(encoding="utf-8")))
    partes.append(evidencias())
    partes.append("# Cómo reproducir\n\n" + seccion_readme("Reproducir") + "\n")
    documento = sanear_unicode("\n".join(partes))
    SALIDA.write_text(documento, encoding="utf-8", newline="\n")
    print(f"Escrito {SALIDA.relative_to(RAIZ)} ({len(documento.splitlines())} líneas)")


if __name__ == "__main__":
    main()
