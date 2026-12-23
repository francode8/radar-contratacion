"""Imprime ``dq_resultados``: cuántos registros toca cada regla de calidad de los datos.

Uso: ``make calidad`` (o ``python -m radar.calidad``), después de ``make build``.

La salida es una tabla de Markdown, para pegarla tal cual en ``docs/calidad_datos.md``. Son
conteos: no muestra ningún registro. Las reglas y su tratamiento están en
``transform/seeds/reglas_calidad.csv``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

import duckdb

from radar import rutas

_RAIZ = Path(__file__).resolve().parents[2]
RUTA_WAREHOUSE = _RAIZ / "data" / "warehouse" / "radar.duckdb"


def tabla_de_resultados(base: Path) -> str:
    """Las filas de ``dq_resultados``, en Markdown y con los números como se escriben aquí."""
    with duckdb.connect(str(base), read_only=True) as con:
        filas = con.execute(
            "SELECT regla, tabla, problema, tratamiento, registros, total, porcentaje, "
            "tope_porcentaje FROM main.dq_resultados ORDER BY regla"
        ).fetchall()
        (dia,) = con.execute("SELECT max(fecha_extraccion) FROM main.dq_resultados").fetchone()
    lineas = [
        f"Foto del {dia}.",
        "",
        "| Regla | Tabla | Problema | Tratamiento | Registros | De | % | Tope |",
        "|---|---|---|---|---:|---:|---:|---:|",
    ]
    for regla, tabla, problema, tratamiento, registros, total, porcentaje, tope in filas:
        celdas = (
            regla,
            tabla,
            problema,
            tratamiento,
            _entero(registros),
            _entero(total),
            f"{porcentaje:.2f}".replace(".", ","),
            _tope(tope),
        )
        # Una regla sin seed, o sin conteo, sale incompleta: aquí se ve, y dbt detiene el build.
        lineas.append(f"| {' | '.join(celda or '—' for celda in celdas)} |")
    return "\n".join(lineas)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.calidad",
        description="Imprime cuántos registros toca cada regla de calidad (dq_resultados).",
    )
    parser.add_argument(
        "--base",
        type=Path,
        default=rutas.desde_entorno("RADAR_WAREHOUSE", RUTA_WAREHOUSE),
        help="base DuckDB de dbt (por defecto, RADAR_WAREHOUSE o data/warehouse/radar.duckdb)",
    )
    args = parser.parse_args(argv)
    if not args.base.is_file():
        print(f"Error: no existe {args.base}; corre make build", file=sys.stderr)
        return 1
    try:
        print(tabla_de_resultados(args.base))
    except duckdb.CatalogException:
        print(f"Error: a {args.base} le falta dq_resultados; corre make build", file=sys.stderr)
        return 1
    return 0


def _entero(numero: int | None) -> str | None:
    return None if numero is None else f"{numero:,}".replace(",", ".")


def _tope(tope: Decimal | None) -> str | None:
    return None if tope is None else f"{tope.normalize():f} %".replace(".", ",")


if __name__ == "__main__":
    raise SystemExit(main())
