"""Fotos exportadas inventadas: la carpeta de Parquet que deja ``make export``, en pequeño."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb

from radar.export.parquet import EXPORTABLES

ANTES, AHORA = date(2026, 12, 21), date(2026, 12, 28)
TABLAS = tuple(exportable.tabla for exportable in EXPORTABLES)


def contrato(
    numero: int,
    clave: str = "a",
    estado: str | None = "En ejecución",
    valor: str = "100",
    prioridad: str = "Sin alerta",
) -> tuple:
    return (f"CO1.PCCNTR.{numero}", clave, estado, Decimal(valor), prioridad)


def modificacion(numero: int) -> tuple:
    return (f"CO1.CTRMOD.{numero}",)


def escribir_foto(
    carpeta: Path,
    dia: date,
    contratos: Iterable[tuple],
    modificaciones: Iterable[tuple] = (),
    *,
    tablas: Iterable[str] = TABLAS,
    con_alertas: bool = True,
) -> Path:
    """Un Parquet por tabla. Los dos que se comparan traen filas, y los demás solo su fecha. Sin
    alertas, el de los contratos es como los de antes de la F8: no trae la prioridad."""
    carpeta.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE fct_contratos (id_contrato VARCHAR, proveedor_key VARCHAR,"
            " estado_contrato VARCHAR, valor_contrato DECIMAL(18,2), prioridad VARCHAR,"
            " fecha_extraccion DATE)"
        )
        con.execute("CREATE TABLE fct_modificaciones (identificador_modificacion VARCHAR)")
        if filas := [(*fila, dia) for fila in contratos]:
            con.executemany("INSERT INTO fct_contratos VALUES (?, ?, ?, ?, ?, ?)", filas)
        if not con_alertas:
            con.execute("ALTER TABLE fct_contratos DROP COLUMN prioridad")
        if filas := list(modificaciones):
            con.executemany("INSERT INTO fct_modificaciones VALUES (?)", filas)
        for tabla in tablas:
            if tabla not in ("fct_contratos", "fct_modificaciones"):
                con.execute(f"CREATE TABLE {tabla} AS SELECT '{tabla}' AS nombre")
            exportar_tabla(con, tabla, carpeta, dia)
    return carpeta


def exportar_tabla(con: duckdb.DuckDBPyConnection, tabla: str, carpeta: Path, dia: date) -> None:
    """Como ``make export``: la fecha de la foto va en los metadatos del archivo."""
    con.execute(
        f"COPY {tabla} TO '{carpeta / f'{tabla}.parquet'}' "
        f"(FORMAT parquet, KV_METADATA {{fecha_extraccion: '{dia}'}})"
    )


def leer(carpeta: Path) -> dict[str, bytes]:
    """Los archivos de una foto: ``{nombre: contenido}``."""
    return {archivo.name: archivo.read_bytes() for archivo in sorted(carpeta.glob("*.parquet"))}
