"""Exportador: los marts publicables de ``data/warehouse/radar.duckdb`` a Parquet en
``data/export/``, listos para subir a un GitHub Release y leer en Power BI.

Uso: ``make export`` (o ``python -m radar.export.parquet``), después de ``make build``.

Solo se exporta lo que cumple el **contrato de exportación** (``EXPORTABLES``): la tabla, sus
columnas y sus tipos exactos. Una columna de más o un tipo distinto hacen fallar la exportación
sin escribir nada. Un mart vacío tampoco se publica.

**Ningún dato de una persona protegida sale de aquí** (ADR-005). El contrato no deja pasar una
columna con nombres, pero no ve lo que hay dentro de las permitidas. Por eso, antes de publicar se
mira cada celda de texto, según su columna:

- Las claves, los identificadores, los enlaces, las listas cerradas y las frases de las alertas solo
  admiten su forma exacta (``FORMAS``).
- En las demás no puede haber un correo, un número de seis dígitos o más, ni el nombre completo o el
  documento de un proveedor protegido, tampoco dentro de un texto más largo, pegado a otra palabra o
  con otros signos, espacios o tildes. Un texto que sale de un seed es público (``PUBLICOS``), y hay
  columnas donde no cabe ninguno más (``SOLO_DEL_SEED``).
- El nombre y el lugar de una entidad son públicos (``DE_LA_ENTIDAD``): ahí solo se busca un correo.

Las tablas se cruzan por sus claves, así que salen todas o ninguna. Cada una se escribe a un
``.parcial`` y se relee para comprobar que es idéntica a la tabla; cuando todas están bien, se
borran las anteriores y las nuevas toman su lugar. Cada Parquet lleva en sus metadatos la fuente, la
licencia (CC BY-SA 4.0), la atribución, la versión que lo generó y la fecha de extracción.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import NamedTuple

import duckdb

from radar import __version__, rutas
from radar.avisos import mostrar_error

_RAIZ = Path(__file__).resolve().parents[3]
RUTA_WAREHOUSE = _RAIZ / "data" / "warehouse" / "radar.duckdb"
RUTA_EXPORT = _RAIZ / "data" / "export"

LICENCIA = "CC BY-SA 4.0"
ATRIBUCION = (
    "Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co"
)
PROPIA = "Radar de contratación (github.com/francode8/radar-contratacion)"
CONTRATOS = "SECOP II - Contratos Electrónicos (jbjy-vk9h)"
PROCESOS = "SECOP II - Procesos de Contratación (p6dx-8zbt)"
ADICIONES = "SECOP II - Adiciones (cb9c-h8sn)"
MODIFICACIONES = "SECOP II - Modificaciones a contratos (u8cx-r425)"
PROVEEDORES = "SECOP II - Proveedores Registrados (qmzu-gj57)"
NOMBRES_UNSPSC = "SECOP I - Procesos de Compra Pública (f789-7hwg)"
PRECIOS = "Índice de Precios al Consumidor (DANE)"
# Las de una prioridad de revisión: cada regla mira lo suyo.
DE_LAS_ALERTAS = (
    f"{CONTRATOS}, {PROCESOS}, {ADICIONES}, {MODIFICACIONES}, {PROVEEDORES}, datos.gov.co; "
    f"{PRECIOS}"
)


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
        atribucion=PROPIA,
    ),
    Exportable(
        tabla="dim_regla",
        columnas=(
            ("regla_key", "VARCHAR"),
            ("regla", "VARCHAR"),
            ("version", "INTEGER"),
            ("vigente", "BOOLEAN"),
            ("nombre", "VARCHAR"),
            ("familia", "VARCHAR"),
            ("peso", "INTEGER"),
            ("umbral", "DOUBLE"),
            ("segundo_umbral", "DOUBLE"),
            ("unidad", "VARCHAR"),
            ("descripcion", "VARCHAR"),
            ("fuente", "VARCHAR"),
            ("fuente_url", "VARCHAR"),
        ),
        orden=("regla_key",),
        fuente="Reglas propias: cada una dice de qué norma o método sale su umbral",
        atribucion=PROPIA,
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
            ("valor_contrato_constante", "DECIMAL(18,2)"),
            ("valor_extremo", "BOOLEAN"),
            ("valor_inicial_estimado", "DECIMAL(18,2)"),
            ("metodo_valor_inicial", "VARCHAR"),
            ("valor_adicionado", "DECIMAL(18,2)"),
            ("valor_pagado", "DECIMAL(18,2)"),
            ("plazo_inicial_dias", "INTEGER"),
            ("metodo_plazo_inicial", "VARCHAR"),
            ("dias_adicionados", "INTEGER"),
            ("n_modificaciones", "INTEGER"),
            ("n_oferentes", "INTEGER"),
            ("puntaje_alerta", "INTEGER"),
            ("prioridad", "VARCHAR"),
            ("reglas_aplicables", "INTEGER"),
            ("reglas_evaluadas", "INTEGER"),
            ("fecha_extraccion", "DATE"),
        ),
        orden=("fecha_firma_key", "id_contrato"),
        fuente=DE_LAS_ALERTAS,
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
    Exportable(
        tabla="fct_alertas",
        columnas=(
            ("id_contrato", "VARCHAR"),
            ("regla_key", "VARCHAR"),
            ("valor_observado", "DOUBLE"),
            ("umbral", "DOUBLE"),
            ("explicacion", "VARCHAR"),
        ),
        orden=("id_contrato", "regla_key"),
        fuente=DE_LAS_ALERTAS,
        # Con los contratos de un solo año puede no haber ninguna.
        puede_estar_vacia=True,
    ),
    Exportable(
        tabla="ind_proceso",
        columnas=(
            ("id_del_proceso", "VARCHAR"),
            ("url_proceso", "VARCHAR"),
            ("entidad_key", "VARCHAR"),
            ("modalidad_key", "VARCHAR"),
            ("fecha_publicacion_key", "INTEGER"),
            ("fecha_publicacion", "DATE"),
            ("fecha_cierre_ofertas", "DATE"),
            ("ventana_dias", "INTEGER"),
            ("n_oferentes", "INTEGER"),
        ),
        orden=("id_del_proceso",),
        fuente=f"{PROCESOS}, {CONTRATOS}, datos.gov.co",
        # Con los contratos de un solo año puede no haber ningún proceso competitivo.
        puede_estar_vacia=True,
    ),
    Exportable(
        tabla="ind_entidad_anual",
        columnas=(
            ("entidad_key", "VARCHAR"),
            ("anio", "INTEGER"),
            ("fecha_anio_key", "INTEGER"),
            ("anio_completo", "BOOLEAN"),
            ("ambito", "VARCHAR"),
            ("indicador", "VARCHAR"),
            ("medida", "VARCHAR"),
            ("unidad", "VARCHAR"),
            ("numerador", "DECIMAL(18,2)"),
            ("denominador", "DECIMAL(18,2)"),
            ("valor", "DOUBLE"),
            ("n_base", "INTEGER"),
            ("n_total", "INTEGER"),
            ("nota", "VARCHAR"),
        ),
        orden=("entidad_key", "anio", "ambito", "medida"),
        fuente=DE_LAS_ALERTAS,
    ),
    Exportable(
        tabla="dq_resultados",
        columnas=(
            ("regla", "VARCHAR"),
            ("tabla", "VARCHAR"),
            ("problema", "VARCHAR"),
            ("tratamiento", "VARCHAR"),
            ("registros", "BIGINT"),
            ("total", "BIGINT"),
            ("porcentaje", "DECIMAL(5,2)"),
            ("tope_porcentaje", "DECIMAL(5,2)"),
            ("fecha_extraccion", "DATE"),
        ),
        orden=("regla",),
        fuente=DE_LAS_ALERTAS,
    ),
)


# Lo que dicen los modelos donde falta un dato. Alguien protegido se puede llamar así en la fuente.
SIN_DATO = ("Sin información", "Sin nombre", "Sin clasificar", "No Definido")

TIPOS_DE_PROVEEDOR = "Persona jurídica|Persona natural|Consorcio o unión temporal|Sin clasificar"

# La forma exacta de las columnas que no traen texto libre: ahí no cabe nada más, ni un relleno.
# Donde solo cabe un código, uno igual al documento de alguien no es una fuga.
_CLAVE = "-1|[0-9a-f]{32}"
_ESTIMACION = "sin cambios|primera versión|adjudicado|precio base"
_PARAMETRO = (
    "noticeUID=CO1[.]NTC[.][0-9]+|isFromPublicArea=True|isModal=(true|false)|asPopupView=true"
    "|currentLanguage=es-CO|Page=login|Country=CO|SkinName=CCE"
)
# Un número de una explicación, «39.703,5». Con dos grupos de miles cabe hasta un error de captura,
# y no el documento de una persona: el de hoy tiene diez cifras, y en la fuente va sin puntos.
_N = "[0-9]{1,3}([.][0-9]{3}){0,2}(,[0-9])?"
# Lo único que dice una alerta: una frase por regla, con sus números. R10 no pesa y no tiene.
EXPLICACIONES = (
    f"Sus aumentos de valor suman el {_N} % de lo que valía al firmarse, medidos en salarios "
    f"mínimos; se revisa desde el {_N} %, porque el tope general de la Ley 80 es el 50 %[.]",
    f"Su plazo se alargó {_N} días?, el {_N} % del que tenía al firmarse [(]{_N} días?[)]; se "
    f"revisa desde el {_N} % y {_N} días?[.]",
    "Solo se presentó un proveedor, en un proceso abierto a competencia[.]",
    "Según las fechas de SECOP II, entre la primera publicación y el cierre de ofertas hubo "
    f"{_N} días? hábil(es)?; el mínimo general de esta modalidad es {_N}[.]",
    f"Se firmó por contratación directa, por [$]{_N} millones; se revisa por encima de {_N} "
    "salarios mínimos, la menor cuantía más alta que permite la ley[.]",
    f"Es parte de {_N} procesos de la misma entidad con el mismo proveedor y la misma familia de "
    f"productos, firmados en {_N} días; se revisa desde {_N}[.]",
    f"El proveedor se registró en SECOP II {_N} días? antes de firmar por [$]{_N} millones; se "
    f"revisa con menos de {_N} días? y más de {_N} salarios mínimos[.]",
    f"Vale {_N} veces la mediana de los contratos parecidos: la misma clase, el mismo tipo de "
    "contrato y el mismo tipo de proveedor[.]",
    f"El pago adelantado es el {_N} % de su valor; se revisa desde el {_N} %, porque el tope de la "
    "Ley 80 es el 50 %[.]",
)
# «tabla.columna» manda sobre «columna», cuando dos tablas usan el mismo nombre para otra cosa.
FORMAS: dict[str, str] = {
    "entidad_key": _CLAVE,
    "proveedor_key": _CLAVE,
    "modalidad_key": _CLAVE,
    "categoria_key": _CLAVE,
    "id_contrato": "CO1[.]PCCNTR[.][0-9]+",
    "identificador_modificacion": "CO1[.]CTRMOD[.][0-9]+",
    "url_proceso": (
        "https://community[.]secop[.]gov[.]co/Public/Tendering"
        rf"/(OpportunityDetail|ContractNoticeManagement)/Index\?({_PARAMETRO})(&({_PARAMETRO}))*"
    ),
    # Las dimensiones tienen una fila para cuando no se sabe.
    "clase": "[0-9]{6}|Sin información",
    "familia": "[0-9]{4}|Sin información",
    "nit_entidad": "[0-9]{1,15}|Sin información",
    "codigo_entidad": "[0-9]+|Sin información",
    "tipo_proveedor": f"{TIPOS_DE_PROVEEDOR}|Sin información",
    # Los que hay en todo el país (22-dic-2026). Las novedades de la semana los escriben tal cual.
    "estado_contrato": (
        "En ejecución|Cerrado|Modificado|Terminado|Aprobado|Enviado Proveedor|Cedido|En aprobación"
        "|Suspendido|Prorrogado|Cancelado|Borrador"
    ),
    "metodo_valor_inicial": _ESTIMACION,
    "metodo_plazo_inicial": _ESTIMACION,
    "id_del_proceso": "CO1[.]REQ[.][0-9]+",
    # Los textos de ind_entidad_anual los escribe el modelo: son estos y ninguno más.
    "ambito": (
        "Todos|Sin prestación de servicios|Sin extremos|Sin prestación de servicios ni extremos"
    ),
    "indicador": "I01|I02|I03|I04|I05|I06|I07|I08|I10|I12",
    "medida": (
        "contratos|valor|valor_constante"
        "|pct_contratos_directa|pct_valor_directa"
        "|pct_contratos_regimen_especial|pct_valor_regimen_especial"
        "|oferentes_promedio|pct_un_oferente"
        "|pct_mayor_proveedor|pct_cinco_mayores|hhi"
        "|pct_contratos_con_adicion|razon_adiciones|razon_reducciones"
        "|pct_contratos_con_dias|razon_dias"
        "|pct_contratos_diciembre|pct_valor_diciembre"
        "|pct_contratos_vispera_garantias|pct_valor_vispera_garantias"
        "|pct_competitivos_alta|pct_directos_alta"
    ),
    "unidad": "contratos|pesos|oferentes|participación|razón|puntos",
    "nota": (
        "Año sin restricción|Año incompleto|Menos de 30 contratos|Menos de 30 procesos"
        "|El denominador es cero|IPC provisional|Por privacidad"
    ),
    "regla_key": "R[0-9]{2}-[0-9]+",
    "regla": "R[0-9]{2}",
    "dim_regla.familia": "Cambios|Competencia|Proveedor|Valor|Pago|Calendario",
    "dim_regla.unidad": (
        "razón|oferentes|días hábiles|salarios mínimos|procesos|días|z robusto|día"
    ),
    "prioridad": "Alta|Media|Baja|Sin alerta|Sin firma|Solo en cifras",
    "explicacion": "|".join(EXPLICACIONES),
    "dq_resultados.regla": "[QEN][0-9]{2}",
    "dq_resultados.tabla": "contratos|modificaciones|adiciones|procesos|proveedores",
    "tratamiento": "Se marca|Se cuenta|Se normaliza|Queda nulo|Se excluye",
}

# De dónde salen los textos que son públicos sin importar quién contrata: columna exportada → tabla
# y columna. Si un proveedor protegido se llama igual, no es una fuga.
PUBLICOS: dict[str, tuple[str, str]] = {
    "modalidad": ("mapa_modalidades", "modalidad"),
    "modalidad_de_contratacion": ("mapa_modalidades", "modalidad"),
    "grupo_modalidad": ("mapa_modalidades", "grupo_modalidad"),
    "nombre_clase": ("unspsc", "nombre_clase"),
    "nombre_familia": ("unspsc", "nombre_familia"),
    "grupo": ("unspsc", "grupo"),
    "nombre_grupo": ("unspsc", "nombre_grupo"),
    "nombre_festivo": ("festivos", "nombre"),
    "dim_regla.nombre": ("reglas_alerta", "nombre"),
    "dim_regla.descripcion": ("reglas_alerta", "descripcion"),
    "dim_regla.fuente": ("reglas_alerta", "fuente"),
    "dim_regla.fuente_url": ("reglas_alerta", "fuente_url"),
    "dq_resultados.problema": ("reglas_calidad", "problema"),
}

# Las que no admiten otro texto que el de su seed, aunque no parezca de nadie.
SOLO_DEL_SEED = frozenset({"dq_resultados.problema"})

# Lo que identifica a una entidad es público, y hay entidades que también son proveedoras. Que salga
# de la entidad, y no de un proveedor, lo comprueba dbt (dim_entidad_vuelve_a_la_fuente).
DE_LA_ENTIDAD = frozenset({"nombre_entidad", "departamento", "ciudad"})


@dataclass(frozen=True)
class ResumenExportacion:
    tabla: str
    archivo: Path
    filas: int


def exportar(base: Path, salida: Path) -> list[ResumenExportacion]:
    """Exporta cada mart de ``EXPORTABLES`` a ``<salida>/<tabla>.parquet``: todos o ninguno.

    Si falla antes de reemplazarlos, quedan los de antes. Si falla en medio, puede faltar alguno,
    pero no se mezclan los de dos corridas: sus claves no cruzarían.
    """
    if not base.is_file():
        raise ErrorDeExportacion(f"no existe {base}; corre make build")
    with duckdb.connect(str(base), read_only=True) as con:
        for exportable in EXPORTABLES:
            _validar_contrato(con, exportable)
        (fecha,) = con.execute("SELECT max(fecha_extraccion) FROM main.fct_contratos").fetchone()
        protegidos = _cargar_protegidos(con)
        salida.mkdir(parents=True, exist_ok=True)
        try:
            resumen = [
                _escribir(con, tabla, salida, fecha.isoformat(), protegidos)
                for tabla in EXPORTABLES
            ]
            for tabla in resumen:
                tabla.archivo.unlink(missing_ok=True)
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
        mostrar_error(str(error))
        return 1
    except duckdb.Error as error:
        # El texto de DuckDB puede traer el valor que no pudo leer, y el registro es público.
        mostrar_error(f"no se pudo exportar ({type(error).__name__})")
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
    con: duckdb.DuckDBPyConnection,
    exportable: Exportable,
    salida: Path,
    fecha: str,
    protegidos: Protegidos,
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
    _buscar_protegidos(con, exportable, _parcial(archivo), protegidos)
    (filas,) = con.execute(f"SELECT count(*) FROM main.{tabla}").fetchone()
    return ResumenExportacion(tabla, archivo, filas)


class Protegidos(NamedTuple):
    """Lo que no puede salir, sin tildes, minúsculas, signos ni espacios."""

    # Nombres: ninguna celda puede ser igual.
    nombres: frozenset[str]
    # Documentos y nombres completos: tampoco pueden estar dentro de otro texto.
    completos: frozenset[str]


def _simple(texto: str) -> str:
    """El SQL que deja solo palabras y números, sin tildes, minúsculas ni signos.

    Es lo que no cambia entre dos formas de escribir lo mismo, y lo que compara el modelo.
    """
    return f"trim(regexp_replace(strip_accents(upper({texto})), '[^A-Z0-9]+', ' ', 'g'))"


def _junto(simple: str) -> str:
    """Sin espacios: «S.A.S.» y «SAS» son lo mismo."""
    return simple.replace(" ", "")


def _cargar_protegidos(con: duckdb.DuckDBPyConnection) -> Protegidos:
    """Los nombres y documentos de los proveedores que el modelo protege."""
    proveedores = "main.int_contratos__proveedor"
    try:
        filas = con.execute(
            f"SELECT DISTINCT {_simple('nombre')}, {_simple('documento')} "
            f"FROM {proveedores} WHERE protegido"
        ).fetchall()
    except duckdb.CatalogException:
        raise ErrorDeExportacion(
            f"La base no tiene {proveedores}, que dice qué proveedores se protegen; "
            "corre make build."
        ) from None
    nombres = {nombre for nombre, _ in filas if nombre}
    documentos = {_junto(documento) for _, documento in filas if documento}
    # Con una sola palabra larga, como «De Colombia», no es el nombre de una persona.
    completos = {_junto(n) for n in nombres if re.search("[A-Z]{3}.* .*[A-Z]{3}", n)}
    return Protegidos(frozenset(map(_junto, nombres)), frozenset(documentos | completos))


def _es_personal(columna: str, texto: str, simple: str, protegidos: Protegidos) -> bool:
    """Si el texto trae un correo, un número largo o el dato de un proveedor protegido."""
    if "@" in texto:
        return True
    if columna in DE_LA_ENTIDAD:
        return False
    junto = _junto(simple)
    if re.search("([0-9] ?){6}", simple) or junto in protegidos.nombres:
        return True
    # Letra por letra y no por palabras: a veces falta el espacio, como en «Ana PérezSAS».
    tramos = combinations(range(len(junto) + 1), 2)
    return any(junto[desde:hasta] in protegidos.completos for desde, hasta in tramos)


def _segun_columna[T](mapa: dict[str, T], tabla: str, columna: str) -> T | None:
    """Lo que dice el mapa de una columna: de la de esa tabla o, si no la nombra, de todas."""
    return mapa.get(f"{tabla}.{columna}", mapa.get(columna))


def _buscar_protegidos(
    con: duckdb.DuckDBPyConnection, exportable: Exportable, parcial: Path, protegidos: Protegidos
) -> None:
    """Falla si una celda de texto no tiene su forma o trae un dato personal.

    El mensaje dice dónde está, nunca qué dice: puede quedar en un registro público.
    """
    for columna, tipo in exportable.columnas:
        if tipo != "VARCHAR":
            continue
        forma = _segun_columna(FORMAS, exportable.tabla, columna)
        if forma:
            filtros = [f"NOT regexp_full_match({columna}, {_literal(forma)}, 'i')"]
        else:
            filtros = [f"{columna} NOT IN ({', '.join(map(_literal, SIN_DATO))})"]
        publico = _segun_columna(PUBLICOS, exportable.tabla, columna)
        if publico:
            origen, texto = publico
            # Sin los nulos: con uno en la lista, ningún texto «no está» en ella, y todos pasarían.
            filtros.append(
                f"{columna} NOT IN (SELECT {texto} FROM main.{origen} WHERE {texto} IS NOT NULL)"
            )
        if columna == "proveedor_nombre_publico":
            # La etiqueta de un protegido trae parte de su clave, que puede tener seis dígitos
            # seguidos. Si no es la suya, se mira como cualquier texto: podría ser un documento.
            filtros.append(
                f"NOT coalesce(regexp_full_match({columna}, '({TIPOS_DE_PROVEEDOR}) · .{{10}}') "
                f"AND right({columna}, 10) = upper(left(proveedor_key, 10)), false)"
            )
        textos = con.execute(
            f"SELECT {columna}, {_simple(columna)}, count(*) FROM read_parquet(?) "
            f"WHERE {' AND '.join(filtros)} GROUP BY ALL",
            [str(parcial)],
        ).fetchall()
        cerrada = forma or f"{exportable.tabla}.{columna}" in SOLO_DEL_SEED
        celdas = sum(
            cuantas
            for texto, simple, cuantas in textos
            if cerrada or _es_personal(columna, texto, simple, protegidos)
        )
        if celdas:
            if forma:
                problema = "no tiene la forma que debe tener"
                que_hacer = (
                    "si la fuente cambió cómo lo escribe (míralo en SECOP II), ajusta FORMAS en "
                    "src/radar/export/parquet.py; si no, revisa el modelo (ADR-005)"
                )
            elif cerrada:
                problema = "trae un texto que no está en su seed"
                que_hacer = "revisa el modelo (ADR-005)"
            else:
                problema = (
                    "trae un correo, un número largo, o el nombre o el documento de un proveedor "
                    "protegido"
                )
                que_hacer = "revisa el modelo (ADR-005)"
            raise ErrorDeExportacion(
                f"{exportable.tabla}.{columna} {problema} (celdas: {celdas}). No se exporta nada; "
                f"{que_hacer}."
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
