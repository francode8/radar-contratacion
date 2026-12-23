"""La documentación de dbt en una página, revisada antes de publicarse.

``dbt docs generate --static`` arma ``transform/target/static_index.html``, con las descripciones,
el SQL y el linaje de cada modelo. Es para publicarse, y dbt puede escribir ahí cosas de este
equipo: si se le da la ruta completa del proyecto, la anota en cada seed. Por eso se revisa que la
página no traiga la sal de los seudónimos (ADR-005), el token de datos.gov.co ni rutas locales, y
solo entonces queda en ``data/docs/index.html``.

Uso: ``make docs``, después de ``make build``. La de GitHub Pages la arma ``make docs-sintetico``,
con la muestra inventada (``.github/workflows/docs.yml``).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from dbt_common.exceptions import DbtRuntimeError

from radar.sal import leer_sal

_RAIZ = Path(__file__).resolve().parents[2]
PAGINA = _RAIZ / "transform" / "target" / "static_index.html"
DESTINO = _RAIZ / "data" / "docs" / "index.html"


class ErrorDeDocumentacion(RuntimeError):
    """La página no existe, no se puede revisar o trae algo que no se publica."""


def publicar(pagina: Path, destino: Path, entorno: Mapping[str, str]) -> None:
    """Deja ``pagina`` en ``destino`` si no trae la sal, el token ni rutas de este equipo.

    Si algo falla, ``destino`` queda como estaba. El error dice qué trae, nunca el valor.
    """
    try:
        sal = leer_sal(entorno)
    except DbtRuntimeError as error:
        raise ErrorDeDocumentacion(error.msg) from None
    if not pagina.is_file():
        raise ErrorDeDocumentacion("falta la página que arma dbt docs generate; corre make docs")
    contenido = pagina.read_text(encoding="utf-8")
    prohibidos = {
        "la sal de los seudónimos": sal,
        "el token de datos.gov.co": entorno.get("SOCRATA_APP_TOKEN", "").strip(),
        "la carpeta del proyecto": str(_RAIZ),
        "la carpeta del usuario": str(Path.home()),
    }
    hallados = [
        nombre
        for nombre, valor in prohibidos.items()
        if valor and any(forma in contenido for forma in _formas(valor))
    ]
    if hallados:
        raise ErrorDeDocumentacion(f"la página trae {' y '.join(hallados)}: no se publica")
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".parcial")
    parcial.write_text(contenido, encoding="utf-8")
    parcial.replace(destino)


def _formas(valor: str) -> set[str]:
    """Cómo puede estar escrito en la página: tal cual o como texto de JSON."""
    return {valor, json.dumps(valor)[1:-1], json.dumps(valor, ensure_ascii=False)[1:-1]}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.documentacion",
        description="Revisa la página de dbt docs generate --static y la deja en data/docs/.",
    )
    parser.add_argument(
        "--destino",
        type=Path,
        default=DESTINO,
        help="dónde queda la página (por defecto, data/docs/index.html)",
    )
    args = parser.parse_args(argv)
    try:
        publicar(PAGINA, args.destino, os.environ)
    except ErrorDeDocumentacion as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Documentación lista en {args.destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
