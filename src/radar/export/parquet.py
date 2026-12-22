"""Exportador: los marts publicables de ``data/warehouse/radar.duckdb`` a Parquet en
``data/export/``, listos para subir a un GitHub Release y leer en Power BI.

Uso: ``make export`` (o ``python -m radar.export.parquet``), después de ``make build``.

Solo se exporta lo que cumple el **contrato de exportación** (``EXPORTABLES``): la tabla, sus
columnas y sus tipos exactos. Una columna de más o un tipo distinto hacen fallar la exportación
sin escribir nada. Un mart vacío tampoco se publica.

**Ningún dato de una persona protegida sale de aquí** (ADR-005). El contrato no deja pasar una
columna con nombres, pero no ve lo que hay dentro de las permitidas. Por eso, antes de publicar se
mira cada celda de texto: si es igual al nombre o al documento de un proveedor protegido, aunque
cambien los signos, los espacios o las tildes, no se exporta nada. No busca un nombre dentro de un
texto más largo: ninguna columna trae texto libre.

Las tablas se cruzan por sus claves, así que salen todas o ninguna. Cada una se escribe a un
``.parcial`` y se relee para comprobar que es idéntica a la tabla; cuando todas están bien,
reemplazan a las anteriores. Cada Parquet lleva en sus metadatos la fuente, la licencia
(CC BY-SA 4.0), la atribución, la versión que lo generó y la fecha de extracción.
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
CONTRATOS = "SECOP II - Contratos Electrónicos (jbjy-vk9h)"
PROCESOS = "SECOP II - Procesos de Contratación (p6dx-8zbt)"
ADICIONES = "SECOP II - Adiciones (cb9c-h8sn)"
MODIFICACIONES = "SECOP II - Modificaciones a contratos (u8cx-r425)"
PROVEEDORES = "SECOP II - Proveedores Registrados (qmzu-gj57)"
NOMBRES_UNSPSC = "SECOP I - Procesos de Compra Pública (f789-7hwg)"


class ErrorDeExportacion(RuntimeError):
    """Un mart no se puede exportar: no existe, está vacío o no cumple su contrato."""


@dataclass(frozen=True)
class Exportable:
    """Contrato de exportación de un mart: lo único que puede salir de él.

    Las columnas van en el orden del Parquet, con el tipo de DuckDB exacto. ``orden`` es el de las
    filas y no tiene empates: con los mismos datos, el archivo sale igual.
    """

    tabla: str
    columnas: tuple[tuple[str, str], ...]
    orden: tuple[str, ...]
    fuente: str
    atribucion: str = ATRIBUCION
    puede_estar_vacia: bool = False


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
        fuente=f"{CONTRATOS}, datos.gov.co",
    ),
    Exportable(
        tabla="dim_entidad",
        columnas=(
            ("entidad_key", "VARCHAR"),
            ("nit_entidad", "VARCHAR"),
            ("codigo_entidad", "VARCHAR"),
            ("nombre_entidad", "VARCHAR"),
            ("departamento", "VARCHAR"),
            ("ciudad", "VARCHAR"),
            ("orden", "VARCHAR"),
            ("sector", "VARCHAR"),
            ("rama", "VARCHAR"),
        ),
        orden=("nit_entidad", "codigo_entidad"),
        fuente=f"{CONTRATOS}, datos.gov.co",
    ),
    Exportable(
        tabla="dim_proveedor",
        columnas=(
            ("proveedor_key", "VARCHAR"),
            ("proveedor_nombre_publico", "VARCHAR"),
            ("tipo_proveedor", "VARCHAR"),
            ("protegido", "BOOLEAN"),
        ),
        orden=("proveedor_key",),
        fuente=f"{CONTRATOS}, {PROVEEDORES}, datos.gov.co",
    ),
    Exportable(
        tabla="dim_modalidad",
        columnas=(
            ("modalidad_key", "VARCHAR"),
            ("modalidad", "VARCHAR"),
            ("grupo_modalidad", "VARCHAR"),
        ),
        orden=("modalidad",),
        fuente=f"{CONTRATOS}, datos.gov.co",
    ),
    Exportable(
        tabla="dim_categoria",
        columnas=(
            ("categoria_key", "VARCHAR"),
            ("clase", "VARCHAR"),
            ("nombre_clase", "VARCHAR"),
            ("familia", "VARCHAR"),
            ("nombre_familia", "VARCHAR"),
            ("grupo", "VARCHAR"),
            ("nombre_grupo", "VARCHAR"),
        ),
        orden=("clase",),
        fuente=f"{CONTRATOS}, {NOMBRES_UNSPSC}, datos.gov.co",
    ),
    Exportable(
        tabla="dim_fecha",
        columnas=(
            ("fecha_key", "INTEGER"),
            ("fecha", "DATE"),
            ("anio", "INTEGER"),
            ("trimestre", "INTEGER"),
            ("mes", "INTEGER"),
            ("nombre_mes", "VARCHAR"),
            ("dia_semana", "INTEGER"),
            ("nombre_dia", "VARCHAR"),
            ("es_festivo", "BOOLEAN"),
            ("nombre_festivo", "VARCHAR"),
            ("es_dia_habil", "BOOLEAN"),
            ("es_cierre_vigencia", "BOOLEAN"),
            ("ley_garantias_directa", "BOOLEAN"),
            ("ley_garantias_convenios", "BOOLEAN"),
        ),
        orden=("fecha_key",),
        fuente="Calendario propio: festivos de ley y periodos de la Ley de Garantías",
        atribucion="Radar de contratación (github.com/francode8/radar-contratacion)",
    ),
    Exportable(
        tabla="fct_contratos",
        columnas=(
            ("id_contrato", "VARCHAR"),
            ("url_proceso", "VARCHAR"),
            ("entidad_key", "VARCHAR"),
            ("proveedor_key", "VARCHAR"),
            ("modalidad_key", "VARCHAR"),
            ("categoria_key", "VARCHAR"),
            ("fecha_firma_key", "INTEGER"),
            ("fecha_inicio_key", "INTEGER"),
            ("fecha_fin_key", "INTEGER"),
            ("fecha_firma", "DATE"),
            ("fecha_inicio", "DATE"),
            ("fecha_fin", "DATE"),
            ("estado_contrato", "VARCHAR"),
            ("tipo_de_contrato", "VARCHAR"),
            ("es_prestacion_servicios", "BOOLEAN"),
            ("valor_contrato", "DECIMAL(18,2)"),
            ("valor_inicial_estimado", "DECIMAL(18,2)"),
            ("metodo_valor_inicial", "VARCHAR"),
            ("valor_adicionado", "DECIMAL(18,2)"),
            ("valor_pagado", "DECIMAL(18,2)"),
            ("plazo_inicial_dias", "INTEGER"),
            ("metodo_plazo_inicial", "VARCHAR"),
            ("dias_adicionados", "INTEGER"),
            ("n_modificaciones", "INTEGER"),
            ("n_oferentes", "INTEGER"),
            ("fecha_extraccion", "DATE"),
        ),
        orden=("fecha_firma_key", "id_contrato"),
        fuente=f"{CONTRATOS}, {PROCESOS}, {ADICIONES}, {MODIFICACIONES}, datos.gov.co",
    ),
    Exportable(
        tabla="fct_modificaciones",
        columnas=(
            ("identificador_modificacion", "VARCHAR"),
            ("id_contrato", "VARCHAR"),
            ("fecha_aprobacion_key", "INTEGER"),
            ("fecha_aprobacion", "DATE"),
            ("orden", "INTEGER"),
            ("tipo", "VARCHAR"),
            ("valor_version", "DECIMAL(18,2)"),
            ("valor_anterior", "DECIMAL(18,2)"),
            ("cambio_valor", "DECIMAL(18,2)"),
            ("valor_imposible", "BOOLEAN"),
            ("dias_extendidos", "INTEGER"),
            ("fecha_fin_version", "DATE"),
        ),
        orden=("id_contrato", "orden"),
        fuente=f"{MODIFICACIONES}, {ADICIONES}, {CONTRATOS}, {PROCESOS}, datos.gov.co",
        # Los contratos de un solo año (ANIO=2016) pueden no tener ninguna.
        puede_estar_vacia=True,
    ),
)


# Dónde hay textos que son públicos sin importar quién contrata. Si un proveedor protegido se llama
# igual, no es una fuga: en la fuente hay personas con el nombre «Persona natural».
PUBLICOS: dict[str, tuple[str, ...]] = {
    "dim_entidad": ("nombre_entidad", "nit_entidad", "ciudad", "departamento"),
    "mapa_tipos_empresa": ("tipo_empresa", "tipo_proveedor"),
    "mapa_modalidades": ("modalidad", "grupo_modalidad"),
    "unspsc": ("nombre_clase", "nombre_familia", "nombre_grupo"),
    "festivos": ("nombre",),
}


@dataclass(frozen=True)
class ResumenExportacion:
    tabla: str
    archivo: Path
    filas: int


def exportar(base: Path, salida: Path) -> list[ResumenExportacion]:
    """Exporta cada mart de ``EXPORTABLES`` a ``<salida>/<tabla>.parquet``: todos o ninguno."""
    if not base.is_file():
        raise ErrorDeExportacion(f"no existe {base}; corre make build")
    with duckdb.connect(str(base), read_only=True) as con:
        for exportable in EXPORTABLES:
            _validar_contrato(con, exportable)
        (fecha,) = con.execute("SELECT max(fecha_extraccion) FROM main.fct_contratos").fetchone()
        _cargar_protegidos(con)
        salida.mkdir(parents=True, exist_ok=True)
        try:
            resumen = [_escribir(con, tabla, salida, fecha.isoformat()) for tabla in EXPORTABLES]
            for tabla in resumen:
                _parcial(tabla.archivo).replace(tabla.archivo)
        finally:
            for exportable in EXPORTABLES:
                _parcial(_archivo(salida, exportable)).unlink(missing_ok=True)
    return resumen


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.export.parquet",
        description="Exporta los marts publicables a Parquet en data/export/.",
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


def _archivo(salida: Path, exportable: Exportable) -> Path:
    return salida / f"{exportable.tabla}.parquet"


def _parcial(archivo: Path) -> Path:
    return archivo.with_name(archivo.name + ".parcial")


def _escribir(
    con: duckdb.DuckDBPyConnection, exportable: Exportable, salida: Path, fecha: str
) -> ResumenExportacion:
    """Escribe el ``.parcial`` de una tabla y lo comprueba. No toca el archivo publicado."""
    metadatos = {
        "fuente": exportable.fuente,
        "licencia": LICENCIA,
        "atribucion": exportable.atribucion,
        "generado_por": f"radar-contratacion {__version__}",
        "fecha_extraccion": fecha,
    }
    pares = ", ".join(f"{clave}: {_literal(valor)}" for clave, valor in metadatos.items())
    columnas = ", ".join(nombre for nombre, _ in exportable.columnas)
    tabla = exportable.tabla
    consulta = f"SELECT {columnas} FROM main.{tabla} ORDER BY {', '.join(exportable.orden)}"
    archivo = _archivo(salida, exportable)
    con.execute(
        f"COPY ({consulta}) TO ? (FORMAT parquet, COMPRESSION snappy, KV_METADATA {{{pares}}})",
        [str(_parcial(archivo))],
    )
    _verificar(con, consulta, columnas, _parcial(archivo))
    _buscar_protegidos(con, exportable, _parcial(archivo))
    (filas,) = con.execute(f"SELECT count(*) FROM main.{tabla}").fetchone()
    return ResumenExportacion(tabla, archivo, filas)


def _normalizado(texto: str) -> str:
    """El SQL que deja solo las letras y los números, sin tildes ni minúsculas.

    Es lo que no cambia entre dos formas de escribir lo mismo. Si no queda nada, es nulo.
    """
    return f"nullif(regexp_replace(strip_accents(upper({texto})), '[^A-Z0-9]+', '', 'g'), '')"


def _valores(origen: str, columnas: Sequence[str]) -> str:
    return " UNION ".join(f"SELECT {_normalizado(c)} AS valor FROM {origen}" for c in columnas)


def _cargar_protegidos(con: duckdb.DuckDBPyConnection) -> None:
    """Deja en una tabla temporal los nombres y documentos que no pueden salir.

    No cuentan los textos de ``PUBLICOS`` ni «Sin información», que es lo que dicen las dimensiones
    donde falta un dato. El nombre de una empresa que sí se muestra cuenta: si alguien protegido
    también lo lleva, el modelo tenía que protegerlo.
    """
    proveedores = "main.int_contratos__proveedor"
    publicos = [(f"main.{tabla}", columnas) for tabla, columnas in PUBLICOS.items()]
    try:
        con.execute(f"""
            CREATE TEMP TABLE protegidos AS
            ({_valores(f"{proveedores} WHERE protegido", ("nombre", "documento"))})
            EXCEPT (
                {" UNION ".join(_valores(*publico) for publico in publicos)}
                UNION SELECT {_normalizado("'Sin información'")}
            )
        """)
    except duckdb.CatalogException:
        raise ErrorDeExportacion(
            f"La base no tiene {proveedores}, que dice qué proveedores se protegen; "
            "corre make build."
        ) from None


def _buscar_protegidos(
    con: duckdb.DuckDBPyConnection, exportable: Exportable, parcial: Path
) -> None:
    """Falla si una celda de texto es el nombre o el documento de un proveedor protegido.

    El mensaje dice dónde está, nunca qué dice: puede quedar en un registro público.
    """
    for columna, tipo in exportable.columnas:
        if tipo != "VARCHAR":
            continue
        (celdas,) = con.execute(
            f"SELECT count(*) FROM read_parquet(?) "
            f"WHERE {_normalizado(columna)} IN (SELECT valor FROM protegidos)",
            [str(parcial)],
        ).fetchone()
        if celdas:
            raise ErrorDeExportacion(
                f"{exportable.tabla}.{columna} trae el nombre o el documento de un proveedor "
                f"protegido (celdas: {celdas}). No se exporta nada; revisa el modelo (ADR-005)."
            )


def _validar_contrato(con: duckdb.DuckDBPyConnection, exportable: Exportable) -> None:
    """La tabla tiene exactamente las columnas y los tipos del contrato, y trae filas."""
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
    vacia = con.execute(f"SELECT count(*) = 0 FROM main.{tabla}").fetchone()[0]
    if vacia and not exportable.puede_estar_vacia:
        raise ErrorDeExportacion(
            f"La tabla {tabla} está vacía: un mart vacío no se publica. "
            "Revisa la extracción y vuelve a correr make build."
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
