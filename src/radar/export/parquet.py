"""Exportador de la F2: los marts publicables de ``data/warehouse/radar.duckdb`` a Parquet en
``data/export/``, listos para subir a un GitHub Release y leer en Power BI.

Uso: ``make export`` (o ``python -m radar.export.parquet``), después de ``make build``.

Solo se exporta lo que cumple el **contrato de exportación** (``EXPORTABLES``): la tabla, sus
columnas y sus tipos exactos. Una columna de más (un documento, un nombre) o un tipo distinto
hacen fallar la exportación sin escribir nada: así ningún dato personal llega por descuido al
archivo publicado. Un mart vacío tampoco se publica.

Cada Parquet lleva en sus metadatos la fuente, la licencia (CC BY-SA 4.0), la atribución, la
versión que lo generó y la fecha de extracción. Se escribe a un ``.parcial``, se relee para
comprobar que es idéntico a la tabla y solo entonces reemplaza al anterior.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import duckdb

from radar import __version__, rutas

_RAIZ = Path(__file__).resolve().parents[3]
RUTA_WAREHOUSE = _RAIZ / "data" / "warehouse" / "radar.duckdb"
RUTA_EXPORT = _RAIZ / "data" / "export"

LICENCIA = "CC BY-SA 4.0"
ATRIBUCION = (
    "Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co"
)


class ErrorDeExportacion(RuntimeError):
    """Un mart no se puede exportar: no existe, está vacío o no cumple su contrato."""


@dataclass(frozen=True)
class Exportable:
    """Contrato de exportación de un mart: lo único que puede salir de él.

    Las columnas van en el orden del Parquet, con el tipo de DuckDB exacto. Todo mart
    exportable trae ``fecha_extraccion``, que va también a los metadatos.
    """

    tabla: str
    columnas: tuple[tuple[str, str], ...]
    orden: tuple[str, ...]
    fuente: str


EXPORTABLES: tuple[Exportable, ...] = (
    Exportable(
        tabla="mart_contratos_mensual",
        columnas=(
            ("mes", "DATE"),
            ("departamento", "VARCHAR"),
            ("modalidad_de_contratacion", "VARCHAR"),
            ("contratos", "BIGINT"),
            ("valor_contratos", "DECIMAL(18,2)"),
            ("fecha_extraccion", "DATE"),
        ),
        orden=("mes", "departamento", "modalidad_de_contratacion"),
        fuente="SECOP II - Contratos Electrónicos (jbjy-vk9h), datos.gov.co",
    ),
)


@dataclass(frozen=True)
class ResumenExportacion:
    tabla: str
    archivo: Path
    filas: int


def exportar(base: Path, salida: Path) -> list[ResumenExportacion]:
    """Exporta cada mart de ``EXPORTABLES`` a ``<salida>/<tabla>.parquet``."""
    if not base.is_file():
        raise ErrorDeExportacion(f"no existe {base}; corre make build")
    with duckdb.connect(str(base), read_only=True) as con:
        return [_exportar_tabla(con, exportable, salida) for exportable in EXPORTABLES]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.export.parquet",
        description="Exporta los marts publicables a Parquet en data/export/ (F2).",
    )
    parser.add_argument(
        "--base",
        type=Path,
        default=rutas.desde_entorno("RADAR_WAREHOUSE", RUTA_WAREHOUSE),
        help="base DuckDB de dbt (por defecto, RADAR_WAREHOUSE o data/warehouse/radar.duckdb)",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=rutas.desde_entorno("RADAR_EXPORT", RUTA_EXPORT),
        help="carpeta de salida (por defecto, RADAR_EXPORT o data/export/)",
    )
    args = parser.parse_args(argv)
    try:
        resumen = exportar(args.base, args.salida)
    except ErrorDeExportacion as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    for tabla in resumen:
        filas = f"{tabla.filas:,}".replace(",", ".")
        print(f"{tabla.tabla}: {filas} filas en {tabla.archivo}")
    return 0


def _exportar_tabla(
    con: duckdb.DuckDBPyConnection, exportable: Exportable, salida: Path
) -> ResumenExportacion:
    _validar_contrato(con, exportable)
    tabla = exportable.tabla
    filas, fecha_extraccion = con.execute(
        f"SELECT count(*), max(fecha_extraccion) FROM main.{tabla}"
    ).fetchone()
    if filas == 0:
        raise ErrorDeExportacion(
            f"La tabla {tabla} está vacía: un mart vacío no se publica. "
            "Revisa la extracción y vuelve a correr make build."
        )
    metadatos = {
        "fuente": exportable.fuente,
        "licencia": LICENCIA,
        "atribucion": ATRIBUCION,
        "generado_por": f"radar-contratacion {__version__}",
        "fecha_extraccion": fecha_extraccion.isoformat(),
    }
    pares = ", ".join(f"{clave}: {_literal(valor)}" for clave, valor in metadatos.items())
    columnas = ", ".join(nombre for nombre, _ in exportable.columnas)
    consulta = f"SELECT {columnas} FROM main.{tabla} ORDER BY {', '.join(exportable.orden)}"

    salida.mkdir(parents=True, exist_ok=True)
    archivo = salida / f"{tabla}.parquet"
    parcial = archivo.with_name(archivo.name + ".parcial")
    try:
        con.execute(
            f"COPY ({consulta}) TO ? (FORMAT parquet, COMPRESSION snappy, KV_METADATA {{{pares}}})",
            [str(parcial)],
        )
        _verificar(con, consulta, columnas, parcial)
        parcial.replace(archivo)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    return ResumenExportacion(tabla, archivo, filas)


def _validar_contrato(con: duckdb.DuckDBPyConnection, exportable: Exportable) -> None:
    """La tabla tiene exactamente las columnas y los tipos del contrato, ni una más."""
    tabla = exportable.tabla
    reales = dict(
        con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'main' AND table_name = ? ORDER BY ordinal_position",
            [tabla],
        ).fetchall()
    )
    if not reales:
        raise ErrorDeExportacion(f"La base no tiene la tabla {tabla}; corre make build.")
    esperadas = dict(exportable.columnas)
    problemas = [f"sobra {c} (no está en el contrato)" for c in reales if c not in esperadas]
    problemas += [f"falta {c}" for c in esperadas if c not in reales]
    problemas += [
        f"{c} es {reales[c]} y el contrato dice {tipo}"
        for c, tipo in esperadas.items()
        if c in reales and reales[c] != tipo
    ]
    if problemas:
        raise ErrorDeExportacion(
            f"La tabla {tabla} no cumple su contrato de exportación: {'; '.join(problemas)}. "
            "No se exporta nada."
        )


def _verificar(con: duckdb.DuckDBPyConnection, consulta: str, columnas: str, parcial: Path) -> None:
    """El Parquet escrito trae exactamente las filas de la tabla, ni una más ni una menos."""
    releido = f"SELECT {columnas} FROM read_parquet(?)"
    for izquierda, derecha in ((consulta, releido), (releido, consulta)):
        sobrantes = con.execute(
            f"SELECT count(*) FROM (({izquierda}) EXCEPT ALL ({derecha}))", [str(parcial)]
        ).fetchone()[0]
        if sobrantes:
            raise ErrorDeExportacion(f"El Parquet escrito no coincide con la tabla ({parcial}).")


def _literal(valor: str) -> str:
    return "'" + valor.replace("'", "''") + "'"


if __name__ == "__main__":
    raise SystemExit(main())
