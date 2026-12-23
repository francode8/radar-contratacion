"""La foto de las cinco fuentes del alcance, como Parquet crudo de solo texto.

Uso: ``make extract`` para la foto completa en ``data/raw/``, o ``make extract ANIO=2025``
para una prueba de un año en ``data/prueba/raw/``.

Da cuatro pasos. Si uno falla, sigue la foto que había:

1. **Contrato de esquema.** Compara la lista blanca con las columnas que publican los cinco
   datasets, antes de pedir datos (``radar.extract.esquema``).
2. **Descarga conciliada.** Baja los contratos por departamento y año, y con sus IDs lo que cuelga
   de ellos (``radar.extract.carga``).
3. **Parquet y manifiesto.** Ordena cada tabla antes de escribirla: con los mismos datos, el
   archivo es idéntico byte a byte. A su lado va ``_manifiesto.json``
   (``radar.extract.manifiesto``).
4. **Publicación.** Solo con las cinco tablas completas, cada una reemplaza su partición del día:
   ``raw/<tabla>/fecha_extraccion=AAAA-MM-DD/``. Si falla a mitad y tampoco se puede devolver
   todo, lo que falta queda en ``raw/.anterior-…/`` y el error lo dice.
"""

from __future__ import annotations

import argparse
import fcntl
import logging
import os
import shutil
import sys
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import duckdb

from radar import rutas
from radar.alcance import Alcance, cargar_alcance
from radar.extract import manifiesto
from radar.extract.carga import (
    TAM_LOTE,
    ErrorDeCarga,
    ResumenTabla,
    descargar_contratos,
    descargar_dependiente,
    exigir_columnas,
    miles,
)
from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata
from radar.extract.esquema import comprobar_esquema
from radar.extract.unidades import CRUCES, particiones_de_contratos

RUTA_RAW = Path(__file__).resolve().parents[3] / "data" / "raw"
RUTA_PRUEBA = RUTA_RAW.parent / "prueba" / "raw"
TABLAS = ("contratos", *CRUCES)

# Las que usa mart_contratos_mensual, además de las que hacen falta para cruzar las tablas.
COLUMNAS_DEL_MART = ("departamento", "modalidad_de_contratacion", "valor_del_contrato")

# Colombia no tiene horario de verano: siempre UTC−5.
_COLOMBIA = timezone(timedelta(hours=-5))


def hoy_en_colombia(ahora: datetime | None = None) -> date:
    """La fecha en Colombia (UTC−5). Sin ``ahora``, usa la hora actual en UTC."""
    return (ahora or datetime.now(UTC)).astimezone(_COLOMBIA).date()


def particion(raw: Path, clave: str, fecha: date) -> Path:
    """``raw/<clave>/fecha_extraccion=AAAA-MM-DD``: así la reconoce dbt."""
    return raw / clave / f"fecha_extraccion={fecha.isoformat()}"


