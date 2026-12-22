"""Staging (``stg_secop__*``): cada columna de la fuente llega limpia, con su tipo y su nombre.

``build_sintetico`` corre ``dbt build`` una sola vez sobre la muestra sintética. ``formatos`` arma
aparte los modelos, sin pruebas de dbt, con todas las formas de escribir un dato que trae la fuente.
"""

from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import contrato, escribir_raw

# Las columnas que cambian de nombre: cortadas, pegadas o sin tilde en la fuente.
NOMBRES = {
    "contratos": {
        "proceso_de_compra": "id_del_portafolio",
        "urlproceso": "url_proceso",
        "codigo_de_categoria_principal": "codigo_unspsc",
        "justificacion_modalidad_de": "justificacion_modalidad",
        "tipodocproveedor": "tipo_documento_proveedor",
        "liquidaci_n": "tiene_liquidacion",
        "el_contrato_puede_ser_prorrogado": "puede_ser_prorrogado",
        "duraci_n_del_contrato": "duracion",
    },
}
# Las que el staging agrega a partir de otras.
DERIVADAS = {
    "contratos": {
        "aviso": "VARCHAR",
        "clase_unspsc": "VARCHAR",
        "unidad_de_duracion": "VARCHAR",
        "fecha_extraccion": "DATE",
    },
}
# La API publica estos códigos como número, pero no son cantidades: no se suman.
CODIGOS = {"nit_entidad", "codigo_entidad"}
SI_NO = {
    "es_grupo",
    "es_pyme",
    "habilita_pago_adelantado",
    "liquidaci_n",
    "el_contrato_puede_ser_prorrogado",
}

RELLENOS = [
    "No Definido",
    "no definido",
    "No Provisto",
    "Sin Descripción",
    "No Especificado",
    "N/A",
    "UNSPECIFIED",
    "  ",
]
SI_NO_ESCRITOS = {"Si": True, "SI": True, "Sí": True, "No": False, "NO": False, "No Definido": None}
DURACIONES = {
    "180 Dia(s)": (180, "Días"),
    "6 Mes(es)": (6, "Meses"),
    "1 Año(s)": (1, "Años"),
    "2 Semana(s)": (2, "Semanas"),
    "8 Hora(s)": (8, "Horas"),
    "Dia(s)": (None, "Días"),
    "No definido": (None, None),
}
ENTEROS = {"30": 30, "30.000000": 30, "30.5": None, "No Definido": None}
# (tipo, documento) → el documento del staging. Ninguno es de una persona ni de una empresa.
DOCUMENTOS = {
    ("NIT", "900000001"): "900000001",
    ("NIT", "9000000012"): "900000001",
    ("NIT", "900.000.001-2"): "900000001",
    ("Otro", "900000001-2"): "900000001",
    ("NIT", "9000000011"): "9000000011",
    ("Cédula de Ciudadanía", "10000001-4"): "10000001",
    ("Cédula de Ciudadanía", "10.000.001"): "10000001",
    ("NIT", "1000000010"): "1000000010",
    ("Cédula de Ciudadanía", "1000000010"): "1000000010",
    ("Pasaporte", "ab123456"): "AB123456",
    ("Pasaporte", "Persona Ficticia"): None,
    ("Cédula de Ciudadanía", "Persona Ficticia"): None,
    ("Cédula de Ciudadanía", "persona1@ejemplo.test"): None,
    ("NIT", "No Definido"): None,
    ("No Definido", "900000001"): None,
}


def _contratos_con_formatos() -> list[dict[str, str]]:
    return [
        contrato(
            1,
            id_contrato="  CO1.PCCNTR.1  ",
            modalidad_de_contratacion=" Contratación directa ",
            proveedor_adjudicado=" Proveedor  Ficticio\nS.A.S. ",
            fecha_de_firma="2025-03-31T23:59:59.999",
            valor_del_contrato="100.25",
            nit_entidad="8900000001",
            estado_contrato="terminado",
            sector="defensa",
            codigo_de_categoria_principal="UNSPECIFIED",
            urlproceso="",
        ),
        contrato(2, estado_contrato="enviado Proveedor", valor_del_contrato="200.50"),
        *(contrato(100 + i, ciudad=texto) for i, texto in enumerate(RELLENOS)),
        *(contrato(200 + i, es_pyme=texto) for i, texto in enumerate(SI_NO_ESCRITOS)),
        *(contrato(300 + i, duraci_n_del_contrato=texto) for i, texto in enumerate(DURACIONES)),
        *(
            contrato(400 + i, tipodocproveedor=tipo, documento_proveedor=documento)
            for i, (tipo, documento) in enumerate(DOCUMENTOS)
        ),
        *(contrato(500 + i, dias_adicionados=texto) for i, texto in enumerate(ENTEROS)),
    ]


