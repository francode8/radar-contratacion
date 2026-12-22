"""Descarga de las tablas a DuckDB, parte por parte y conciliada con la API.

La comparten la muestra de la F1 (``radar.exploracion.muestra``) y la extracción
(``radar.extract``). Cada parte es una consulta: una partición de contratos o un lote de IDs
(``radar.extract.unidades``). De cada una se comprueba que:
- el encabezado trae exactamente las columnas pedidas, aunque en otro orden;
- DuckDB carga tantas filas como lee el módulo ``csv``;
- cada fila es de la parte que se pidió;
- llegaron tantas filas como cuenta la API con el mismo filtro.

Las tablas quedan como ``<clave>_raw``, todas de texto (``VARCHAR``): los tipos se asignan en SQL.
Los errores y el avance nunca incluyen el contenido de las filas, los IDs ni el token.
"""

from __future__ import annotations

import csv
import io
import logging
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import duckdb

from radar.alcance import Alcance, Dataset
from radar.extract.cliente import ClienteSocrata, contar_filas_csv
from radar.extract.soql import en_lista, seleccion
from radar.extract.unidades import (
    CRUCES,
    FECHA_DE_FIRMA,
    Unidad,
    lotes_de_ids,
    particiones_de_contratos,
)

log = logging.getLogger(__name__)

TAM_LOTE = 300  # IDs por consulta in(...); con 1.000 la API responde 414 (ADR-003)
_AVANCE_CADA = 30.0  # segundos


class ErrorDeCarga(RuntimeError):
    """Los datos no se pueden cargar o no cuadran con la fuente."""


@dataclass(frozen=True)
class ResumenTabla:
    """Lo que trajo una tabla y lo que costó."""

    tabla: str
    dataset_id: str
    peticiones: int  # con los conteos y los reintentos
    filas: int
    segundos: float
    paginas: int  # respuestas CSV, también las que llegaron sin filas
    reintentos: int
    por_unidad: tuple[int, ...]  # filas de cada partición o lote, en el orden en que se piden


def exigir_columnas(alcance: Alcance, otras_de_contratos: Iterable[str] = ()) -> None:
    """Falla, antes de pedir nada, si la lista blanca no trae lo que hace falta.

    Siempre se necesitan las columnas que filtran y cruzan las tablas; ``otras_de_contratos`` son
    las que además usa quien llama.
    """
    contratos = alcance.datasets["contratos"]
    if contratos.filtro_departamento is None:
        raise ErrorDeCarga("El dataset contratos necesita filtro_departamento en el alcance.")
    origenes = [origen for origen, _ in CRUCES.values()]
    necesarias = {
        "contratos": [
            *("id_contrato", FECHA_DE_FIRMA, contratos.filtro_departamento),
            *origenes,
            *otras_de_contratos,
        ],
        **{clave: [filtro] for clave, (_, filtro) in CRUCES.items()},
    }
    for clave, columnas in necesarias.items():
        disponibles = alcance.datasets[clave].columnas
        faltan = [columna for columna in dict.fromkeys(columnas) if columna not in disponibles]
        if faltan:
            raise ErrorDeCarga(
                f"Faltan columnas en la lista blanca de {clave}: {', '.join(faltan)}. "
                "Sin ellas no se pueden cruzar las tablas o armar los marts."
            )


def descargar_contratos(
    con: duckdb.DuckDBPyConnection,
    cliente: ClienteSocrata,
    alcance: Alcance,
    temporal: Path,
    *,
    desde: int,
    hasta: int,
    completa: bool,
) -> ResumenTabla:
    """Crea y llena ``contratos_raw`` con los contratos del alcance firmados en esos años.

    ``completa`` agrega los que no tienen fecha de firma entre ``desde`` y ``hasta``, y exige que
    la suma de las particiones sea igual al ``count(*)`` de los departamentos: si una quedara por
    fuera, se nota. En los dos casos cada ``id_contrato`` debe aparecer una sola vez.
    """
    dataset = alcance.datasets["contratos"]
    unidades = particiones_de_contratos(alcance, desde, hasta, con_resto=completa)
    log.info("contratos: %s", _cuantas(len(unidades), "partición", "particiones"))
    todos = en_lista(dataset.filtro_departamento, alcance.departamentos) if completa else None
    resumen = _descargar(con, cliente, dataset, unidades, temporal, "particiones", todos)
    # dbt recorta los espacios de los IDs: aquí se comparan igual.
    distintos = con.execute(
        "SELECT count(DISTINCT trim(id_contrato)) FROM contratos_raw "
        r"WHERE regexp_matches(id_contrato, '\S')"
    ).fetchone()[0]
    if distintos != resumen.filas:
        raise ErrorDeCarga("La tabla contratos tiene id_contrato nulo, vacío o repetido.")
    return resumen


