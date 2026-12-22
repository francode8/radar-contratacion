"""Extractor mínimo de la F2: los contratos firmados en un año en los departamentos del alcance,
guardados como Parquet crudo de solo texto.

Uso: ``make extract`` (o ``python -m radar.extract.contratos --anio 2025``).

- Pide solo la lista blanca de ``config/alcance.yml`` y concilia con el ``count(*)`` de la API
  (``radar.extract.carga``).
- Escribe ``data/raw/contratos/fecha_extraccion=AAAA-MM-DD/contratos_AAAA.parquet``, con la
  fecha de hoy en Colombia. Repetir el mismo día reescribe solo ese archivo; cada día nuevo
  deja su propia partición, y dbt lee la más reciente.
- Todo queda como texto (``VARCHAR``): los tipos se asignan en dbt (``stg_secop__contratos``).
- Si algo falla, no queda un Parquet a medias y el de antes sigue intacto.
"""

from __future__ import annotations

import argparse
import logging
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import duckdb

from radar.alcance import Alcance, cargar_alcance
from radar.extract.carga import ErrorDeCarga, ResumenTabla, descargar_contratos
from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata

RUTA_RAW = Path(__file__).resolve().parents[3] / "data" / "raw"

# Las que usa mart_contratos_mensual (además del filtro de departamento del alcance).
COLUMNAS_NECESARIAS = (
    "id_contrato",
    "fecha_de_firma",
    "departamento",
    "modalidad_de_contratacion",
    "valor_del_contrato",
)

# Colombia no tiene horario de verano: siempre UTC−5.
_COLOMBIA = timezone(timedelta(hours=-5))


@dataclass(frozen=True)
class Extraccion:
    """El Parquet que quedó y lo que costó traerlo."""

    archivo: Path
    resumen: ResumenTabla


def hoy_en_colombia(ahora: datetime | None = None) -> date:
    """La fecha en Colombia (UTC−5). Sin ``ahora``, usa la hora actual en UTC."""
    return (ahora or datetime.now(UTC)).astimezone(_COLOMBIA).date()


def archivo_raw(raw: Path, fecha_extraccion: date, anio: int) -> Path:
    """``raw/contratos/fecha_extraccion=AAAA-MM-DD/contratos_AAAA.parquet``."""
    particion = f"fecha_extraccion={fecha_extraccion.isoformat()}"
    return raw / "contratos" / particion / f"contratos_{anio}.parquet"


def extraer_contratos(
    cliente: ClienteSocrata,
    alcance: Alcance,
    raw: Path,
    *,
    anio: int,
    fecha_extraccion: date,
) -> Extraccion:
    """Baja los contratos de ``anio`` y los deja en su partición de ``raw``.

    Falla si no hay contratos porque un Parquet vacío haría que el staging volviera a la
    extracción anterior.

    Se escribe primero ``<archivo>.parcial`` y solo al final reemplaza al archivo: si algo
    falla, se borra el ``.parcial`` y el Parquet anterior de esa partición queda intacto.
    """
    _validar_columnas(alcance)
    archivo = archivo_raw(raw, fecha_extraccion, anio)
    parcial = archivo.with_name(archivo.name + ".parcial")
    raw.mkdir(parents=True, exist_ok=True)
    try:
        # Los CSV temporales traen columnas personales de la lista blanca: no salen de raw/,
        # que no se versiona ni se publica.
        with (
            tempfile.TemporaryDirectory(dir=raw, prefix=".temporal-") as temporal,
            duckdb.connect() as con,
        ):
            resumen = descargar_contratos(
                con, cliente, alcance, Path(temporal), desde=anio, hasta=anio, completa=False
            )
            if resumen.filas == 0:
                raise ErrorDeCarga(
                    f"La API no trae contratos firmados en {anio} para los departamentos "
                    "del alcance. No se escribió nada."
                )
            archivo.parent.mkdir(parents=True, exist_ok=True)
            con.execute("COPY contratos_raw TO ? (FORMAT parquet)", [str(parcial)])
        parcial.replace(archivo)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    return Extraccion(archivo, resumen)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.extract.contratos",
        description="Baja los contratos de un año a un Parquet crudo en data/raw/ (F2).",
    )
    parser.add_argument("--anio", type=int, default=2025, help="año de firma (por defecto 2025)")
    parser.add_argument("--raw", type=Path, default=RUTA_RAW, help="carpeta raw de salida")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("radar").setLevel(logging.INFO)

    alcance = cargar_alcance()
    hoy = hoy_en_colombia()
    if not alcance.anio_desde <= args.anio <= hoy.year:
        print(
            f"Error: el año debe estar entre {alcance.anio_desde} y {hoy.year}, "
            f"y llegó {args.anio}.",
            file=sys.stderr,
        )
        return 2
    with ClienteSocrata.desde_entorno() as cliente:
        if not cliente.con_token:
            print(
                "Aviso: sin SOCRATA_APP_TOKEN la API aplica una cuota menor. "
                "Si aparece un error 429, agrega el token a .env y vuelve a correr.",
                file=sys.stderr,
            )
        try:
            extraccion = extraer_contratos(
                cliente, alcance, args.raw, anio=args.anio, fecha_extraccion=hoy
            )
        except (ErrorDeSocrata, ErrorDeCarga) as error:
            # Ninguno de los dos trae datos de las filas ni el token (ver radar.extract.carga).
            print(f"Error: {error}", file=sys.stderr)
            return 1
    resumen = extraccion.resumen
    filas = f"{resumen.filas:,}".replace(",", ".")
    segundos = f"{resumen.segundos:.1f}".replace(".", ",")
    print(
        f"Contratos de {args.anio}: {filas} filas conciliadas con la API, "
        f"{resumen.peticiones} peticiones, {segundos} s"
    )
    print(f"Parquet crudo en {extraccion.archivo}")
    return 0


def _validar_columnas(alcance: Alcance) -> None:
    """Falla antes de pedir nada si la lista blanca no trae lo que usa el mart."""
    contratos = alcance.datasets["contratos"]
    if contratos.filtro_departamento is None:
        raise ErrorDeCarga("El dataset contratos necesita filtro_departamento en el alcance.")
    necesarias = (*COLUMNAS_NECESARIAS, contratos.filtro_departamento)
    faltan = [columna for columna in dict.fromkeys(necesarias) if columna not in contratos.columnas]
    if faltan:
        raise ErrorDeCarga(
            f"Faltan columnas en la lista blanca de contratos: {', '.join(faltan)}. "
            "Sin ellas no se puede armar mart_contratos_mensual."
        )


if __name__ == "__main__":
    raise SystemExit(main())