def extraer_foto(
    cliente: ClienteSocrata,
    alcance: Alcance,
    raw: Path,
    *,
    fecha_extraccion: date,
    anio: int | None = None,
    tam_lote: int = TAM_LOTE,
) -> dict[str, dict]:
    """Baja las cinco tablas y las deja en su partición de ``raw``. Devuelve sus manifiestos.

    Sin ``anio`` es la foto completa: los contratos firmados desde ``alcance.anio_desde`` hasta el
    año de ``fecha_extraccion`` y los que no tienen fecha de firma en ese rango. Con ``anio``, solo
    los de ese año; esa corrida de prueba no puede quedar donde ya hay una foto completa.
    """
    exigir_columnas(alcance, COLUMNAS_DEL_MART)
    completa = anio is None
    desde, hasta = (alcance.anio_desde, fecha_extraccion.year) if completa else (anio, anio)
    raw.mkdir(parents=True, exist_ok=True)
    # Los CSV, la base y los Parquet traen columnas personales de la lista blanca: hasta los
    # temporales se quedan en raw/, que no se versiona ni se publica. Si al final no se pueden
    # borrar, no es un error: la foto ya está publicada.
    with (
        _bloquear_raw(raw),
        tempfile.TemporaryDirectory(
            dir=raw, prefix=".temporal-", ignore_cleanup_errors=True
        ) as carpeta,
    ):
        if not completa:
            _exigir_que_no_haya_foto_completa(raw, anio)
        columnas_en_la_fuente = _comprobar_esquemas(cliente, alcance)
        codigo = manifiesto.version_del_codigo()
        manifiestos: dict[str, dict] = {}
        temporal = Path(carpeta)
        nuevas = {clave: temporal / "nueva" / clave for clave in TABLAS}
        with duckdb.connect(str(temporal / "foto.duckdb")) as con:
            for clave, nueva in nuevas.items():
                inicio = _ahora()
                resumen, unidades = _descargar_tabla(
                    con, cliente, alcance, clave, temporal, (desde, hasta), completa, tam_lote
                )
                archivo = _escribir_parquet(con, clave, nueva)
                dataset = alcance.datasets[clave]
                manifiestos[clave] = {
                    "dataset": clave,
                    "id": dataset.id,
                    "fecha_extraccion": fecha_extraccion.isoformat(),
                    "foto_completa": completa,
                    "alcance": {
                        "departamentos": list(alcance.departamentos),
                        "anios": [desde, hasta],
                        "tam_lote": tam_lote,
                    },
                    "resultado": {
                        "archivo": archivo.name,
                        "filas": resumen.filas,
                        "bytes": archivo.stat().st_size,
                        "sha256": manifiesto.sha256(archivo),
                        "columnas": dataset.tipos,
                        "unidades": unidades,
                    },
                    "fuente": {
                        "version": cliente.version(dataset.id),
                        "columnas": columnas_en_la_fuente[clave],
                    },
                    "corrida": {
                        "inicio": inicio,
                        "fin": _ahora(),
                        "segundos": resumen.segundos,
                        "peticiones": resumen.peticiones,
                        "paginas": resumen.paginas,
                        "reintentos": resumen.reintentos,
                        "con_token": cliente.con_token,
                        "codigo": codigo,
                    },
                }
                manifiesto.escribir(nueva, manifiestos[clave])
        _publicar(nuevas, raw, fecha_extraccion)
    return manifiestos


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.extract",
        description="Baja la foto de las cinco fuentes del alcance a Parquet crudo.",
    )
    parser.add_argument(
        "--anio",
        type=int,
        help="una prueba: solo los contratos firmados ese año y lo que cuelga de ellos",
    )
    parser.add_argument(
        "--raw",
        type=Path,
        help="carpeta de salida (por defecto, RADAR_RAW o, si falta, data/raw/ para la foto "
        "completa y data/prueba/raw/ con --anio)",
    )
    parser.add_argument(
        "--tam-lote", type=int, default=TAM_LOTE, help=f"IDs por consulta (por defecto {TAM_LOTE})"
    )
    args = parser.parse_args(argv)
    if args.raw is None:
        args.raw = rutas.desde_entorno("RADAR_RAW", RUTA_RAW if args.anio is None else RUTA_PRUEBA)
    # Solo el avance del radar: httpx registraría cada petición (con sus 300 IDs) en INFO.
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("radar").setLevel(logging.INFO)

    alcance = cargar_alcance()
    hoy = hoy_en_colombia()
    if args.anio is not None and not alcance.anio_desde <= args.anio <= hoy.year:
        rango = f"entre {alcance.anio_desde} y {hoy.year}"
        print(f"Error: el año debe estar {rango}, y llegó {args.anio}.", file=sys.stderr)
        return 2
    if args.tam_lote < 1:
        print(f"Error: --tam-lote debe ser 1 o más, y llegó {args.tam_lote}.", file=sys.stderr)
        return 2
    with ClienteSocrata.desde_entorno() as cliente:
        if not cliente.con_token:
            # En GitHub Actions, ::warning:: lo muestra en la página de la corrida.
            en_github = os.environ.get("GITHUB_ACTIONS") == "true"
            print(
                f"{'::warning::' if en_github else 'Aviso: '}Sin SOCRATA_APP_TOKEN la API aplica "
                "una cuota menor. Si aparece un error 429, agrega el token a .env o a los secrets "
                "de GitHub y vuelve a correr.",
                file=sys.stderr,
            )
        try:
            manifiestos = extraer_foto(
                cliente,
                alcance,
                args.raw,
                fecha_extraccion=hoy,
                anio=args.anio,
                tam_lote=args.tam_lote,
            )
        except (ErrorDeSocrata, ErrorDeCarga) as error:
            # Ninguno de los dos trae datos de las filas ni el token (ver radar.extract.carga).
            print(f"Error: {error}", file=sys.stderr)
            return 1
        except OSError as error:
            # Disco lleno o carpeta sin permiso. Son del sistema de archivos: no traen datos.
            print(f"Error: no se pudo escribir en {args.raw}: {error}", file=sys.stderr)
            return 1
        except duckdb.Error as error:
            # El texto de DuckDB puede traer el valor que no pudo leer, y el registro es público.
            print(
                f"Error: DuckDB no pudo armar la foto en {args.raw} ({type(error).__name__}). "
                "Revisa que haya espacio en el disco.",
                file=sys.stderr,
            )
            return 1
    cual = "Foto completa" if args.anio is None else f"Prueba de {args.anio}"
    print(f"\n{cual} del {hoy.isoformat()}, conciliada con la API:\n")
    print(_tabla_resumen(manifiestos))
    print(f"\nQuedó en {args.raw}, una carpeta por tabla, cada una con su {manifiesto.ARCHIVO}.")
    return 0