def descargar_dependiente(
    con: duckdb.DuckDBPyConnection,
    cliente: ClienteSocrata,
    alcance: Alcance,
    clave: str,
    temporal: Path,
    *,
    tam_lote: int = TAM_LOTE,
) -> ResumenTabla:
    """Crea y llena ``<clave>_raw`` con lo que cuelga de los contratos ya cargados."""
    origen, filtro = CRUCES[clave]
    ids = [fila[0] for fila in con.execute(f"SELECT {origen} FROM contratos_raw").fetchall()]
    unidades = lotes_de_ids(filtro, ids, tam_lote)
    log.info("%s: %s de hasta %s IDs", clave, _cuantas(len(unidades), "lote", "lotes"), tam_lote)
    return _descargar(con, cliente, alcance.datasets[clave], unidades, temporal, "lotes")


def _descargar(
    con: duckdb.DuckDBPyConnection,
    cliente: ClienteSocrata,
    dataset: Dataset,
    unidades: Sequence[Unidad],
    temporal: Path,
    partes: str,
    todos: str | None = None,
) -> ResumenTabla:
    """Llena ``<clave>_raw`` y concilia cada unidad; con ``todos``, también la suma."""
    inicio = ultimo_aviso = time.perf_counter()
    peticiones, reintentos = cliente.peticiones, cliente.reintentos
    cliente.nueva_descarga(dataset.id)
    _crear_tabla(con, dataset)
    paginas, por_unidad = 0, []
    for numero, unidad in enumerate(unidades, start=1):
        esperadas = cliente.contar(dataset.id, unidad.where)
        parametros = {"$select": seleccion(dataset.columnas), "$where": unidad.where}
        csvs = cliente.paginas_csv(dataset.id, parametros, incluir_vacias=True)
        recibidas, leidas = _cargar_unidad(con, dataset, csvs, temporal, unidad)
        if recibidas != esperadas:
            raise ErrorDeCarga(
                f"{dataset.clave}, {unidad.nombre}: la API cuenta {esperadas} filas, pero se "
                f"descargaron {recibidas}. La fuente pudo cambiar durante la descarga: vuelve a "
                "correrla."
            )
        paginas += leidas
        por_unidad.append(recibidas)
        ahora = time.perf_counter()
        if ahora - ultimo_aviso >= _AVANCE_CADA and numero < len(unidades):
            ultimo_aviso = ahora
            avance = f"{miles(numero)} de {miles(len(unidades))} {partes}"
            filas = _cuantas(sum(por_unidad), "fila", "filas")
            log.info("%s: %s, %s, %s", dataset.clave, avance, filas, _duracion(inicio))
    filas = sum(por_unidad)
    if todos is not None and filas != (total := cliente.contar(dataset.id, todos)):
        raise ErrorDeCarga(
            f"{dataset.clave}: las {partes} suman {filas} filas, pero la API cuenta {total} en "
            "todo el alcance. La fuente pudo cambiar durante la descarga: vuelve a correrla."
        )
    resumen = ResumenTabla(
        dataset.clave,
        dataset.id,
        peticiones=cliente.peticiones - peticiones,
        filas=filas,
        segundos=round(time.perf_counter() - inicio, 2),
        paginas=paginas,
        reintentos=cliente.reintentos - reintentos,
        por_unidad=tuple(por_unidad),
    )
    log.info(
        "%s: %s en %s, %s, %s",
        dataset.clave,
        _cuantas(filas, "fila", "filas"),
        _cuantas(paginas, "página", "páginas"),
        _cuantas(resumen.peticiones, "petición", "peticiones"),
        _duracion(inicio),
    )
    return resumen