@pytest.fixture(scope="module")
def formatos(correr_dbt, tmp_path_factory) -> Callable[..., list[tuple]]:
    """Consulta los modelos armados con todas las formas de escribir un dato."""
    carpeta = tmp_path_factory.mktemp("formatos")
    escribir_raw(carpeta / "raw", {"contratos": _contratos_con_formatos()})
    warehouse = carpeta / "radar.duckdb"
    resultado = correr_dbt(carpeta / "raw", warehouse, "build", "--exclude-resource-type", "test")
    assert resultado.success, resultado.exception
    return lambda sql: _consultar(warehouse, sql)


def _consultar(warehouse: Path, sql: str) -> list[tuple]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(sql).fetchall()


def _contratos(consultar: Callable, columnas: str, desde: int, cuantos: int) -> list:
    """Las ``columnas`` de los contratos ``desde``, ``desde + 1``…, en orden."""
    filas = consultar(
        f"SELECT {columnas} FROM main.stg_secop__contratos "
        f"WHERE id_contrato BETWEEN 'CO1.PCCNTR.{1_000_000 + desde}' "
        f"AND 'CO1.PCCNTR.{1_000_000 + desde + cuantos - 1}' ORDER BY id_contrato"
    )
    assert len(filas) == cuantos
    return filas


@pytest.mark.parametrize("tabla", list(NOMBRES))
def test_cada_columna_del_alcance_llega_con_su_tipo(alcance, build_sintetico, tabla):
    def tipo(columna: str, en_la_fuente: str) -> str:
        if en_la_fuente == "calendar_date":
            return "TIMESTAMP"
        if columna in SI_NO:
            return "BOOLEAN"
        if en_la_fuente == "number" and columna not in CODIGOS:
            return "DECIMAL(18,2)" if columna.startswith("valor_") else "BIGINT"
        return "BIGINT" if columna == "duraci_n_del_contrato" else "VARCHAR"

    nombres = NOMBRES[tabla]
    esperadas = {
        nombres.get(columna, columna): tipo(columna, en_la_fuente)
        for columna, en_la_fuente in alcance.datasets[tabla].tipos.items()
    }
    columnas = _consultar(build_sintetico, f"DESCRIBE main.stg_secop__{tabla}")
    assert {c: t for c, t, *_ in columnas} == {**esperadas, **DERIVADAS[tabla]}


def test_limpia_espacios(formatos):
    """Un espacio de más separaría un contrato de sus adiciones, o una modalidad de su grupo."""
    assert formatos(
        "SELECT id_contrato, modalidad_de_contratacion, proveedor_adjudicado "
        "FROM main.stg_secop__contratos WHERE valor_del_contrato = 100.25"
    ) == [("CO1.PCCNTR.1", "Contratación directa", "Proveedor Ficticio S.A.S.")]
    # Todos son directos y de marzo de 2025: en el mart son un solo grupo.
    grupos = formatos("SELECT mes, modalidad_de_contratacion FROM main.mart_contratos_mensual")
    assert grupos == [(date(2025, 3, 1), "Contratación directa")]


def test_la_firma_conserva_la_hora(formatos):
    assert formatos(
        "SELECT fecha_de_firma FROM main.stg_secop__contratos WHERE id_contrato = 'CO1.PCCNTR.1'"
    ) == [(datetime(2025, 3, 31, 23, 59, 59, 999000),)]


def test_el_relleno_queda_nulo(formatos):
    assert _contratos(formatos, "ciudad", 100, len(RELLENOS)) == [(None,)] * len(RELLENOS)


