"""Genera ``transform/seeds/unspsc.csv``: el nombre de cada clase UNSPSC que usan los contratos.

Uso: ``make unspsc`` (o ``python -m radar.semillas.unspsc``), después de ``make extract``.

SECOP II publica el código de lo que se contrata, pero no su nombre. Los nombres salen de SECOP I,
que los trae en cada proceso y tiene la misma licencia abierta (CC BY-SA 4.0). El catálogo original
es del PNUD, que no autoriza a redistribuirlo.

Se pide una fila por clase, y solo de las que faltan en el archivo. Agrupar en la API no sirve: esa
consulta pasa de un minuto y se corta. Si la API falla a mitad de camino, lo que ya llegó queda
guardado y la próxima corrida sigue desde ahí.
"""

from __future__ import annotations

import argparse
import csv
import io
import logging
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

import duckdb

from radar import rutas
from radar.extract import soql
from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata

log = logging.getLogger(__name__)

_RAIZ = Path(__file__).resolve().parents[3]
RUTA_RAW = _RAIZ / "data" / "raw"
RUTA_SEED = _RAIZ / "transform" / "seeds" / "unspsc.csv"

DATASET = "f789-7hwg"  # SECOP I - Procesos de Compra Pública
# Columna del seed → columna de SECOP I.
COLUMNAS = {
    "clase": "id_clase",
    "nombre_clase": "nombre_clase",
    "familia": "id_familia",
    "nombre_familia": "nombre_familia",
    "grupo": "id_grupo",
    "nombre_grupo": "nombre_grupo",
}


class SinFoto(RuntimeError):
    """No hay contratos descargados de dónde sacar las clases."""


def clases_de_los_contratos(raw: Path) -> list[str]:
    """Las clases de la foto más reciente, en orden: los seis primeros dígitos de cada código."""
    fotos = sorted((raw / "contratos").glob("fecha_extraccion=*"))
    if not fotos:
        raise SinFoto(f"no hay contratos en {raw}; corre make extract")
    with duckdb.connect() as con:
        # La misma expresión que codigo_unspsc en stg_secop__contratos.sql; una prueba las compara.
        filas = con.execute(
            r"""
            SELECT DISTINCT left(regexp_extract(
                codigo_de_categoria_principal, '^[\s\p{Z}]*V1\.([0-9]{8})[\s\p{Z}]*$', 1
            ), 6) AS clase
            FROM read_parquet(?)
            WHERE clase <> ''
            ORDER BY clase
            """,
            [str(fotos[-1] / "*.parquet")],
        ).fetchall()
    return [clase for (clase,) in filas]


def completar(cliente: ClienteSocrata, clases: Iterable[str], archivo: Path) -> int:
    """Agrega al archivo las clases que le faltan y devuelve cuántas agregó.

    Si SECOP I no da una ficha completa de la clase, queda por fuera, con un aviso.
    """
    filas = _leer(archivo)
    antes = len(filas)
    try:
        for clase in sorted(set(clases) - filas.keys()):
            fila = _consultar(cliente, clase)
            if fila is None:
                log.warning("SECOP I no devolvió una fila válida para la clase %s.", clase)
            else:
                filas[clase] = fila
    finally:
        if len(filas) > antes:
            _escribir(archivo, filas)
    return len(filas) - antes


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.semillas.unspsc",
        description="Agrega al seed unspsc los nombres de las clases que faltan (SECOP I).",
    )
    parser.add_argument(
        "--raw",
        type=Path,
        default=rutas.desde_entorno("RADAR_RAW", RUTA_RAW),
        help="carpeta de la foto (por defecto, RADAR_RAW o data/raw/)",
    )
    parser.add_argument(
        "--archivo",
        type=Path,
        default=RUTA_SEED,
        help="seed que se completa (por defecto, transform/seeds/unspsc.csv)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    try:
        clases = clases_de_los_contratos(args.raw)
        with ClienteSocrata.desde_entorno() as cliente:
            nuevas = completar(cliente, clases, args.archivo)
    except (SinFoto, ErrorDeSocrata) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"Clases en los contratos: {len(clases)}. Nombres nuevos: {nuevas}.")
    return 0


def _consultar(cliente: ClienteSocrata, clase: str) -> dict[str, str] | None:
    texto = cliente.csv(
        DATASET,
        {
            "$select": soql.seleccion(list(COLUMNAS.values())),
            "$where": soql.todas(soql.igual("id_clase", clase), "nombre_clase IS NOT NULL"),
            "$limit": "1",
        },
    )
    for fuente in csv.DictReader(io.StringIO(texto)):
        fila = {
            nuestra: " ".join((fuente.get(suya) or "").split())
            for nuestra, suya in COLUMNAS.items()
        }
        # SECOP I repite la letra del grupo en su nombre: «[F] Servicios».
        fila["nombre_grupo"] = re.sub(r"^\[\w+\](?: |$)", "", fila["nombre_grupo"])
        if all(fila.values()) and fila["clase"] == clase and fila["familia"] == clase[:4]:
            return fila
    return None


def _leer(archivo: Path) -> dict[str, dict[str, str]]:
    if not archivo.is_file():
        return {}
    with archivo.open(encoding="utf-8", newline="") as f:
        return {fila["clase"]: fila for fila in csv.DictReader(f)}


def _escribir(archivo: Path, filas: Mapping[str, Mapping[str, str]]) -> None:
    """Escribe a un ``.parcial`` y lo renombra: el seed nunca queda a medias."""
    parcial = archivo.with_name(archivo.name + ".parcial")
    with parcial.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=list(COLUMNAS), lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(filas[clase] for clase in sorted(filas))
    parcial.replace(archivo)


if __name__ == "__main__":
    raise SystemExit(main())
