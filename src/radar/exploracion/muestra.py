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
import csv
import io
import json
import logging
import sys
import tempfile
import time
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from radar import __version__
from radar.alcance import Alcance, Dataset, cargar_alcance
from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata, contar_filas_csv
from radar.extract.soql import en_anio, en_lista, lotes, seleccion, todas

RUTA_MUESTRA = Path(__file__).resolve().parents[3] / "data" / "exploracion" / "muestra.duckdb"

log = logging.getLogger(__name__)

# Columnas sin las cuales no se pueden armar los cruces (además del filtro de departamento).
_NECESARIAS = {
    "contratos": ("id_contrato", "proceso_de_compra", "codigo_proveedor", "fecha_de_firma"),
    "procesos": ("id_del_portafolio",),
    "adiciones": ("id_contrato",),
    "modificaciones": ("id_contrato",),
    "proveedores": ("codigo",),
}
# Tabla dependiente → (columna de contratos con los IDs, columna del dataset que se filtra).
_CRUCES = {
    "procesos": ("proceso_de_compra", "id_del_portafolio"),
    "adiciones": ("id_contrato", "id_contrato"),
    "modificaciones": ("id_contrato", "id_contrato"),
    "proveedores": ("codigo_proveedor", "codigo"),
}


class ErrorDeMuestra(RuntimeError):
    """La muestra no se puede armar o no cuadra con la fuente."""


@dataclass(frozen=True)
class ResumenTabla:
    """Lo que costó traer una tabla: sirve para el ADR-003."""

    tabla: str
    dataset_id: str
    peticiones: int
    filas: int
    segundos: float


@dataclass(frozen=True)
class _Lote:
    """Claves que puede devolver la API para un filtro concreto."""

    numero: int
    columna: str
    claves: frozenset[str]