def test_si_y_no_son_booleanos(formatos):
    leidos = _contratos(formatos, "es_pyme", 200, len(SI_NO_ESCRITOS))
    assert dict(zip(SI_NO_ESCRITOS, (valor for (valor,) in leidos), strict=True)) == SI_NO_ESCRITOS


def test_duracion_se_parte_en_numero_y_unidad(formatos):
    leidas = _contratos(formatos, "duracion, unidad_de_duracion", 300, len(DURACIONES))
    assert dict(zip(DURACIONES, leidas, strict=True)) == DURACIONES


def test_un_numero_con_decimales_no_se_redondea(formatos):
    """DuckDB volvería 31 los 30,5 días. Mejor nulo: la prueba ``convierte`` lo detiene."""
    leidos = _contratos(formatos, "dias_adicionados", 500, len(ENTEROS))
    assert dict(zip(ENTEROS, (dias for (dias,) in leidos), strict=True)) == ENTEROS


def _documentos(formatos) -> dict[tuple[str, str], str | None]:
    leidos = _contratos(formatos, "documento_proveedor", 400, len(DOCUMENTOS))
    return dict(zip(DOCUMENTOS, (documento for (documento,) in leidos), strict=True))


def test_nit_sin_digito_de_verificacion(formatos):
    """El mismo NIT, con y sin su dígito, es el mismo proveedor."""
    documentos = _documentos(formatos)
    con_y_sin_digito = [llave for llave, limpio in DOCUMENTOS.items() if limpio == "900000001"]
    assert len(con_y_sin_digito) == 4
    assert {documentos[llave] for llave in con_y_sin_digito} == {"900000001"}
    assert documentos["Cédula de Ciudadanía", "10000001-4"] == "10000001"
    # Su último dígito no es el de verificación: no se toca.
    assert documentos["NIT", "9000000011"] == "9000000011"
    # El de la entidad sigue la misma regla.
    assert formatos(
        "SELECT nit_entidad FROM main.stg_secop__contratos WHERE id_contrato = 'CO1.PCCNTR.1'"
    ) == [("890000000",)]


@pytest.mark.parametrize("tipo", ["NIT", "Cédula de Ciudadanía"])
def test_una_cedula_de_diez_digitos_no_pierde_el_ultimo(formatos, tipo):
    """1000000010 termina en su propio dígito de verificación, por casualidad: es una cédula."""
    assert _documentos(formatos)[tipo, "1000000010"] == "1000000010"


def test_un_documento_que_no_lo_es_queda_nulo(formatos):
    """La fuente trae nombres y correos en ese campo: no deben pasar a las capas siguientes."""
    documentos = _documentos(formatos)
    assert documentos == DOCUMENTOS
    assert sum(documento is None for documento in documentos.values()) == 5


def test_el_estado_empieza_con_mayuscula(formatos):
    assert formatos(
        "SELECT estado_contrato, sector FROM main.stg_secop__contratos "
        "WHERE valor_del_contrato IN (100.25, 200.50) ORDER BY valor_del_contrato"
    ) == [("Terminado", "Defensa"), ("Enviado Proveedor", "Servicio Público")]


def test_el_aviso_y_la_clase_salen_de_su_columna(formatos):
    columnas = "aviso, codigo_unspsc, clase_unspsc"
    assert _contratos(formatos, columnas, 2, 1) == [("CO1.NTC.2", "80111600", "801116")]
    assert formatos(
        f"SELECT {columnas} FROM main.stg_secop__contratos WHERE id_contrato = 'CO1.PCCNTR.1'"
    ) == [(None, None, None)]


def test_una_modalidad_sin_definir_sigue_saliendo_en_el_mart(build_sintetico):
    """En el staging queda nula; el mart, que Power BI ya lee, la sigue llamando «No Definido»."""
    assert _consultar(
        build_sintetico,
        "SELECT modalidad_de_contratacion FROM main.stg_secop__contratos "
        "WHERE id_contrato = 'CO1.PCCNTR.1000003'",
    ) == [(None,)]
    assert _consultar(
        build_sintetico,
        "SELECT contratos FROM main.mart_contratos_mensual "
        "WHERE modalidad_de_contratacion = 'No Definido'",
    ) == [(1,)]