def miles(numero: int) -> str:
    """Un entero con punto de miles: ``193.681``."""
    return f"{numero:,}".replace(",", ".")


def _cuantas(numero: int, singular: str, plural: str) -> str:
    return f"{miles(numero)} {singular if numero == 1 else plural}"


def _duracion(inicio: float) -> str:
    return f"{time.perf_counter() - inicio:.1f} s".replace(".", ",")


def _crear_tabla(con: duckdb.DuckDBPyConnection, dataset: Dataset) -> None:
    """Crea ``<clave>_raw``, toda ``VARCHAR``: también queda, vacía, si no hay nada que pedir."""
    columnas = ", ".join(f'"{columna}" VARCHAR' for columna in dataset.columnas)
    con.execute(f"CREATE TABLE {dataset.clave}_raw ({columnas})")


def _cargar_unidad(
    con: duckdb.DuckDBPyConnection,
    dataset: Dataset,
    csvs: Iterable[str],
    temporal: Path,
    unidad: Unidad,
) -> tuple[int, int]:
    """Carga las páginas de una unidad. Devuelve cuántas filas y cuántas páginas llegaron."""
    filas = paginas = 0
    archivo = temporal / f"{dataset.clave}.csv"
    try:
        # El paginador también lee el CSV y puede fallar antes de entregar la página.
        for texto in csvs:
            paginas += 1
            filas += _cargar_pagina(con, dataset, texto, archivo, unidad)
    except (csv.Error, duckdb.Error) as error:
        raise ErrorDeCarga(
            f"Error al cargar la tabla {dataset.clave}, {unidad.nombre}: {type(error).__name__}"
        ) from None
    return filas, paginas


def _cargar_pagina(
    con: duckdb.DuckDBPyConnection, dataset: Dataset, texto: str, archivo: Path, unidad: Unidad
) -> int:
    """Valida e inserta una página, sin registrar el contenido de las filas."""
    if not texto:
        # Solo se admite si al terminar ya se alcanzó el conteo de la API.
        return 0
    donde = f"{dataset.clave}, {unidad.nombre}"
    _validar_encabezado(texto, dataset, donde)
    leidas = contar_filas_csv(texto)
    if not leidas:
        return 0
    archivo.write_text(texto, encoding="utf-8")
    cargadas = _insertar(con, dataset.clave, archivo, unidad)
    if cargadas != leidas:
        raise ErrorDeCarga(f"{donde}: el CSV trae {leidas} filas, pero DuckDB cargó {cargadas}.")
    return cargadas


def _validar_encabezado(texto: str, dataset: Dataset, donde: str) -> None:
    """El CSV puede reordenar la selección, pero no omitir, añadir ni repetir columnas."""
    encabezado = next(csv.reader(io.StringIO(texto)), [])
    if len(encabezado) != len(dataset.columnas) or set(encabezado) != set(dataset.columnas):
        raise ErrorDeCarga(f"El encabezado no coincide con las columnas pedidas: {donde}.")


def _insertar(con: duckdb.DuckDBPyConnection, clave: str, archivo: Path, unidad: Unidad) -> int:
    """Inserta la página y comprueba que cada fila que leyó DuckDB sea de la unidad."""
    control = ", ".join(f'"{columna}"' for columna in unidad.control)
    filas = con.execute(
        f"INSERT INTO {clave}_raw BY NAME "
        "SELECT * FROM read_csv(?, header = true, all_varchar = true, "
        f"delim = ',', quote = '\"', escape = '\"') RETURNING {control}",
        [str(archivo)],
    ).fetchall()
    if not all(unidad.pertenece(*fila) for fila in filas):
        raise ErrorDeCarga(f"Llegó una fila ajena a la consulta: {clave}, {unidad.nombre}.")
    return len(filas)
