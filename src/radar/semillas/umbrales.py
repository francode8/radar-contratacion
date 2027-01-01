"""Escribe ``transform/seeds/umbrales_valor.csv``: con qué compara la regla R08 cada contrato.

Uso: ``make umbrales`` (o ``python -m radar.semillas.umbrales``), después de ``make build``.

R08 mira qué tan lejos está el valor de un contrato del de los parecidos. Si esa comparación se
recalculara cada semana, un contrato viejo ganaría o perdería la alerta sin haber cambiado. Por eso
la mediana y la MAD de cada grupo se copian de la base al seed, y ahí quedan fijas. Cada vez que se
vuelven a copiar, es otra versión de la regla.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Sequence
from pathlib import Path

import duckdb

from radar import rutas
from radar.calidad import RUTA_WAREHOUSE

_RAIZ = Path(__file__).resolve().parents[3]
RUTA_SEED = _RAIZ / "transform" / "seeds" / "umbrales_valor.csv"

COLUMNAS = (
    "clase",
    "tipo_de_contrato",
    "es_persona",
    "mediana_log",
    "mad_log",
    "contratos",
    "foto",
    "ipc_base",
)


class SinGrupos(RuntimeError):
    """La base no trae con qué llenar el seed."""


def grupos_de_la_base(base: Path) -> list[tuple[str, ...]]:
    """Los de ``int_grupos__umbrales``, en orden y ya escritos como van en el seed."""
    try:
        with duckdb.connect(str(base), read_only=True) as con:
            filas = con.execute(
                """
                SELECT
                    clase,
                    tipo_de_contrato,
                    CAST(es_persona AS VARCHAR),
                    format('{:.6f}', mediana_log),
                    format('{:.6f}', mad_log),
                    CAST(contratos AS VARCHAR),
                    CAST(foto AS VARCHAR),
                    CAST(ipc_base AS VARCHAR)
                FROM main.int_grupos__umbrales
                ORDER BY clase, tipo_de_contrato, es_persona
                """
            ).fetchall()
    except duckdb.CatalogException:
        filas = []
    if not filas:
        raise SinGrupos(f"{base} no tiene grupos de contratos parecidos; corre make build")
    return filas


def escribir(archivo: Path, filas: Sequence[tuple[str, ...]]) -> None:
    """Escribe a un ``.parcial`` y lo renombra: el seed nunca queda a medias."""
    parcial = archivo.with_name(archivo.name + ".parcial")
    with parcial.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f, lineterminator="\n")
        escritor.writerow(COLUMNAS)
        escritor.writerows(filas)
    parcial.replace(archivo)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.semillas.umbrales",
        description="Copia de la base al seed umbrales_valor con qué compara la regla R08.",
    )
    parser.add_argument(
        "--base",
        type=Path,
        default=rutas.desde_entorno("RADAR_WAREHOUSE", RUTA_WAREHOUSE),
        help="base DuckDB de dbt (por defecto, RADAR_WAREHOUSE o data/warehouse/radar.duckdb)",
    )
    parser.add_argument(
        "--archivo",
        type=Path,
        default=RUTA_SEED,
        help="seed que se escribe (por defecto, transform/seeds/umbrales_valor.csv)",
    )
    args = parser.parse_args(argv)
    if not args.base.is_file():
        print(f"Error: no existe {args.base}; corre make build", file=sys.stderr)
        return 1
    try:
        filas = grupos_de_la_base(args.base)
    except SinGrupos as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    escribir(args.archivo, filas)
    print(f"Grupos: {len(filas)}. Si cambiaron, es otra versión de R08 (docs/operacion.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