def _tabla_resumen(manifiestos: dict[str, dict]) -> str:
    """Una línea por tabla, con lo que trajo y lo que costó."""
    formato = "{:<15}{:>10}{:>10}{:>12}{:>13}{:>9}".format
    lineas = [formato("tabla", "filas", "páginas", "consultas", "reintentos", "s")]
    for clave, datos in manifiestos.items():
        corrida = datos["corrida"]
        costo = [miles(corrida[cual]) for cual in ("paginas", "peticiones", "reintentos")]
        segundos = f"{corrida['segundos']:.1f}".replace(".", ",")
        lineas.append(formato(clave, miles(datos["resultado"]["filas"]), *costo, segundos))
    return "\n".join(lineas)


@contextmanager
def _bloquear_raw(raw: Path) -> Iterator[None]:
    """Una sola extracción a la vez: dos juntas podrían mezclar sus tablas al publicar.

    El bloqueo es del sistema operativo, así que se suelta solo aunque el proceso muera.
    """
    carpeta = os.open(raw, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(carpeta, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ErrorDeCarga(
                f"Ya hay otra extracción en curso en {raw}. Espera a que termine."
            ) from None
        yield
    finally:
        os.close(carpeta)


def _exigir_que_no_haya_foto_completa(raw: Path, anio: int) -> None:
    """dbt lee la fecha más reciente: una corrida de un año taparía la foto completa, sin aviso."""
    for carpeta in sorted(raw.glob("*/fecha_extraccion=*")):
        datos = manifiesto.leer(carpeta)
        if datos is not None and datos["foto_completa"]:
            raise ErrorDeCarga(
                f"{raw} ya tiene una foto completa, la del {datos['fecha_extraccion']}, y una "
                f"corrida de un año la taparía. Usa make extract ANIO={anio}, que trabaja en "
                "data/prueba/, o indica otra carpeta con --raw."
            )


def _comprobar_esquemas(cliente: ClienteSocrata, alcance: Alcance) -> dict[str, int]:
    """Compara los cinco contratos de esquema. Devuelve cuántas columnas publica cada fuente."""
    columnas = {}
    for clave in TABLAS:
        dataset = alcance.datasets[clave]
        fuente = cliente.esquema(dataset.id)
        comprobar_esquema(dataset, fuente)
        columnas[clave] = len(fuente)
    return columnas


def _descargar_tabla(
    con: duckdb.DuckDBPyConnection,
    cliente: ClienteSocrata,
    alcance: Alcance,
    clave: str,
    temporal: Path,
    anios: tuple[int, int],
    completa: bool,
    tam_lote: int,
) -> tuple[ResumenTabla, dict[str, int] | int]:
    """Llena ``<clave>_raw``. Además del resumen, da las filas por partición o cuántos lotes."""
    if clave != "contratos":
        resumen = descargar_dependiente(con, cliente, alcance, clave, temporal, tam_lote=tam_lote)
        return resumen, len(resumen.por_unidad)
    desde, hasta = anios
    resumen = descargar_contratos(
        con, cliente, alcance, temporal, desde=desde, hasta=hasta, completa=completa
    )
    if resumen.filas == 0:
        # Un Parquet vacío haría que dbt volviera a la extracción anterior sin decirlo.
        raise ErrorDeCarga(
            f"La API no trae contratos del alcance entre {desde} y {hasta}. No se escribió nada."
        )
    particiones = particiones_de_contratos(alcance, desde, hasta, con_resto=completa)
    nombres = [unidad.nombre for unidad in particiones]
    return resumen, dict(zip(nombres, resumen.por_unidad, strict=True))


def _escribir_parquet(con: duckdb.DuckDBPyConnection, clave: str, carpeta: Path) -> Path:
    """Ordena por todas las columnas: así el orden en que llegan las filas no cambia el archivo."""
    carpeta.mkdir(parents=True)
    archivo = carpeta / f"{clave}.parquet"
    con.execute(
        f"COPY (SELECT * FROM {clave}_raw ORDER BY ALL) TO ? (FORMAT parquet)", [str(archivo)]
    )
    return archivo


def _publicar(nuevas: dict[str, Path], raw: Path, fecha: date) -> None:
    """Cambia cada partición del día por la nueva. Si un movimiento falla, deshace los hechos.

    La anterior sale entera: un Parquet viejo que quedara al lado del nuevo se sumaría a él en dbt.
    Espera fuera de la carpeta temporal, que se borra sola: si no se puede devolver, no se pierde.
    """
    anteriores = Path(tempfile.mkdtemp(dir=raw, prefix=".anterior-"))
    movimientos: list[tuple[Path, Path]] = []  # (de dónde sale, a dónde va)
    try:
        for clave, nueva in nuevas.items():
            destino = particion(raw, clave, fecha)
            destino.parent.mkdir(exist_ok=True)
            pasos = [(nueva, destino)]
            if destino.exists():
                pasos.insert(0, (destino, anteriores / clave))
            for origen, final in pasos:
                # Se anota antes de mover: un Ctrl+C puede caer entre las dos líneas.
                movimientos.append((origen, final))
                origen.rename(final)
    except BaseException as error:
        for origen, final in reversed(movimientos):
            # Si una carpeta no se puede devolver, se sigue con las demás.
            with suppress(OSError, KeyboardInterrupt):
                if not origen.exists():  # si sigue en su sitio, no alcanzó a moverse
                    final.rename(origen)
        if not all(origen.exists() for origen, _ in movimientos):
            raise ErrorDeCarga(
                "No se pudo publicar la foto ni devolver del todo la anterior. Lo que falta quedó "
                f"en {anteriores}. Vuelve a correr make extract antes de make build."
            ) from error
        with suppress(OSError):
            anteriores.rmdir()  # ya está vacía, y rmdir nunca borraría una foto
        raise
    shutil.rmtree(anteriores, ignore_errors=True)


def _ahora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
