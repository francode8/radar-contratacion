"""Carga de páginas CSV de la API a tablas DuckDB de solo texto, con conciliación.

La comparten la muestra de la F1 (``radar.exploracion.muestra``) y el extractor de contratos
(``radar.extract.contratos``). Cada página se valida antes de cargarla:
- el encabezado trae exactamente las columnas pedidas, aunque en otro orden;
- DuckDB carga tantas filas como lee el módulo ``csv``;
- en una carga por lotes, cada clave recibida pertenece al lote pedido.

Los errores nunca incluyen el contenido de las filas ni el token.
"""

from __future__ import annotations

import csv
import io
import logging
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import duckdb

from radar.alcance import Alcance, Dataset
from radar.extract.cliente import ClienteSocrata, contar_filas_csv
from radar.extract.soql import en_anio, en_lista, seleccion, todas

log = logging.getLogger(__name__)


class ErrorDeCarga(RuntimeError):
    """Los datos no se pueden cargar o no cuadran con la fuente."""


@dataclass(frozen=True)
class ResumenTabla:
    """Lo que costó traer una tabla: sirve para el ADR-003."""

    tabla: str
    dataset_id: str
    peticiones: int
    filas: int
    segundos: float


@dataclass(frozen=True)
class Lote:
    """Claves que puede devolver la API para un filtro concreto."""

    numero: int
    columna: str
    claves: frozenset[str]


def descargar_contratos(
    con: duckdb.DuckDBPyConnection,
    cliente: ClienteSocrata,
    alcance: Alcance,
    anio: int,
    temporal: Path,
) -> ResumenTabla:
    """Crea y llena ``contratos_raw`` con los contratos firmados en ``anio`` en el alcance.

    Concilia con la fuente: las filas cargadas y los ``id_contrato`` distintos y no vacíos
    deben ser iguales al ``count(*)`` de la API. Si no, lanza ``ErrorDeCarga``.
    """
    dataset = alcance.datasets["contratos"]
    where = todas(
        en_lista(dataset.filtro_departamento, alcance.departamentos),
        en_anio("fecha_de_firma", anio),
    )
    inicio, peticiones = time.perf_counter(), cliente.peticiones
    esperadas = cliente.contar(dataset.id, where)
    log.info("contratos: la API cuenta %s", esperadas)
    parametros = {"$select": seleccion(dataset.columnas), "$where": where}
    paginas = cliente.paginas_csv(dataset.id, parametros, incluir_vacias=True)
    crear_tabla(con, dataset)
    filas = cargar_paginas(con, dataset, paginas, temporal)
    if filas != esperadas:
        raise ErrorDeCarga(
            f"La API cuenta {esperadas} contratos, pero se descargaron {filas}. "
            "La fuente pudo cambiar durante la descarga: vuelve a correrla."
        )
    distintos = con.execute(
        "SELECT count(DISTINCT id_contrato) FROM contratos_raw "
        r"WHERE regexp_matches(id_contrato, '\S')"
    ).fetchone()[0]
    if distintos != filas:
        raise ErrorDeCarga("La tabla contratos tiene id_contrato nulo, vacío o repetido.")
    return ResumenTabla(
        "contratos", dataset.id, cliente.peticiones - peticiones, filas, segundos_desde(inicio)
    )


def crear_tabla(con: duckdb.DuckDBPyConnection, dataset: Dataset) -> None:
    """Crea ``<clave>_raw``, toda ``VARCHAR``, una sola vez, incluso si no hay lotes."""
    columnas = ", ".join(f'"{columna}" VARCHAR' for columna in dataset.columnas)
    con.execute(f"CREATE TABLE {dataset.clave}_raw ({columnas})")


def cargar_paginas(
    con: duckdb.DuckDBPyConnection,
    dataset: Dataset,
    paginas: Iterable[str],
    temporal: Path,
    lote: Lote | None = None,
) -> int:
    """Compara por página las filas que lee el módulo ``csv`` con las que carga DuckDB."""
    total = 0
    numero = 1
    archivo = temporal / f"{dataset.clave}.csv"
    try:
        # El paginador también lee el CSV y puede fallar antes de entregar la página.
        for pagina in paginas:
            total += _cargar_pagina(con, dataset, pagina, archivo, numero, lote)
            numero += 1
    except (csv.Error, duckdb.Error) as error:
        posicion = f"lote {lote.numero}" if lote else f"página {numero}"
        raise ErrorDeCarga(
            f"Error al cargar la tabla {dataset.clave}, {posicion}: {type(error).__name__}"
        ) from None
    return total


def segundos_desde(inicio: float) -> float:
    return round(time.perf_counter() - inicio, 2)


def _validar_encabezado(pagina: str, dataset: Dataset, ubicacion: str) -> None:
    """El CSV puede reordenar la selección, pero no omitir, añadir ni repetir columnas."""
    encabezado = next(csv.reader(io.StringIO(pagina)), [])
    if len(encabezado) != len(dataset.columnas) or set(encabezado) != set(dataset.columnas):
        raise ErrorDeCarga(f"El encabezado no coincide con la selección de la {ubicacion}.")


def _insertar(con: duckdb.DuckDBPyConnection, tabla: str, archivo: Path, lote: Lote | None) -> int:
    """Cuenta lo insertado en esta página y comprueba las claves que leyó DuckDB."""
    consulta = (
        f"INSERT INTO {tabla}_raw BY NAME "
        "SELECT * FROM read_csv(?, header = true, all_varchar = true, "
        "delim = ',', quote = '\"', escape = '\"')"
    )
    if lote is None:
        return con.execute(consulta, [str(archivo)]).fetchone()[0]
    claves = con.execute(f'{consulta} RETURNING "{lote.columna}"', [str(archivo)]).fetchall()
    if any(clave not in lote.claves for (clave,) in claves):
        raise ErrorDeCarga(f"Clave ajena a la tabla {tabla}, lote {lote.numero}.")
    return len(claves)


def _cargar_pagina(
    con: duckdb.DuckDBPyConnection,
    dataset: Dataset,
    pagina: str,
    archivo: Path,
    numero: int,
    lote: Lote | None,
) -> int:
    """Valida e inserta una página sin registrar el contenido de las filas."""
    if not pagina:
        # Solo se admite si al terminar ya se alcanzó el conteo de la API.
        return 0
    tabla = dataset.clave
    ubicacion = f"tabla {tabla}, lote {lote.numero}" if lote else f"tabla {tabla}"
    _validar_encabezado(pagina, dataset, f"{ubicacion}, página {numero}")
    leidas = contar_filas_csv(pagina)
    if not leidas:
        return 0
    archivo.write_text(pagina, encoding="utf-8")
    cargadas = _insertar(con, tabla, archivo, lote)
    if cargadas != leidas:
        raise ErrorDeCarga(
            f"{ubicacion}: el CSV trae {leidas} filas, pero DuckDB cargó {cargadas}."
        )
    return cargadas
