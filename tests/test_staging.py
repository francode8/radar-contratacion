"""Staging (``stg_secop__*``): cada columna de la fuente llega limpia, con su tipo y su nombre.

``build_sintetico`` corre ``dbt build`` una sola vez sobre la muestra sintética. ``formatos`` arma
aparte los modelos, sin pruebas de dbt, con todas las formas de escribir un dato que trae la fuente.
"""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from decimal import Decimal
from itertools import permutations
from pathlib import Path

import duckdb
import pytest
import yaml

from conftest import RAIZ
from muestra_sintetica import (
    AVISO,
    DIA,
    adicion,
    contrato,
    escribir_raw,
    modificacion,
    proceso,
    proveedor,
)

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
    "procesos": {
        "entidad": "nombre_entidad",
        "departamento_entidad": "departamento",
        "urlproceso": "url_proceso",
        "fecha_de_publicacion_del": "fecha_de_publicacion",
        "fecha_de_ultima_publicaci": "fecha_de_ultima_publicacion",
        "fecha_de_recepcion_de": "fecha_de_recepcion_de_respuestas",
        "proveedores_unicos_con": "proveedores_unicos_con_respuestas",
    },
    "adiciones": {"fecharegistro": "fecha_registro"},
    "modificaciones": {},
    "proveedores": {"codigo": "codigo_proveedor", "espyme": "es_pyme"},
}
# Las que el staging agrega a partir de otras.
DERIVADAS = {
    "contratos": dict.fromkeys(("aviso", "clase_unspsc", "unidad_de_duracion"), "VARCHAR"),
    "procesos": {"aviso": "VARCHAR"},
    "proveedores": {"tipo_contradictorio": "BOOLEAN"},
}
# El tipo de una columna sale del que publica la API, salvo en estas.
TIPOS_PROPIOS = {
    # Códigos, no cantidades: no se suman.
    **dict.fromkeys(("nit_entidad", "codigo_entidad"), "VARCHAR"),
    **dict.fromkeys(
        (
            "es_grupo",
            "es_pyme",
            "espyme",
            "habilita_pago_adelantado",
            "liquidaci_n",
            "el_contrato_puede_ser_prorrogado",
            "adjudicado",
        ),
        "BOOLEAN",
    ),
    "duraci_n_del_contrato": "BIGINT",
    "precio_base": "DECIMAL(18,2)",
    # La fuente trae valores que no caben en DECIMAL(18,2).
    "valor_modificacion": "DECIMAL(24,2)",
}


def _tipo(columna: str, en_la_fuente: str) -> str:
    if columna in TIPOS_PROPIOS:
        return TIPOS_PROPIOS[columna]
    if en_la_fuente == "number":
        return "DECIMAL(18,2)" if columna.startswith("valor_") else "BIGINT"
    return "TIMESTAMP" if en_la_fuente == "calendar_date" else "VARCHAR"


