"""Muestra de la F1: los contratos de un año en los departamentos del alcance, con sus procesos,
adiciones, modificaciones y proveedores, cargados como texto en DuckDB.

Uso: ``make muestra`` (o ``python -m radar.exploracion.muestra --anio 2025``).

Cómo se arma la población:
- **contratos**: firmados en el año, en los departamentos del alcance. El total de filas y el
  de identificadores distintos y no vacíos deben coincidir con el conteo de la API.
- **procesos**: todos los de los portafolios de esos contratos
  (``proceso_de_compra = id_del_portafolio``), adjudicados o no.
- **adiciones** y **modificaciones**: las de esos contratos, por ``id_contrato``.
- **proveedores**: los de esos contratos, por el código de la plataforma.

Las cuatro tablas dependientes se piden por lotes de IDs (``in(...)``). Se comprueban el conteo
y las claves de cada lote antes de publicar la muestra.
Todo se guarda como texto (``VARCHAR``): los tipos se asignan después, en SQL
(``sql/exploracion/00_tipos.sql``), y así también se perfilan los valores que no convierten.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from radar import __version__
from radar.alcance import Alcance, cargar_alcance
from radar.extract.carga import (
    TAM_LOTE,
    ErrorDeCarga,
    ResumenTabla,
    descargar_contratos,
    descargar_dependiente,
    miles,
)
from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata
from radar.extract.unidades import CRUCES

RUTA_MUESTRA = Path(__file__).resolve().parents[3] / "data" / "exploracion" / "muestra.duckdb"

# Columnas sin las cuales no se pueden armar los cruces (además del filtro de departamento).
_NECESARIAS = {
    "contratos": ("id_contrato", "proceso_de_compra", "codigo_proveedor", "fecha_de_firma"),
    "procesos": ("id_del_portafolio",),
    "adiciones": ("id_contrato",),
    "modificaciones": ("id_contrato",),
    "proveedores": ("codigo",),
}


# La muestra y la extracción comparten la carga y su error (radar.extract.carga).
ErrorDeMuestra = ErrorDeCarga


def descargar_muestra(
    cliente: ClienteSocrata,
    alcance: Alcance,
    base: Path,
    *,
    anio: int = 2025,
    tam_lote: int = TAM_LOTE,
) -> list[ResumenTabla]:
    """Descarga la muestra a ``base`` (DuckDB) y escribe ``<base>.resumen.json`` a su lado.

    Se escribe primero en ``<base>.parcial`` y solo al final reemplaza a ``base``: si algo
    falla, la base anterior queda intacta y no queda nada a medias.
    """
    _validar_columnas(alcance)
    base.parent.mkdir(parents=True, exist_ok=True)
    parcial = base.with_name(base.name + ".parcial")
    _borrar_base(parcial)
    resumen: list[ResumenTabla] = []
    try:
        # Los CSV temporales quedan junto a la base (data/exploracion/ en uso real): traen
        # columnas personales autorizadas solo para el análisis local.
        with tempfile.TemporaryDirectory(dir=base.parent, prefix=".temporal-") as carpeta:
            temporal = Path(carpeta)
            con = duckdb.connect(str(parcial))
            try:
                resumen.append(
                    descargar_contratos(
                        con, cliente, alcance, temporal, desde=anio, hasta=anio, completa=False
                    )
                )
                for tabla in CRUCES:
                    resumen.append(
                        descargar_dependiente(
                            con, cliente, alcance, tabla, temporal, tam_lote=tam_lote
                        )
                    )
                con.execute("CHECKPOINT")
            finally:
                con.close()
    except BaseException:
        _borrar_base(parcial)
        raise
    # Un .wal viejo junto a la base nueva se aplicaría sobre ella: se borra antes de reemplazar.
    base.with_name(base.name + ".wal").unlink(missing_ok=True)
    parcial.replace(base)
    _escribir_resumen(base, cliente, alcance, anio, tam_lote, resumen)
    return resumen


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.exploracion.muestra",
        description="Descarga la muestra de la F1 a DuckDB (ver sql/exploracion/README.md).",
    )
    parser.add_argument("--anio", type=int, default=2025, help="año de firma (por defecto 2025)")
    parser.add_argument("--base", type=Path, default=RUTA_MUESTRA, help="archivo DuckDB de salida")
    parser.add_argument("--tam-lote", type=int, default=TAM_LOTE, help="IDs por consulta in(...)")
    args = parser.parse_args(argv)
    # Solo el avance del radar: httpx registraría cada petición (con sus 300 IDs) en INFO.
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("radar").setLevel(logging.INFO)

    alcance = cargar_alcance()
    with ClienteSocrata.desde_entorno() as cliente:
        if not cliente.con_token:
            print(
                "Aviso: sin SOCRATA_APP_TOKEN la API aplica una cuota menor. "
                "Si aparece un error 429, agrega el token a .env y vuelve a correr.",
                file=sys.stderr,
            )
        try:
            resumen = descargar_muestra(
                cliente, alcance, args.base, anio=args.anio, tam_lote=args.tam_lote
            )
        except (ErrorDeSocrata, ErrorDeMuestra) as error:
            # Ninguno de los dos trae datos de las filas ni el token (ver radar.extract.carga).
            print(f"Error: {error}", file=sys.stderr)
            return 1
    for tabla in resumen:
        filas = miles(tabla.filas)
        segundos = f"{tabla.segundos:.1f}".replace(".", ",")
        peticiones = f"{tabla.peticiones:>5} peticiones"
        print(f"{tabla.tabla:<15}{filas:>10} filas {peticiones} {segundos:>7} s")
    print(f"Muestra lista en {args.base}")
    return 0


def _validar_columnas(alcance: Alcance) -> None:
    """Falla antes de pedir nada si la lista blanca no trae lo que necesitan los cruces."""
    contratos = alcance.datasets["contratos"]
    if contratos.filtro_departamento is None:
        raise ErrorDeMuestra("El dataset contratos necesita filtro_departamento en el alcance.")
    for tabla, columnas in _NECESARIAS.items():
        if tabla == "contratos":
            columnas = (*columnas, contratos.filtro_departamento)
        faltan = [c for c in columnas if c not in alcance.datasets[tabla].columnas]
        if faltan:
            raise ErrorDeMuestra(
                f"Faltan columnas en la lista blanca de {tabla}: {', '.join(faltan)}. "
                "Sin ellas no se pueden cruzar las tablas de la muestra."
            )


def _escribir_resumen(
    base: Path,
    cliente: ClienteSocrata,
    alcance: Alcance,
    anio: int,
    tam_lote: int,
    resumen: list[ResumenTabla],
) -> None:
    datos = {
        "fecha_descarga": datetime.now(UTC).isoformat(timespec="seconds"),
        "anio": anio,
        "departamentos": list(alcance.departamentos),
        "con_token": cliente.con_token,
        "tam_lote": tam_lote,
        "version": __version__,
        "tablas": [
            {
                "tabla": tabla.tabla,
                "dataset_id": tabla.dataset_id,
                "peticiones": tabla.peticiones,
                "filas": tabla.filas,
                "segundos": tabla.segundos,
            }
            for tabla in resumen
        ],
    }
    ruta = base.with_suffix(".resumen.json")
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _borrar_base(ruta: Path) -> None:
    """Borra un archivo DuckDB y su registro de escritura (``.wal``), si existen."""
    for archivo in (ruta, ruta.with_name(ruta.name + ".wal")):
        archivo.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