def descargar_muestra(
    cliente: ClienteSocrata,
    alcance: Alcance,
    base: Path,
    *,
    anio: int = 2025,
    tam_lote: int = 300,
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
        with tempfile.TemporaryDirectory(dir=base.parent, prefix=".temporal-") as temporal:
            con = duckdb.connect(str(parcial))
            try:
                resumen.append(_contratos(con, cliente, alcance, anio, Path(temporal)))
                for tabla, (origen, filtro) in _CRUCES.items():
                    ids = [
                        fila[0]
                        for fila in con.execute(f"SELECT {origen} FROM contratos_raw").fetchall()
                    ]
                    dataset = alcance.datasets[tabla]
                    resumen.append(
                        _por_lotes(con, cliente, dataset, filtro, ids, tam_lote, Path(temporal))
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
    parser.add_argument("--tam-lote", type=int, default=300, help="IDs por consulta in(...)")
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
            # Los dos errores se escriben sin datos de las filas ni el token (ver _cargar).
            print(f"Error: {error}", file=sys.stderr)
            return 1
    for tabla in resumen:
        filas = f"{tabla.filas:,}".replace(",", ".")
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


def _contratos(
    con: duckdb.DuckDBPyConnection,
    cliente: ClienteSocrata,
    alcance: Alcance,
    anio: int,
    temporal: Path,
) -> ResumenTabla:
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
    _crear_tabla(con, dataset)
    filas = _cargar(con, dataset, paginas, temporal)
    if filas != esperadas:
        raise ErrorDeMuestra(
            f"La API cuenta {esperadas} contratos, pero se descargaron {filas}. "
            "La fuente pudo cambiar durante la descarga: vuelve a correrla."
        )
    distintos = con.execute(
        "SELECT count(DISTINCT id_contrato) FROM contratos_raw "
        r"WHERE regexp_matches(id_contrato, '\S')"
    ).fetchone()[0]
    if distintos != filas:
        raise ErrorDeMuestra("La tabla contratos tiene id_contrato nulo, vacío o repetido.")
    return ResumenTabla(
        "contratos", dataset.id, cliente.peticiones - peticiones, filas, _desde(inicio)
    )


def _por_lotes(
    con: duckdb.DuckDBPyConnection,
    cliente: ClienteSocrata,
    dataset: Dataset,
    filtro: str,
    ids: Iterable[str | None],
    tam_lote: int,
    temporal: Path,
) -> ResumenTabla:
    inicio, peticiones = time.perf_counter(), cliente.peticiones
    grupos = lotes(ids, tam_lote)
    lote_s = "lote" if len(grupos) == 1 else "lotes"
    log.info("%s: %s %s de hasta %s IDs", dataset.clave, len(grupos), lote_s, tam_lote)

    _crear_tabla(con, dataset)
    filas = 0
    for numero, grupo in enumerate(grupos, start=1):
        where = en_lista(filtro, grupo)
        esperadas = cliente.contar(dataset.id, where)
        parametros = {"$select": seleccion(dataset.columnas), "$where": where}
        paginas = cliente.paginas_csv(dataset.id, parametros, incluir_vacias=True)
        lote = _Lote(numero, filtro, frozenset(grupo))
        recibidas = _cargar(con, dataset, paginas, temporal, lote)
        if recibidas != esperadas:
            raise ErrorDeMuestra(
                f"No coincide el conteo de la API para la tabla {dataset.clave}, lote {numero}."
            )
        filas += recibidas
    return ResumenTabla(
        dataset.clave, dataset.id, cliente.peticiones - peticiones, filas, _desde(inicio)
    )


def _crear_tabla(con: duckdb.DuckDBPyConnection, dataset: Dataset) -> None:
    """Crea la tabla una sola vez, incluso si no hay lotes."""
    columnas = ", ".join(f'"{columna}" VARCHAR' for columna in dataset.columnas)
    con.execute(f"CREATE TABLE {dataset.clave}_raw ({columnas})")


def _validar_encabezado(pagina: str, dataset: Dataset, ubicacion: str) -> None:
    """El CSV puede reordenar la selección, pero no omitir, añadir ni repetir columnas."""
    encabezado = next(csv.reader(io.StringIO(pagina)), [])
    if len(encabezado) != len(dataset.columnas) or set(encabezado) != set(dataset.columnas):
        raise ErrorDeMuestra(f"El encabezado no coincide con la selección de la {ubicacion}.")


def _insertar(con: duckdb.DuckDBPyConnection, tabla: str, archivo: Path, lote: _Lote | None) -> int:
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
        raise ErrorDeMuestra(f"Clave ajena a la tabla {tabla}, lote {lote.numero}.")
    return len(claves)


def _cargar(
    con: duckdb.DuckDBPyConnection,
    dataset: Dataset,
    paginas: Iterable[str],
    temporal: Path,
    lote: _Lote | None = None,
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
        raise ErrorDeMuestra(
            f"Error al cargar la tabla {dataset.clave}, {posicion}: {type(error).__name__}"
        ) from None
    return total


def _cargar_pagina(
    con: duckdb.DuckDBPyConnection,
    dataset: Dataset,
    pagina: str,
    archivo: Path,
    numero: int,
    lote: _Lote | None,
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
        raise ErrorDeMuestra(
            f"{ubicacion}: el CSV trae {leidas} filas, pero DuckDB cargó {cargadas}."
        )
    return cargadas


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
        "tablas": [asdict(tabla) for tabla in resumen],
    }
    ruta = base.with_suffix(".resumen.json")
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _borrar_base(ruta: Path) -> None:
    """Borra un archivo DuckDB y su registro de escritura (``.wal``), si existen."""
    for archivo in (ruta, ruta.with_name(ruta.name + ".wal")):
        archivo.unlink(missing_ok=True)


def _desde(inicio: float) -> float:
    return round(time.perf_counter() - inicio, 2)


if __name__ == "__main__":
    raise SystemExit(main())