RELLENOS = [
    "No Definido",
    "no definido",
    "No Provisto",
    "Sin Descripción",
    "No Especificado",
    "N/A",
    "UNSPECIFIED",
    "  ",
    "\xa0No\xa0Definido",  # con espacios duros, que se ven igual
]
SI_NO_ESCRITOS = {"Si": True, "SI": True, "Sí": True, "No": False, "NO": False, "No Definido": None}
FINES_DE_AVISO = ("&otro=1", "#tab", '"}', "'", " ", "\xa0texto")
DURACIONES = {
    "180 Dia(s)": (180, "Días"),
    "6 Mes(es)": (6, "Meses"),
    "1 Año(s)": (1, "Años"),
    "2 Semana(s)": (2, "Semanas"),
    "8 Hora(s)": (8, "Horas"),
    "Dia(s)": (None, "Días"),
    "  180\xa0  día(s) ": (180, "Días"),
    "1 000 Dia(s)": (None, None),
    "3 Mes(es) 2 Dia(s)": (None, None),
    "diez Dia(s)": (None, None),
    "3 Mes(s)": (None, None),
    "No definido": (None, None),
}
ENTEROS = {
    "30": 30,
    " 30 ": 30,
    "30.": 30,
    "30.000000": 30,
    "-30.00": -30,
    "+30": None,
    "3e1": None,
    "30.5": None,
    "30.0000001": None,
    "1.9999999": None,
    "9223372036854775807.0": 9223372036854775807,
    "9223372036854775808": None,
    "No Definido": None,
}
FASES = {
    "Presentación de oferta": "Presentación de oferta",
    "Presentación de Observaciones": "Presentación de observaciones",
    "Clarification submission": "Presentación de aclaraciones",
    "Pré-Calificación de competidores": "Precalificación de competidores",
    "Una fase que el mapa no conoce": "Una fase que el mapa no conoce",
    "No Definido": None,
}
# Casi las cinco de la mañana del 1 de marzo en UTC es todavía 28 de febrero en Colombia.
EN_UTC = "2026-03-01T04:59:00.000"
FIRMAS = {
    "2025-03-04": datetime(2025, 3, 4),
    " 2025-03-04 ": datetime(2025, 3, 4),
    "2025-03-04 10:15": datetime(2025, 3, 4, 10, 15),
    "2025-03-04T10:15:12": datetime(2025, 3, 4, 10, 15, 12),
    "2025-03-04 10:15:12.123456": datetime(2025, 3, 4, 10, 15, 12, 123456),
    "2025-03-04T10:15:12Z": None,
    "2025-03-04 10:15-05:00": None,
    "2025/03/04": None,
}
FECHAS_DE_MODIFICACIONES = (
    "fecha_de_aprobacion",
    "fecha_creacion",
    "fecha_inicio_contrato",
    "fecha_fin_contrato",
    "fecha_version",
    "fecha_de_carga",
)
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
    ("No  Definido", "00000"): None,
    ("No\xa0Definido", "00000"): None,
    ("Cédula  de Ciudadanía", "PRUEBA00000"): None,
    # Con signos de más, el número se lee igual.
    ("Cédula de Ciudadanía", "10,000,001"): "10000001",
    ("Cédula de Ciudadanía", "10000001,"): "10000001",
    ("Cédula de Ciudadanía", "10000001/"): "10000001",
    ("Cédula de Ciudadanía", "1 0 0 0 0 0 0 1"): "10000001",
    ("Otro", "900.000.001 - 2"): "900000001",
    # Pero dos documentos en el mismo campo no se pegan, y una fecha no es un documento.
    ("Cédula de Ciudadanía", "1000001, 1000002"): None,
    ("Cédula de Ciudadanía", "1000001 1000002"): None,
    ("NIT", "900.000.001-900.000.003"): None,
    ("Cédula de Ciudadanía", "10,000,001 10,000,002"): None,
    ("Cédula de Ciudadanía", "01/02/2024"): None,
    ("Cédula de Ciudadanía", "1|0000001"): None,
    # Una cédula tiene máximo diez dígitos. Con once, sobra el último solo si es el suyo.
    ("Cédula de Ciudadanía", "10000000019"): "1000000001",
    ("Cédula de Ciudadanía", "10000000018"): "10000000018",
    ("Tarjeta de Identidad", "90000000016"): "90000000016",
    # Un documento extranjero puede llevar letras. Una cédula y un NIT, no.
    ("Otro", "abc123456x01"): "ABC123456X01",
    ("Cédula de Extranjería", "E123456"): "E123456",
    ("Otro", "AB1234"): None,
    ("Cédula de Ciudadanía", "A1234567"): None,
    ("NIT", "A90000001"): None,
    ("NIT", "ABC 123456-1-123456 D.V. 12"): None,
    # Un relleno juntaría a proveedores distintos: un solo dígito repetido, o menos de cinco.
    ("NIT", "999999999"): None,
    ("NIT", "999.999.999-4"): None,
    ("Cédula de Ciudadanía", "11111"): None,
    ("Cédula de Ciudadanía", "1234"): None,
    ("Cédula de Ciudadanía", "12345"): "12345",
    ("Cédula de Ciudadanía", "1111111112"): "1111111112",
}


