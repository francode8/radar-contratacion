"""La publicación semanal, paso por paso. La usa ``.github/workflows/actualizacion_semanal.yml``.

- ``hace-falta``: escribe ``hace_falta=true`` o ``false``, como lo lee ``$GITHUB_OUTPUT``.
- ``revisar`` (``make novedades``): compara la foto exportada con la publicada. Imprime las
  novedades y, si no se puede publicar, por qué; en ese caso termina en error. No cambia nada.
- ``publicar``: publica el release. Solo funciona desde ``main`` y dentro de GitHub Actions: así
  nadie publica por accidente desde su computador. Con ``--borrador`` no lo hace visible.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from radar import rutas
from radar.avisos import mostrar_error
from radar.export.parquet import RUTA_EXPORT
from radar.extract.foto import hoy_en_colombia
from radar.publicacion.github import ClienteGitHub, ErrorDeGitHub
from radar.publicacion.novedades import ErrorDeNovedades, en_markdown
from radar.publicacion.release import ErrorDePublicacion, hace_falta, publicar, revisar

REPOSITORIO = "francode8/radar-contratacion"
RAMA = "refs/heads/main"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.publicacion", description="La publicación semanal de los datos."
    )
    parser.add_argument(
        "--carpeta",
        type=Path,
        default=rutas.desde_entorno("RADAR_EXPORT", RUTA_EXPORT),
        help="los Parquet de make export (por defecto, RADAR_EXPORT o data/export/)",
    )
    ordenes = parser.add_subparsers(dest="orden", required=True)
    ordenes.add_parser("hace-falta", help="dice si esta corrida debe trabajar")
    ordenes.add_parser("revisar", help="compara la foto con la publicada, sin cambiar nada")
    de_publicar = ordenes.add_parser("publicar", help="publica el release de los datos")
    de_publicar.add_argument("--borrador", action="store_true", help="no lo hace visible")
    args = parser.parse_args(argv)
    github = ClienteGitHub(
        os.environ.get("GITHUB_REPOSITORY") or REPOSITORIO, os.environ.get("GITHUB_TOKEN")
    )
    try:
        if args.orden == "hace-falta":
            return _decir_si_hace_falta(github)
        if args.orden == "revisar":
            return _mostrar_novedades(github, args.carpeta)
        return _publicar(github, args.carpeta, borrador=args.borrador)
    except (ErrorDeGitHub, ErrorDeNovedades, ErrorDePublicacion) as error:
        # Ninguno trae datos de las filas ni el token.
        mostrar_error(str(error))
        return 1


def _decir_si_hace_falta(github: ClienteGitHub) -> int:
    evento = os.environ.get("GITHUB_EVENT_NAME", "")
    hoy = hoy_en_colombia()
    si = hace_falta(github, evento, hoy)
    if not si:
        print(f"Hoy es {hoy}, y esta semana ya tiene datos publicados.", file=sys.stderr)
    print(f"hace_falta={str(si).lower()}")
    return 0


def _mostrar_novedades(github: ClienteGitHub, carpeta: Path) -> int:
    revision = revisar(github, carpeta)
    print(en_markdown(revision.novedades))
    if revision.motivos:
        print("\n## No se puede publicar\n")
        print("\n".join(f"- {motivo}" for motivo in revision.motivos))
        return 1
    if revision.ya_publicada:
        print(f"\nEsta foto ya está publicada, en {revision.anterior.etiqueta}.")
    return 0


def _publicar(github: ClienteGitHub, carpeta: Path, *, borrador: bool) -> int:
    en_main = os.environ.get("GITHUB_REF") == RAMA
    if not (en_main or borrador):
        raise ErrorDePublicacion("solo se publica desde main, en GitHub Actions.")
    commit = os.environ.get("GITHUB_SHA") if en_main else None
    print(publicar(github, carpeta, commit=commit, borrador=borrador))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