def _contratos_con_formatos() -> list[dict[str, str]]:
    return [
        contrato(
            1,
            id_contrato="  CO1.PCCNTR.1  ",
            modalidad_de_contratacion=" Contratación directa ",
            proveedor_adjudicado="\xa0Proveedor  Ficticio\nS.A.S. ",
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
        *(contrato(600 + i, fecha_de_firma=texto) for i, texto in enumerate(FIRMAS)),
        contrato(700, nit_entidad="8900000017"),
        contrato(701, nit_entidad="890000001.0"),
        contrato(702, nit_entidad="8.90000001E8"),
        contrato(703, nit_entidad=" 890000001 "),
        contrato(800, codigo_de_categoria_principal="V1.980111600"),
        contrato(801, codigo_de_categoria_principal="V1.80111600\xa0"),
        contrato(802, codigo_de_categoria_principal="72141100"),
        contrato(803, codigo_de_categoria_principal="V1X72141100"),
        *(
            contrato(900 + i, urlproceso=f"{AVISO}CO1.NTC.900{fin}")
            for i, fin in enumerate(FINES_DE_AVISO)
        ),
    ]


# Cada columna tiene su propio valor. Para distinguir los cinco Sí/No hacen falta tres filas.
FILAS_DISTINTAS = {
    "contratos": [
        contrato(
            1000 + i,
            fecha_inicio_liquidacion="2025-10-01",
            fecha_fin_liquidacion="2025-11-01",
            tipodocproveedor="NIT",
            documento_proveedor="900000007",
            proveedor_adjudicado="Proveedor Ficticio S.A.S.",
            valor_pagado="3000000",
            valor_pendiente_de_pago="2000000",
            dias_adicionados="12",
            es_grupo=("Sí", "No", "No")[i],
            es_pyme=("No", "Sí", "No")[i],
            habilita_pago_adelantado=("No", "No", "Sí")[i],
            liquidaci_n=("Sí", "Sí", "No")[i],
            el_contrato_puede_ser_prorrogado=("Sí", "No", "Sí")[i],
        )
        for i in range(3)
    ],
    "procesos": [
        proceso(
            1000,
            id_contrato="CO1.PCCNTR.1001000",
            estado_resumen="Fase de ofertas",
            fecha_de_ultima_publicaci="2025-02-21",
            fecha_de_recepcion_de="2025-02-22",
            fecha_de_apertura_de_respuesta="2025-02-23",
            fecha_de_apertura_efectiva="2025-02-24",
            fecha_adjudicacion="2025-02-25",
            proveedores_invitados="5",
            proveedores_con_invitacion="4",
            respuestas_al_procedimiento="3",
            proveedores_unicos_con="2",
            numero_de_lotes="1",
        )
    ],
    "adiciones": [adicion(1, del_contrato=1, fecharegistro=EN_UTC)],
    "modificaciones": [modificacion(2, del_contrato=1, valor_modificacion="287977824202578611")],
    "proveedores": [proveedor(1, fecha_creacion=EN_UTC, tipo_empresa="Sociedad de prueba")],
}


# Dos registros del mismo día que solo difieren en una columna. Queda el primero de cada par.
EMPATES = (
    ({"departamento": "Bolívar"}, {"departamento": "Sucre"}),
    ({"tipo_empresa": "Otro"}, {"tipo_empresa": "Sociedad de prueba"}),
    ({"espyme": "NO"}, {"espyme": "SI"}),
)
ORDENES = 6


def _proveedores_empatados() -> list[dict[str, str]]:
    """Cada empate, con un tercer registro sin fecha, en los seis órdenes posibles de las filas."""
    sin_fecha = {"fecha_creacion": None, "departamento": "Antioquia"}
    casos = [orden for empate in EMPATES for orden in permutations((*empate, sin_fecha))]
    return [proveedor(100 + i, **fila) for i, orden in enumerate(casos) for fila in orden]


@pytest.fixture(scope="module")
def formatos(correr_dbt, tmp_path_factory) -> Callable[..., list[tuple]]:
    """Consulta los modelos armados con todas las formas de escribir un dato."""
    carpeta = tmp_path_factory.mktemp("formatos")
    filas = {
        "contratos": _contratos_con_formatos(),
        "procesos": [
            proceso(i, fase=fase, estado_resumen=fase) for i, fase in enumerate(FASES, start=1)
        ],
        "modificaciones": [
            modificacion(1, del_contrato=1, **dict.fromkeys(FECHAS_DE_MODIFICACIONES, EN_UTC)),
        ],
        "proveedores": [
            # Dos veces cada uno. El más viejo viene después en el 2 y antes en el 3, donde además
            # su departamento va después en orden alfabético.
            proveedor(2, fecha_creacion="2024-05-01T00:00:00.000", departamento="Bolívar"),
            proveedor(2, fecha_creacion="2020-01-01T00:00:00.000"),
            proveedor(3, fecha_creacion="2020-01-01T00:00:00.000", departamento="Sucre"),
            proveedor(3, fecha_creacion="2024-05-01T00:00:00.000", departamento="Bolívar"),
            *_proveedores_empatados(),
        ],
    }
    for tabla, distintas in FILAS_DISTINTAS.items():
        filas.setdefault(tabla, []).extend(distintas)
    escribir_raw(carpeta / "raw", filas)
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
    esperadas = {
        NOMBRES[tabla].get(columna, columna): _tipo(columna, en_la_fuente)
        for columna, en_la_fuente in alcance.datasets[tabla].tipos.items()
    }
    esperadas |= DERIVADAS.get(tabla, {})
    columnas = _consultar(build_sintetico.warehouse, f"DESCRIBE main.stg_secop__{tabla}")
    assert {c: t for c, t, *_ in columnas} == {**esperadas, "fecha_extraccion": "DATE"}


@pytest.mark.parametrize(
    ("tabla", "clave"),
    [
        ("contratos", "id_contrato"),
        ("procesos", "id_del_proceso"),
        ("adiciones", "identificador"),
        ("modificaciones", "identificador"),
        ("proveedores", "codigo"),
    ],
)
def test_cada_columna_trae_el_valor_de_su_fuente(alcance, formatos, tabla, clave):
    tipos = alcance.datasets[tabla].tipos
    filas = FILAS_DISTINTAS[tabla]
    assert len({tuple(f[c] for f in filas) for c in tipos}) == len(tipos)
    nombres = NOMBRES[tabla]
    for fila in filas:
        esperada = {"fecha_extraccion": date.fromisoformat(DIA)}
        if tabla == "proveedores":
            esperada["tipo_contradictorio"] = False
        for columna, origen in tipos.items():
            valor = fila[columna]
            tipo = _tipo(columna, origen)
            if tipo == "TIMESTAMP":
                valor = datetime.fromisoformat(valor)
                if tabla not in ("contratos", "procesos") and columna != "fecha_de_carga":
                    valor -= timedelta(hours=5)
            elif tipo == "BOOLEAN":
                valor = SI_NO_ESCRITOS[valor]
            elif tipo.startswith("DECIMAL"):
                valor = Decimal(valor)
            elif columna == "duraci_n_del_contrato":
                valor, esperada["unidad_de_duracion"] = DURACIONES[valor]
            elif tipo == "BIGINT":
                valor = int(valor)
            elif columna == "unidad_de_duracion":
                valor = "Meses"
            elif columna == "codigo_de_categoria_principal":
                valor = "80111600"
                esperada["clase_unspsc"] = "801116"
            elif columna == "urlproceso":
                esperada["aviso"] = valor.split("noticeUID=")[1].split("&")[0]
            esperada[nombres.get(columna, columna)] = valor
        ((leida,),) = formatos(
            f"SELECT registro FROM main.stg_secop__{tabla} AS registro "
            f"WHERE {nombres.get(clave, clave)} = '{fila[clave]}'"
        )
        assert leida == esperada


def test_cada_columna_con_tipo_tiene_su_prueba_de_conversion(alcance):
    """Sin ella, un valor que no se entiende quedaría nulo en el staging sin que nadie lo note."""
    conversion = {
        "TIMESTAMP": "fecha",
        "BOOLEAN": "si_no",
        "BIGINT": "entero",
        "DECIMAL(18,2)": "monto",
        "DECIMAL(24,2)": "monto_grande",
    }
    esperadas = {
        (tabla, columna, conversion[tipo])
        for tabla, dataset in alcance.datasets.items()
        for columna, en_la_fuente in dataset.tipos.items()
        if (tipo := _tipo(columna, en_la_fuente)) in conversion
    }
    # «6 Mes(es)» trae dos datos en una sola columna.
    esperadas -= {("contratos", "duraci_n_del_contrato", "entero")}
    esperadas |= {
        ("contratos", "duraci_n_del_contrato", "duracion"),
        ("contratos", "duraci_n_del_contrato", "unidad_de_duracion"),
        ("procesos", "unidad_de_duracion", "unidad_de_duracion"),
        # El NIT de la entidad solo admite dígitos.
        ("contratos", "nit_entidad", "nit"),
        ("procesos", "nit_entidad", "nit"),
    }
    archivo = RAIZ / "transform" / "models" / "staging" / "secop" / "_secop__sources.yml"
    tablas = yaml.safe_load(archivo.read_text(encoding="utf-8"))["sources"][0]["tables"]
    escritas = {
        (tabla["name"], columna["name"], prueba["convierte"]["arguments"]["tipo"])
        for tabla in tablas
        for columna in tabla.get("columns", [])
        for prueba in columna.get("data_tests", [])
        if "convierte" in prueba
    }
    assert escritas == esperadas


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
    leidas = _contratos(formatos, "fecha_de_firma", 600, len(FIRMAS))
    assert dict(zip(FIRMAS, (fecha for (fecha,) in leidas), strict=True)) == FIRMAS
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
    assert len(con_y_sin_digito) == 5
    assert {documentos[llave] for llave in con_y_sin_digito} == {"900000001"}
    assert documentos["Cédula de Ciudadanía", "10000001-4"] == "10000001"
    # Su último dígito no es el de verificación: no se toca.
    assert documentos["NIT", "9000000011"] == "9000000011"
    # El de la entidad sigue la misma regla.
    assert formatos(
        "SELECT nit_entidad FROM main.stg_secop__contratos WHERE id_contrato = 'CO1.PCCNTR.1'"
    ) == [("890000000",)]
    leidos = _contratos(formatos, "nit_entidad", 700, 4)
    assert leidos == [("890000001",), (None,), (None,), ("890000001",)]


@pytest.mark.parametrize("tipo", ["NIT", "Cédula de Ciudadanía"])
def test_una_cedula_de_diez_digitos_no_pierde_el_ultimo(formatos, tipo):
    """1000000010 termina en su propio dígito de verificación, por casualidad: es una cédula."""
    assert _documentos(formatos)[tipo, "1000000010"] == "1000000010"


def test_un_documento_que_no_lo_es_queda_nulo(formatos):
    """La fuente trae nombres y correos en ese campo: no deben pasar a las capas siguientes."""
    documentos = _documentos(formatos)
    assert documentos == DOCUMENTOS
    assert sum(documento is None for documento in documentos.values()) == 22
    assert formatos("SELECT count(*) FROM main.int_contratos__calidad WHERE q06") == [(22,)]


def test_el_estado_empieza_con_mayuscula(formatos):
    assert formatos(
        "SELECT estado_contrato, sector FROM main.stg_secop__contratos "
        "WHERE valor_del_contrato IN (100.25, 200.50) ORDER BY valor_del_contrato"
    ) == [("Terminado", "Defensa"), ("Enviado Proveedor", "Servicio Público")]


def test_el_aviso_y_la_clase_salen_de_su_columna(formatos):
    avisos = _contratos(formatos, "aviso", 900, len(FINES_DE_AVISO))
    assert avisos == [("CO1.NTC.900",)] * len(FINES_DE_AVISO)
    columnas = "aviso, codigo_unspsc, clase_unspsc"
    assert _contratos(formatos, columnas, 2, 1) == [("CO1.NTC.2", "80111600", "801116")]
    assert formatos(
        f"SELECT {columnas} FROM main.stg_secop__contratos WHERE id_contrato = 'CO1.PCCNTR.1'"
    ) == [(None, None, None)]


def test_el_codigo_unspsc_exige_prefijo_y_ocho_digitos(formatos):
    assert _contratos(formatos, "codigo_unspsc, clase_unspsc", 800, 4) == [
        (None, None),
        ("80111600", "801116"),
        (None, None),
        (None, None),
    ]


def test_la_fase_queda_en_espanol(formatos):
    """También en ``estado_resumen``, que repite la fase cuando el proceso no se ha adjudicado."""
    filas = formatos(
        "SELECT fase, estado_resumen FROM main.stg_secop__procesos "
        "WHERE id_del_proceso <> 'CO1.REQ.3001000' ORDER BY aviso"
    )
    assert dict(zip(FASES, filas, strict=True)) == {
        en_la_fuente: (fase, fase) for en_la_fuente, fase in FASES.items()
    }


def test_las_horas_en_utc_pasan_a_colombia(formatos):
    en_colombia = datetime(2026, 2, 28, 23, 59)
    sin_convertir = datetime(2026, 3, 1, 4, 59)
    assert formatos("SELECT fecha_registro FROM main.stg_secop__adiciones") == [(en_colombia,)]
    (fechas,) = formatos(
        f"SELECT {', '.join(FECHAS_DE_MODIFICACIONES)} FROM main.stg_secop__modificaciones "
        "WHERE identificador = 'MarketplaceCO5000001'"
    )
    *en_utc, fecha_de_carga = fechas
    assert en_utc == [en_colombia] * 5
    # De esta no se verificó la zona horaria: queda como viene.
    assert fecha_de_carga == sin_convertir
    assert formatos(
        "SELECT fecha_creacion FROM main.stg_secop__proveedores "
        "WHERE codigo_proveedor = '700000001'"
    ) == [(en_colombia,)]


def test_un_valor_de_modificacion_enorme_no_se_pierde(formatos):
    """Es imposible, pero es lo que dice la fuente: se marca, no se borra."""
    assert formatos(
        "SELECT valor_modificacion FROM main.stg_secop__modificaciones "
        "WHERE identificador = 'MarketplaceCO5000002'"
    ) == [(Decimal("287977824202578611.00"),)]


def test_un_proveedor_repetido_queda_una_vez(formatos):
    """Queda su primer registro, sin importar en qué orden vienen las filas."""
    assert formatos(
        "SELECT codigo_proveedor, fecha_creacion, departamento FROM main.stg_secop__proveedores "
        "WHERE codigo_proveedor IN ('700000002', '700000003') ORDER BY codigo_proveedor"
    ) == [
        ("700000002", datetime(2019, 12, 31, 19), "Atlántico"),
        ("700000003", datetime(2019, 12, 31, 19), "Sucre"),
    ]


def test_un_empate_no_depende_del_orden_de_las_filas(formatos):
    """Si dependiera, dos corridas sobre la misma foto podrían dar resultados distintos.

    Si las filas dicen tipos distintos, la que queda lo cuenta.
    """
    usual = proveedor(1)
    esperadas = [
        (
            queda["departamento"],
            queda["tipo_empresa"],
            SI_NO_ESCRITOS[queda["espyme"]],
            queda["tipo_empresa"] != usual["tipo_empresa"],
        )
        for queda in (usual | primero for primero, _ in EMPATES)
        for _ in range(ORDENES)
    ]
    assert (
        formatos(
            "SELECT departamento, tipo_empresa, es_pyme, tipo_contradictorio "
            "FROM main.stg_secop__proveedores "
            "WHERE codigo_proveedor >= '700000100' ORDER BY codigo_proveedor"
        )
        == esperadas
    )
    # Cada fila que sale queda contada: una por cada par, y dos por cada empate.
    assert formatos("SELECT registros FROM main.dq_resultados WHERE regla = 'N03'") == [
        (2 + 2 * len(esperadas),)
    ]


def test_una_modalidad_sin_definir_sigue_saliendo_en_el_mart(build_sintetico):
    """En el staging queda nula; el mart, que Power BI ya lee, la sigue llamando «No Definido»."""
    assert _consultar(
        build_sintetico.warehouse,
        "SELECT modalidad_de_contratacion FROM main.stg_secop__contratos "
        "WHERE id_contrato = 'CO1.PCCNTR.1000003'",
    ) == [(None,)]
    assert _consultar(
        build_sintetico.warehouse,
        "SELECT contratos FROM main.mart_contratos_mensual "
        "WHERE modalidad_de_contratacion = 'No Definido'",
    ) == [(1,)]
