"""Los indicadores: pesos constantes, procesos, proveedores y la tabla por entidad y año.

Cada caso es inventado y trae la cuenta hecha a mano. Los casos comparten una sola base, porque
construirla es lo que más tarda.
"""

import itertools
import json
import re
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import duckdb
import pytest

from conftest import RAIZ
from muestra_sintetica import (
    AVISO,
    DIA,
    SIN_FIRMA,
    adicion,
    contrato,
    escribir_raw,
    modificacion,
    proceso,
    proveedor,
)
from radar.export.parquet import FORMAS

UN_MILLON = "1000000"
MINIMA, DIRECTA = "Mínima cuantía", "Contratación directa"
ESPECIAL, VENTA = "Contratación régimen especial", "Enajenación de bienes con subasta"
TODOS, SIN_SERVICIOS = "Todos", "Sin prestación de servicios"
SIN_EXTREMOS, SIN_AMBOS = "Sin extremos", "Sin prestación de servicios ni extremos"
# Más de tres billones de pesos. Van dos iguales, para que ninguno pase el percentil de Q05.
ENORME = "3141592653589.79"
MODELOS = ("+ind_entidad_anual", "+dim_entidad", "+dim_modalidad", "+dim_fecha")


def _firmado(dia: str, valor: str = UN_MILLON) -> dict[str, str]:
    return {"fecha_de_firma": f"{dia}T10:15:00.000", "valor_del_contrato": valor}


PRECIOS = [
    contrato(1, **_firmado("2018-12-10")),
    contrato(2, **_firmado("2025-12-31")),
    contrato(3, **_firmado("2026-12-10")),
    contrato(4, **_firmado("2018-12-10", ENORME)),
    contrato(5, **_firmado("2018-12-10", ENORME), tipo_de_contrato="Obra"),
    contrato(6, **SIN_FIRMA),
    # Antes de 2015 no hay calendario ni índice.
    contrato(7, **_firmado("2014-12-31")),
    contrato(8, **_firmado("2018-12-10"), tipo_de_contrato="Obra"),
]


def _abierto(numero: int, **cambios: str) -> dict[str, str]:
    """Un proceso competitivo con tres oferentes, abierto del 20 al 25 de febrero."""
    en_competencia = {
        "modalidad_de_contratacion": MINIMA,
        "fecha_de_publicacion_del": "2025-02-20T17:00:00.000",
        "fecha_de_recepcion_de": "2025-02-25T09:00:00.000",
        "respuestas_al_procedimiento": "3",
        "proveedores_unicos_con": "3",
    }
    return proceso(numero, **en_competencia | cambios)


# Cada proceso es el del contrato con su mismo número. El 101 tiene además el contrato 102, y del
# 104 hay otra fase, la 904, en el mismo portafolio.
PROCESOS = [
    _abierto(101),
    proceso(103),
    _abierto(104),
    _abierto(904, id_del_portafolio="CO1.BDOS.2000104"),
    _abierto(106, fecha_de_recepcion_de="2025-02-20T18:00:00.000"),
    {**_abierto(107), "fecha_de_recepcion_de": None},
    _abierto(108, fecha_de_recepcion_de="2025-02-19T18:00:00.000"),
    _abierto(109, respuestas_al_procedimiento="0", proveedores_unicos_con="0"),
    _abierto(110),
    # Antes de 2015 no hay calendario.
    _abierto(
        111,
        fecha_de_publicacion_del="2014-08-01T09:00:00.000",
        fecha_de_recepcion_de="2014-08-04T09:00:00.000",
    ),
    # El único de 2023, y dice que no ofertó nadie.
    _abierto(
        112,
        fecha_de_publicacion_del="2023-02-20T09:00:00.000",
        fecha_de_recepcion_de="2023-02-25T09:00:00.000",
        respuestas_al_procedimiento="0",
        proveedores_unicos_con="0",
    ),
    _abierto(113, fecha_de_recepcion_de="2025-02-20T09:00:00.000"),
    # No dice su modalidad. No es una nueva: no entra, y el build sigue.
    _abierto(114, modalidad_de_contratacion="No Definido"),
    # De régimen especial: tampoco entra, aunque recibió ofertas y terminó en contrato.
    _abierto(115, modalidad_de_contratacion=ESPECIAL),
]
CON_PROCESO = [
    *(
        contrato(n, modalidad_de_contratacion=MINIMA)
        for n in (101, 104, 106, 107, 108, 109, 111, 112, 113, 114)
    ),
    contrato(
        102,
        modalidad_de_contratacion=MINIMA,
        proceso_de_compra="CO1.BDOS.2000101",
        urlproceso=f"{AVISO}CO1.NTC.101",
    ),
    contrato(103),
    # El contrato dice que es directo, y su proceso, que hubo competencia.
    contrato(110, modalidad_de_contratacion=DIRECTA),
    contrato(115, modalidad_de_contratacion=ESPECIAL),
]

_numeros = itertools.count(1001)


def _partes(entidad: int, proveedor: int = 1) -> dict[str, str]:
    return {
        "nit_entidad": str(890_000_000 + entidad),
        "codigo_entidad": str(70_000_000 + entidad),
        "documento_proveedor": str(1_000_000_000 + proveedor),
        "codigo_proveedor": str(700_000_000 + proveedor),
    }


def _varios(
    cuantos: int, entidad: int, proveedor: int = 1, valor: str = UN_MILLON, **cambios: str
) -> list[dict[str, str]]:
    """Contratos iguales de un proveedor con una entidad."""
    partes = _partes(entidad, proveedor) | cambios
    return [contrato(next(_numeros), valor_del_contrato=valor, **partes) for _ in range(cuantos)]


# Cada caso tiene una entidad propia, para que ninguno cambie la cuenta de otro. La 1 es la que trae
# contrato() si no se dice otra.
LA_DE_SIEMPRE, A_MANO, NEGATIVO, CON_29, CON_30, CAMBIOS = range(1, 7)
VISPERA, EN_CERO, SIETE_PROVEEDORES, CON_PROCESOS, PRIMERA_SEMANA, EN_NOVIEMBRE = range(7, 13)
SIN_PROVEEDOR, CON_ALTAS, DE_PERSONAS = range(13, 16)

# La cuenta a mano: 30 contratos de 2025 por 100 millones, de cuatro proveedores.
CIEN_MILLONES = [
    *_varios(10, A_MANO, proveedor=1, valor="4000000"),
    *_varios(10, A_MANO, proveedor=2, valor="3000000", modalidad_de_contratacion=ESPECIAL),
    *_varios(5, A_MANO, proveedor=3, valor="4000000", modalidad_de_contratacion=ESPECIAL),
    *_varios(3, A_MANO, proveedor=4, valor="2000000", modalidad_de_contratacion=ESPECIAL),
    *_varios(2, A_MANO, proveedor=4, valor="2000000", modalidad_de_contratacion=VENTA),
]

# Un contrato que sube un millón y dura 30 días más; uno que baja dos millones y termina diez días
# antes; uno del que no se sabe cuánto valía al firmarse; uno sin inicio, del que no se sabe cuánto
# duraba, y 27 que no cambian. Los plazos conocidos son todos de 183 días. En 2024 hay uno solo: no
# se sabe cuánto valía ni, porque hoy no dice cuándo termina, cuántos días se le agregaron.
CON_CAMBIOS = {
    "contratos": [
        contrato(
            601,
            **_partes(CAMBIOS),
            valor_del_contrato="2000000",
            fecha_de_fin_del_contrato="2025-10-04T00:00:00.000",
        ),
        contrato(
            602,
            **_partes(CAMBIOS),
            valor_del_contrato="1000000",
            fecha_de_fin_del_contrato="2025-08-25T00:00:00.000",
        ),
        contrato(603, **_partes(CAMBIOS), valor_del_contrato="1000000"),
        contrato(
            604,
            **_partes(CAMBIOS),
            valor_del_contrato="1000000",
            fecha_de_inicio_del_contrato=None,
        ),
        contrato(605, **_partes(CAMBIOS), **_firmado("2024-03-04"), fecha_de_fin_del_contrato=None),
        *_varios(27, CAMBIOS),
    ],
    "procesos": [
        proceso(601, valor_total_adjudicacion="1000000"),
        proceso(602, valor_total_adjudicacion="3000000"),
    ],
    "adiciones": [adicion(numero, numero) for numero in (601, 602, 603, 605)],
    "modificaciones": [
        modificacion(
            601,
            601,
            valor_modificacion="2000000",
            fecha_fin_contrato="2025-10-04T05:00:00.000",
            dias_extendidos="30",
        ),
        *(modificacion(numero, numero, valor_modificacion="1000000") for numero in (602, 603, 605)),
    ],
}

# Uno de un millón; uno mal escrito en la fuente, y otro que valía un millón cuando se suspendió y
# hoy está mal escrito.
CON_NEGATIVOS = {
    "contratos": [
        *_varios(1, NEGATIVO),
        *_varios(1, NEGATIVO, valor="-500000"),
        contrato(801, **_partes(NEGATIVO), valor_del_contrato="-5000000"),
    ],
    "adiciones": [adicion(801, 801, tipo="Suspensión")],
    "modificaciones": [modificacion(801, 801, valor_modificacion="1000000")],
}

# De 60 contratos, 30 servicios de dos proveedores por mitades y 30 obras que no dicen de quién son.
NADIE = {"documento_proveedor": "No Definido", "codigo_proveedor": "No Definido"}
CON_Y_SIN_PROVEEDOR = [
    *_varios(15, SIN_PROVEEDOR, proveedor=1),
    *_varios(15, SIN_PROVEEDOR, proveedor=2),
    *_varios(30, SIN_PROVEEDOR, tipo_de_contrato="Obra", **NADIE),
]

# En 2022, la contratación directa se restringió desde el 29 de enero.
EN_2022 = [
    *_varios(4, VISPERA, valor="2000000", fecha_de_firma="2022-01-01T00:00:00.000"),
    *_varios(5, VISPERA, valor="2000000", fecha_de_firma="2022-01-28T23:59:59.900"),
    *_varios(1, VISPERA, valor="2000000", fecha_de_firma="2022-01-29T00:00:00.000"),
    *_varios(13, VISPERA, fecha_de_firma="2022-06-10T09:00:00.000"),
    *_varios(1, VISPERA, fecha_de_firma="2022-11-30T23:59:59.900"),
    *_varios(3, VISPERA, valor="5000000", fecha_de_firma="2022-12-01T00:00:00.000"),
    *_varios(3, VISPERA, valor="5000000", fecha_de_firma="2022-12-31T23:59:59.900"),
]

# Treinta obras de seis proveedores por partes iguales, y otros 30 contratos de prestación de
# servicios del séptimo, que suman lo mismo.
SEIS_Y_UNO = [
    *(
        obra
        for proveedor in range(1, 7)
        for obra in _varios(5, SIETE_PROVEEDORES, proveedor, tipo_de_contrato="Obra")
    ),
    *_varios(30, SIETE_PROVEEDORES, proveedor=7),
]

# Procesos publicados en 2024 cuyos contratos se firmaron en 2025: 12 con un solo oferente, seis con
# dos, 12 con tres y uno que dice que no ofertó nadie.
OFERENTES = dict(enumerate([*["1"] * 12, *["2"] * 6, *["3"] * 12, "0"], start=701))
CON_OFERENTES = {
    "contratos": [
        contrato(numero, **_partes(CON_PROCESOS), modalidad_de_contratacion=MINIMA)
        for numero in OFERENTES
    ],
    "procesos": [
        _abierto(
            numero,
            fecha_de_publicacion_del="2024-12-10T09:00:00.000",
            fecha_de_recepcion_de="2024-12-15T09:00:00.000",
            respuestas_al_procedimiento=oferentes,
            proveedores_unicos_con=oferentes,
        )
        for numero, oferentes in OFERENTES.items()
    ],
}


# Las empresas con registro son las únicas que no están protegidas.
UNA_EMPRESA = {
    "tipodocproveedor": "NIT",
    "documento_proveedor": "900000001",
    "proveedor_adjudicado": "Proveedor Ficticio S.A.S.",
    "codigo_proveedor": "700000900",
}
SU_REGISTRO = proveedor(900, tipo_empresa="Sociedad por acciones simplificada")
# Varios competitivos seguidos con el mismo proveedor suman 3 puntos (R06). Con la mitad del pago
# por adelantado son 5 (R09), y con 4 ya es Alta. A uno directo, esos 3 se los da su valor (R05).
ADELANTADO = {"valor_de_pago_adelantado": "500000"}
DE_MIL_MILLONES_Y_MAS = {"valor": "2000000000", "valor_de_pago_adelantado": "1000000000"}


def _competitivos(entidad: int, cuantos: int, altas: int = 0, **cambios: str) -> list[dict]:
    partes = {"modalidad_de_contratacion": MINIMA} | cambios
    return [
        *_varios(altas, entidad, **partes, **ADELANTADO),
        *_varios(cuantos - altas, entidad, **partes),
    ]


# De 40 competitivos hay cuatro en Alta, y de 50 directos, uno. El de régimen especial también lo
# está: duró 100 días más, sobre 183, y vale más de cien veces la mediana de los parecidos.
CON_CUATRO_Y_UNA = {
    "contratos": [
        *_competitivos(CON_ALTAS, 40, altas=4, **UNA_EMPRESA),
        *_varios(49, CON_ALTAS, **UNA_EMPRESA),
        *_varios(1, CON_ALTAS, **UNA_EMPRESA, **DE_MIL_MILLONES_Y_MAS),
        contrato(
            901,
            **_partes(CON_ALTAS),
            modalidad_de_contratacion=ESPECIAL,
            valor_del_contrato="9000000000",
            fecha_de_fin_del_contrato="2025-12-13T00:00:00.000",
        ),
    ],
    "adiciones": [adicion(901, 901)],
    "modificaciones": [
        modificacion(
            901,
            901,
            valor_modificacion="9000000000",
            fecha_fin_contrato="2025-12-13T05:00:00.000",
            dias_extendidos="100",
        )
    ],
}

# Año → cuántos competitivos son con una persona, y cuántos de esos están en Alta. En cada año hay
# otros dos con una empresa. En 2018 hay además directos: cuatro de una persona y 30 de la empresa.
CON_PERSONAS = {2016: (0, 0), 2017: (1, 0), 2018: (4, 0), 2019: (5, 0), 2020: (6, 3), 2021: (6, 4)}
POR_ANIO = [
    *(
        fila
        for anio, (personas, altas) in CON_PERSONAS.items()
        for firma in [{"fecha_de_firma": f"{anio}-06-10T09:00:00.000"}]
        for fila in (
            *_competitivos(DE_PERSONAS, personas, altas, **firma),
            *_competitivos(DE_PERSONAS, 2, **UNA_EMPRESA, **firma),
        )
    ),
    *_varios(4, DE_PERSONAS, fecha_de_firma="2018-06-10T09:00:00.000"),
    *_varios(30, DE_PERSONAS, **UNA_EMPRESA, fecha_de_firma="2018-06-10T09:00:00.000"),
]


def _consultar(warehouse: Path, sql: str) -> list[tuple]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(sql).fetchall()


def _ejecutar(warehouse: Path, *ordenes: str) -> None:
    with duckdb.connect(str(warehouse)) as con:
        for orden in ordenes:
            con.execute(orden)


def _copia(base: Path, carpeta: Path, *danos: str) -> Path:
    """Otra base igual, con esos daños."""
    warehouse = carpeta / base.name
    shutil.copy2(base, warehouse)
    _ejecutar(warehouse, *danos)
    return warehouse


def _estados(resultado) -> dict[str, str]:
    assert resultado.result is not None, resultado.exception
    return {r.node.name: str(r.status) for r in resultado.result}


def _construir(correr_dbt, carpeta: Path, dia: str = DIA, **filas) -> Path:
    """La base con esas filas. El IPC queda hasta noviembre de 2026 aunque el seed ya traiga más
    meses: así ninguna cuenta cambia cuando se actualice."""
    raw, warehouse = carpeta / "raw", carpeta / "radar.duckdb"
    escribir_raw(raw, filas, dia)
    assert correr_dbt(raw, warehouse, "seed").success
    _ejecutar(warehouse, "DELETE FROM main.ipc WHERE mes > DATE '2026-11-01'")
    modelos = ("--select", *MODELOS, "--indirect-selection", "cautious")
    resultado = correr_dbt(raw, warehouse, "build", *modelos, "--exclude-resource-type", "seed")
    malos = {n: e for n, e in _estados(resultado).items() if e in {"fail", "error"}}
    assert resultado.success, malos
    return warehouse


def _detecta(base: Path, correr_dbt, prueba: str, dano: str) -> bool:
    """Si esa prueba de dbt encuentra el daño. Es su misma consulta, ya compilada, y sin volver a
    abrir dbt: así cada caso tarda menos de un segundo. Después, el daño se deshace."""
    (compilada,) = (correr_dbt.artefactos / "target" / "compiled").rglob(f"{prueba}.sql")
    consulta = compilada.read_text(encoding="utf-8")
    with duckdb.connect(str(base)) as con:
        assert con.execute(consulta).fetchall() == [], "ya fallaba antes del daño"
        con.execute("BEGIN")
        con.execute(dano)
        filas = con.execute(consulta).fetchall()
        con.execute("ROLLBACK")
    return bool(filas)


@pytest.fixture(scope="module")
def base(correr_dbt, tmp_path_factory) -> Path:
    """Todos los casos en una base. No se modifica: quien la dañe, usa una ``_copia``."""
    return _construir(
        correr_dbt,
        tmp_path_factory.mktemp("indicadores"),
        contratos=[
            *PRECIOS,
            *CON_PROCESO,
            *CIEN_MILLONES,
            *CON_NEGATIVOS["contratos"],
            *_varios(29, CON_29),
            *_varios(30, CON_30),
            *CON_CAMBIOS["contratos"],
            *EN_2022,
            *_varios(30, EN_CERO, valor="0"),
            *SEIS_Y_UNO,
            *CON_OFERENTES["contratos"],
            *_varios(1, EN_NOVIEMBRE, fecha_de_firma="2026-11-30T23:59:59.900"),
            *CON_Y_SIN_PROVEEDOR,
            *CON_CUATRO_Y_UNA["contratos"],
            *POR_ANIO,
        ],
        procesos=[*PROCESOS, *CON_CAMBIOS["procesos"], *CON_OFERENTES["procesos"]],
        **{
            tabla: [
                fila
                for grupo in (CON_CAMBIOS, CON_NEGATIVOS, CON_CUATRO_Y_UNA)
                for fila in grupo[tabla]
            ]
            for tabla in ("adiciones", "modificaciones")
        },
        proveedores=[SU_REGISTRO],
    )


# --- Pesos constantes y valores extremos ---------------------------------------------------------


def _precio(warehouse: Path, numero: int) -> tuple[Decimal | None, bool]:
    (fila,) = _consultar(
        warehouse,
        "SELECT valor_contrato_constante, valor_extremo FROM main.fct_contratos "
        f"WHERE id_contrato = 'CO1.PCCNTR.{1_000_000 + numero}'",
    )
    return fila


def test_pesos_constantes(base):
    """El índice pasa de 100 en diciembre de 2018 a 152,27 en diciembre de 2025, que es la base."""
    assert _precio(base, 1) == (Decimal("1522700.00"), False)
    assert _precio(base, 2) == (Decimal("1000000.00"), False)


def test_un_mes_sin_ipc_usa_el_ultimo(base):
    """1.000.000 × 152,27 ÷ 161,91, el de noviembre de 2026. El contrato no se pierde."""
    assert _precio(base, 3) == (Decimal("940460.75"), False)


def test_un_valor_enorme_no_se_desborda(base):
    assert _precio(base, 4) == _precio(base, 5) == (Decimal("4783703133621.17"), True)


@pytest.mark.parametrize("numero", [6, 7], ids=["sin firma", "antes del calendario"])
def test_sin_una_firma_en_el_calendario_no_hay_valor_constante(base, numero):
    assert _precio(base, numero) == (None, False)


@pytest.mark.parametrize(
    ("foto", "faltan"),
    [
        ("2026-12-22", []),
        ("2027-01-04", []),
        ("2027-01-10", []),
        ("2027-01-11", [date(2026, 12, 1)]),
        ("2027-02-15", [date(2026, 12, 1), date(2027, 1, 1)]),
    ],
)
def test_sabe_que_meses_faltan_en_el_ipc(base, correr_dbt, foto, faltan):
    """El índice de diciembre sale hacia el 8 de enero, y la prueba espera hasta el 11."""
    (compilada,) = (correr_dbt.artefactos / "target" / "compiled").rglob("ipc_al_dia.sql")
    with duckdb.connect(str(base)) as con:
        con.execute("BEGIN")
        con.execute("UPDATE main.fct_contratos SET fecha_extraccion = ?", [foto])
        meses = con.execute(compilada.read_text(encoding="utf-8")).fetchall()
        con.execute("ROLLBACK")
    assert [mes for (mes,) in meses] == faltan


def test_un_ipc_atrasado_avisa_y_no_detiene(base, correr_dbt, tmp_path):
    otra_foto = "UPDATE main.fct_contratos SET fecha_extraccion = DATE '2027-01-11'"
    warehouse = _copia(base, tmp_path, otra_foto)
    resultado = correr_dbt(base.parent / "raw", warehouse, "test", "--select", "ipc_al_dia")
    assert (resultado.success, _estados(resultado)) == (True, {"ipc_al_dia": "warn"})


@pytest.mark.parametrize("mes", ["2018-12-01", "2025-12-01"], ids=["el de la firma", "la base"])
def test_un_hueco_en_el_ipc_detiene_el_build(base, correr_dbt, tmp_path, mes):
    """No se usa el índice de otro mes sin decirlo: eso es solo para los que no han salido."""
    warehouse = _copia(base, tmp_path, f"DELETE FROM main.ipc WHERE mes = DATE '{mes}'")
    modelos = ("int_contratos__hechos", "fct_contratos")
    modelo = ("--select", *modelos, "--indirect-selection", "cautious")
    resultado = correr_dbt(base.parent / "raw", warehouse, "build", *modelo)
    assert not resultado.success
    assert _estados(resultado)["fct_contratos_con_valor_constante"] == "fail"


# --- I04 e I09: los procesos ---------------------------------------------------------------------


def _procesos(warehouse: Path, columna: str) -> dict[int, object]:
    """Número de cada proceso → esa columna."""
    filas = _consultar(warehouse, f"SELECT id_del_proceso, {columna} FROM main.ind_proceso")
    assert len(dict(filas)) == len(filas), "hay procesos repetidos"
    return {int(id_.removeprefix("CO1.REQ.")) - 3_000_000: valor for id_, valor in filas}


def test_ind_proceso_tiene_sus_columnas_y_tipos(base):
    columnas = _consultar(base, "DESCRIBE main.ind_proceso")
    assert [(nombre, tipo) for nombre, tipo, *_ in columnas] == [
        ("id_del_proceso", "VARCHAR"),
        ("url_proceso", "VARCHAR"),
        ("entidad_key", "VARCHAR"),
        ("modalidad_key", "VARCHAR"),
        ("fecha_publicacion_key", "INTEGER"),
        ("fecha_publicacion", "DATE"),
        ("fecha_cierre_ofertas", "DATE"),
        ("ventana_dias", "INTEGER"),
        ("n_oferentes", "INTEGER"),
    ]


def test_un_proceso_con_varios_contratos_cuenta_una_vez(base):
    del_proceso = "FROM main.int_contratos__proceso WHERE id_del_proceso = 'CO1.REQ.3000101'"
    assert _consultar(base, f"SELECT count(*) {del_proceso}") == [(2,)]
    assert 101 in _procesos(base, "n_oferentes")  # y no está repetido


def test_cada_proceso_trae_su_enlace_y_sus_fechas(base):
    del_101 = [
        _procesos(base, columna)[101]
        for columna in (
            "url_proceso",
            "fecha_publicacion_key",
            "fecha_publicacion",
            "fecha_cierre_ofertas",
        )
    ]
    assert del_101 == [f"{AVISO}CO1.NTC.101", 20250220, date(2025, 2, 20), date(2025, 2, 25)]


def test_solo_entran_procesos_competitivos_con_contrato(base):
    """Ni el 103, que es directo, ni el 115, de régimen especial, ni el 904, otra fase del 104 que
    no terminó en contrato."""
    de_estos_casos = [n for n in sorted(_procesos(base, "n_oferentes")) if n < 700]
    assert de_estos_casos == [101, 104, 106, 107, 108, 109, 110, 111, 112, 113]


def test_manda_la_modalidad_del_proceso(base):
    modalidades = _procesos(
        base,
        "(SELECT modalidad FROM main.dim_modalidad AS d "
        "WHERE d.modalidad_key = ind_proceso.modalidad_key)",
    )
    assert modalidades[110] == MINIMA


@pytest.mark.parametrize(
    ("numero", "dias"),
    [(101, 5), (106, 0), (107, None), (108, None), (113, None), (111, None)],
    ids=[
        "cinco días",
        "el mismo día",
        "sin cierre",
        "cierra antes de publicarse",
        "cierra unas horas antes",
        "se publicó antes del calendario",
    ],
)
def test_ventana_de_ofertas(base, numero, dias):
    """Del 20 de febrero a las 17:00 al 25 a las 9:00 van cinco días de calendario. Los que quedan
    sin ventana los cuenta la regla N20, y el de antes del calendario tampoco tiene año en I04."""
    assert _procesos(base, "ventana_dias")[numero] == dias


def test_cero_oferentes_es_un_dato_que_falta(base):
    """Terminó en contrato: alguien ofertó, aunque la fuente diga cero."""
    oferentes = _procesos(base, "n_oferentes")
    assert (oferentes[101], oferentes[109]) == (3, None)


@pytest.mark.parametrize(
    ("dano", "prueba"),
    [
        (
            "INSERT INTO main.ind_proceso SELECT * FROM main.ind_proceso LIMIT 1",
            "unique_ind_proceso_id_del_proceso",
        ),
        ("DELETE FROM main.ind_proceso WHERE ventana_dias = 0", "ind_proceso_esta_completo"),
        (
            "UPDATE main.int_contratos__proceso SET id_del_proceso = NULL "
            "WHERE id_del_proceso = 'CO1.REQ.3000106'",
            "ind_proceso_esta_completo",
        ),
        # La fuente cambia cómo la escribe: ya no está en el mapa, y sus procesos no entran.
        (
            f"DELETE FROM main.mapa_modalidades WHERE modalidad = '{MINIMA}'; "
            "DELETE FROM main.ind_proceso",
            "ind_proceso_esta_completo",
        ),
        ("UPDATE main.ind_proceso SET ventana_dias = -1", "entre_ind_proceso_ventana_dias__0"),
        ("UPDATE main.ind_proceso SET n_oferentes = 0", "entre_ind_proceso_n_oferentes__1"),
        ("UPDATE main.ind_proceso SET entidad_key = 'huérfana'", "ind_proceso_con_entidad"),
        ("UPDATE main.ind_proceso SET modalidad_key = 'huérfana'", "ind_proceso_con_modalidad"),
        ("UPDATE main.ind_proceso SET fecha_publicacion_key = 1", "ind_proceso_con_fecha"),
    ],
    ids=[
        "un proceso repetido",
        "falta un proceso",
        "sobra un proceso",
        "una modalidad que no se conoce",
        "ventana negativa",
        "cero oferentes",
        "entidad",
        "modalidad",
        "fecha",
    ],
)
def test_las_pruebas_de_ind_proceso_detectan_el_dano(base, correr_dbt, dano, prueba):
    assert _detecta(base, correr_dbt, prueba, dano)


# --- Los ámbitos y la participación de cada proveedor --------------------------------------------


@pytest.mark.parametrize(
    ("numero", "esperados"),
    [
        (1, {TODOS, SIN_EXTREMOS}),
        (4, {TODOS}),
        (5, {TODOS, SIN_SERVICIOS}),
        (8, {TODOS, SIN_SERVICIOS, SIN_EXTREMOS, SIN_AMBOS}),
        (6, set()),
        (7, set()),
    ],
    ids=["servicios", "servicios, extremo", "obra, extrema", "obra", "sin firma", "de 2014"],
)
def test_a_que_ambitos_pertenece_un_contrato(base, numero, esperados):
    ambitos = _consultar(
        base,
        "SELECT ambito FROM main.int_contratos__ambito "
        f"WHERE id_contrato = 'CO1.PCCNTR.{1_000_000 + numero}'",
    )
    assert sorted(ambito for (ambito,) in ambitos) == sorted(esperados)


def test_un_valor_negativo_cuenta_como_contrato_y_no_resta(base):
    """La fuente lo escribió mal (Q02). Con él, una suma daría participaciones de más de uno y una
    razón negativa, que detiene el build."""
    contratos, valor, el_constante = _consultar(
        base,
        "SELECT count(*), sum(valor), min(valor_constante) FROM main.int_contratos__ambito "
        "JOIN main.dim_entidad USING (entidad_key) "
        f"WHERE ambito = '{TODOS}' AND codigo_entidad = '{70_000_000 + NEGATIVO}'",
    )[0]
    assert (contratos, valor, el_constante) == (3, 1_000_000, 0)
    # Valían dos millones al firmarse, y uno bajó a cero: no puede bajar más de lo que valía.
    pocos = "Menos de 30 contratos"
    assert _fila(base, NEGATIVO, "razon_adiciones") == (None, 0, 2_000_000, 3, 3, pocos)
    assert _fila(base, NEGATIVO, "razon_reducciones") == (None, 1_000_000, 2_000_000, 3, 3, pocos)


def test_las_participaciones_suman_uno(base):
    """De 100 millones, 40, 30, 20 y 10."""
    participaciones = _consultar(
        base,
        "SELECT puesto, participacion FROM main.int_proveedores__participacion "
        "JOIN main.dim_entidad USING (entidad_key) "
        f"WHERE ambito = '{TODOS}' AND codigo_entidad = '{70_000_000 + A_MANO}' ORDER BY puesto",
    )
    assert participaciones == [(1, 0.4), (2, 0.3), (3, 0.2), (4, 0.1)]


@pytest.mark.parametrize(
    ("dano", "prueba"),
    [
        (
            "UPDATE main.int_proveedores__participacion SET participacion = 0.41 "
            "WHERE participacion = 0.4",
            "participaciones_suman_uno",
        ),
        (
            "UPDATE main.int_proveedores__participacion SET participacion = NULL "
            "WHERE participacion = 1",
            "participaciones_suman_uno",
        ),
        (
            "UPDATE main.int_proveedores__participacion SET participacion = 1.2 "
            "WHERE participacion = 1",
            "participacion_de_un_proveedor_entre_0_y_1",
        ),
    ],
    ids=["suman más de uno", "falta una", "una pasa de uno"],
)
def test_las_pruebas_de_participacion_detectan_el_dano(base, correr_dbt, dano, prueba):
    assert _detecta(base, correr_dbt, prueba, dano)


# --- La tabla por entidad y año: I01 a I08, I10 e I12 --------------------------------------------


class Fila(NamedTuple):
    """Lo que dice ``ind_entidad_anual`` de una medida, en una entidad, un año y un ámbito."""

    valor: float | None
    numerador: Decimal | None
    denominador: Decimal | None
    n_base: int
    n_total: int
    nota: str | None


def _fila(
    warehouse: Path, entidad: int, medida: str, anio: int = 2025, ambito: str = TODOS
) -> Fila:
    (fila,) = _consultar(
        warehouse,
        f"SELECT {', '.join(Fila._fields)} FROM main.ind_entidad_anual "
        "JOIN main.dim_entidad USING (entidad_key) "
        f"WHERE codigo_entidad = '{70_000_000 + entidad}' AND anio = {anio} "
        f"AND medida = '{medida}' AND ambito = '{ambito}'",
    )
    return Fila(*fila)


def _valores(warehouse: Path, entidad: int, *medidas: str, **casilla) -> list[float | None]:
    return [_fila(warehouse, entidad, medida, **casilla).valor for medida in medidas]


def test_ind_entidad_anual_tiene_sus_columnas_y_tipos(base):
    columnas = _consultar(base, "DESCRIBE main.ind_entidad_anual")
    assert [(nombre, tipo) for nombre, tipo, *_ in columnas] == [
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
    ]


@pytest.mark.parametrize("columna", ["ambito", "indicador", "medida", "unidad", "nota"])
def test_la_exportacion_admite_justo_lo_que_dice_la_tabla(base, columna):
    """Si falta un texto en su lista, la publicación se detiene. Si sobra, nadie lo dice."""
    textos = _consultar(
        base,
        f"SELECT DISTINCT {columna} FROM main.ind_entidad_anual WHERE {columna} IS NOT NULL",
    )
    assert sorted(texto for (texto,) in textos) == sorted(FORMAS[columna].split("|"))


def _fichas() -> dict[str, str]:
    """La ficha de cada indicador en la documentación: ``{"I01": texto}``."""
    texto = (RAIZ / "docs" / "indicadores.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^### (I\d\d) · (.+?)(?=^##|\Z)", texto, flags=re.M | re.S))


def test_cada_medida_tiene_su_ficha(base):
    """La ficha explica sus medidas, en una tabla, y no una que ya no exista."""
    del_modelo: dict[str, set[str]] = {}
    for indicador, medida in _consultar(
        base, "SELECT DISTINCT indicador, medida FROM main.ind_entidad_anual"
    ):
        del_modelo.setdefault(indicador, set()).add(medida)
    explicadas = {
        indicador: set(re.findall(r"^\| `(\w+)` \|", ficha, flags=re.M))
        for indicador, ficha in _fichas().items()
    }
    assert {indicador: medidas for indicador, medidas in explicadas.items() if medidas} == (
        del_modelo
    )


def test_hay_una_ficha_por_indicador():
    """También la de los que no salen en esa tabla: I09 e I11 dicen por qué."""
    assert list(_fichas()) == [f"I{numero:02}" for numero in range(1, 13)]


@pytest.mark.parametrize("columna", ["ambito", "nota"])
def test_la_documentacion_explica_cada_ambito_y_cada_nota(columna):
    texto = (RAIZ / "docs" / "indicadores.md").read_text(encoding="utf-8")
    explicados = re.findall(r"^\| «(.+?)» \|", texto, flags=re.M)
    assert [valor for valor in FORMAS[columna].split("|") if valor not in explicados] == []


def test_la_unidad_de_cada_medida(base):
    """Las pruebas de rango y Power BI se guían por la unidad."""
    unidades = _consultar(base, "SELECT DISTINCT medida, unidad FROM main.ind_entidad_anual")
    sin_prefijo = {
        "contratos": "contratos",
        "valor": "pesos",
        "valor_constante": "pesos",
        "oferentes_promedio": "oferentes",
        "hhi": "puntos",
    }
    por_prefijo = {"pct": "participación", "razon": "razón"}
    for medida, unidad in unidades:
        assert unidad == (sin_prefijo.get(medida) or por_prefijo[medida.split("_")[0]]), medida


def test_contratos_y_valor(base):
    assert _fila(base, A_MANO, "contratos") == (30, 30, None, 30, 30, None)
    assert _fila(base, A_MANO, "valor") == (100_000_000, 100_000_000, None, 30, 30, None)


def test_el_valor_constante_dice_si_es_provisional(base):
    """En 2018, dos contratos de 1.522.700 pesos de hoy y dos de 4.783.703.133.621,17."""
    de_2018 = _fila(base, LA_DE_SIEMPRE, "valor_constante", anio=2018)
    assert (de_2018.numerador, de_2018.nota) == (Decimal("9567409312642.34"), None)
    # El de diciembre de 2026 usa el índice de noviembre, y el valor se muestra con su nota.
    de_2026 = _fila(base, LA_DE_SIEMPRE, "valor_constante", anio=2026)
    assert (de_2026.valor, de_2026.nota) == (940460.75, "IPC provisional")
    assert _fila(base, LA_DE_SIEMPRE, "valor", anio=2026).nota is None
    # Noviembre sí tiene índice, hasta su último día.
    assert _fila(base, EN_NOVIEMBRE, "valor_constante", anio=2026).nota is None


def test_directa_en_numero_y_en_valor(base):
    """Diez de 30 contratos, pero 40 de 100 millones. Otros 18, por 56 millones, son de régimen
    especial, y los dos que faltan son ventas de bienes: ni lo uno ni lo otro."""
    directa = _valores(base, A_MANO, "pct_contratos_directa", "pct_valor_directa")
    assert directa == [0.333333, 0.4]
    especial = ("pct_contratos_regimen_especial", "pct_valor_regimen_especial")
    assert _valores(base, A_MANO, *especial) == [0.6, 0.56]


def test_oferentes(base):
    """12 procesos con uno, seis con dos y 12 con tres: 60 oferentes en 30. El que dice cero no se
    cuenta."""
    assert _fila(base, CON_PROCESOS, "pct_un_oferente", anio=2024) == (0.4, 12, 30, 30, 31, None)
    promedio = _fila(base, CON_PROCESOS, "oferentes_promedio", anio=2024)
    assert promedio == (2, 60, 30, 30, 31, None)


def test_sin_un_solo_dato_los_totales_son_cero_y_no_nulos(base):
    """Nulo quiere decir otra cosa: que esa fila no se puede juntar."""
    ninguno = _fila(base, LA_DE_SIEMPRE, "pct_un_oferente", anio=2023)
    assert ninguno == (None, 0, 0, 0, 1, "Menos de 30 procesos")
    de_i07 = ("pct_contratos_con_adicion", "razon_adiciones", "razon_reducciones")
    for medida in (*de_i07, "pct_contratos_con_dias", "razon_dias"):
        ninguno = _fila(base, CAMBIOS, medida, anio=2024)
        assert ninguno == (None, 0, 0, 0, 1, "Menos de 30 contratos"), medida


def test_los_oferentes_van_en_el_anio_en_que_se_publico_el_proceso(base):
    filas = _consultar(
        base,
        "SELECT DISTINCT anio, fecha_anio_key, ambito FROM main.ind_entidad_anual "
        "JOIN main.dim_entidad USING (entidad_key) "
        f"WHERE indicador = 'I04' AND codigo_entidad = '{70_000_000 + CON_PROCESOS}'",
    )
    assert filas == [(2024, 20240101, TODOS)]


def test_hhi_y_mayores_proveedores(base):
    """40² + 30² + 20² + 10² = 3.000."""
    medidas = ("hhi", "pct_mayor_proveedor", "pct_cinco_mayores")
    assert _valores(base, A_MANO, *medidas) == [3000, 0.4, 1]


def test_un_solo_proveedor_da_diez_mil(base):
    assert _valores(base, CON_30, "hhi", "pct_mayor_proveedor") == [10_000, 1]


def test_los_que_no_dicen_su_proveedor_no_son_uno_solo(base):
    """Juntos parecerían el mayor proveedor. Quedan fuera del reparto, y la base lo dice."""
    repartidos = (30_000_000, 30, 60, None)
    assert _fila(base, SIN_PROVEEDOR, "hhi") == (5000, None, *repartidos)
    assert _fila(base, SIN_PROVEEDOR, "pct_mayor_proveedor") == (0.5, None, *repartidos)
    # Entre las obras no hay ni uno conocido.
    obras = _fila(base, SIN_PROVEEDOR, "hhi", ambito=SIN_SERVICIOS)
    assert obras == (None, None, 0, 0, 30, "Menos de 30 contratos")


def test_cada_ambito_usa_la_misma_formula(base):
    """Con todos, el séptimo proveedor tiene la mitad: 50² + 6 × 8,33². Sin la prestación de
    servicios quedan los otros seis, iguales: 6 × 16,67²."""
    medidas = ("hhi", "pct_mayor_proveedor", "pct_cinco_mayores")
    assert _valores(base, SIETE_PROVEEDORES, *medidas) == [2916.67, 0.5, 0.833333]
    sin_servicios = _valores(base, SIETE_PROVEEDORES, *medidas, ambito=SIN_SERVICIOS)
    assert sin_servicios == [1666.67, 0.166667, 0.833333]


def test_el_hhi_es_el_de_la_medida_dax(base):
    """La suma de cuadrados del diseño §13, hecha sobre fct_contratos como la hará Power BI."""
    dax = _consultar(
        base,
        """
        WITH sumas AS (
            SELECT entidad_key, year(fecha_firma) AS anio, proveedor_key, sum(valor_contrato) AS v
            FROM main.fct_contratos WHERE fecha_firma_key > 0 AND proveedor_key <> '-1' GROUP BY ALL
        ), partes AS (
            SELECT entidad_key, anio, v / sum(v) OVER (PARTITION BY entidad_key, anio) * 100 AS p
            FROM sumas
        )
        SELECT entidad_key, anio, round(sum(p * p), 2) FROM partes GROUP BY ALL
        """,
    )
    publicados = _consultar(
        base,
        "SELECT entidad_key, anio, valor FROM main.ind_entidad_anual "
        f"WHERE medida = 'hhi' AND ambito = '{TODOS}' AND valor IS NOT NULL",
    )
    assert len(publicados) >= 5
    assert set(publicados) <= set(dax)


def test_lo_que_sube_no_se_compensa_con_lo_que_baja(base):
    """Los 30 valían 32 millones al firmarse. Uno subió un millón y otro bajó dos."""
    adiciones = _fila(base, CAMBIOS, "razon_adiciones")
    assert adiciones == (0.03125, 1_000_000, 32_000_000, 30, 31, None)
    reducciones = _fila(base, CAMBIOS, "razon_reducciones")
    assert reducciones == (0.0625, 2_000_000, 32_000_000, 30, 31, None)


def test_el_contrato_sin_valor_inicial_baja_la_cobertura(base):
    assert _fila(base, CAMBIOS, "pct_contratos_con_adicion") == (0.033333, 1, 30, 30, 31, None)


def test_dias_adicionados(base):
    """30 días sobre 30 contratos de 183. El que terminó antes no resta."""
    assert _fila(base, CAMBIOS, "razon_dias") == (0.005464, 30, 5490, 30, 31, None)
    assert _fila(base, CAMBIOS, "pct_contratos_con_dias") == (0.033333, 1, 30, 30, 31, None)


def test_diciembre_y_la_vispera(base):
    """De 30 contratos por 64 millones, 9 por 18 van del 1 al 28 de enero, y 6 por 30 son de
    diciembre. El del 29 de enero ya es del primer día de la restricción, y el del 30 de noviembre
    no es de diciembre."""
    vispera = ("pct_contratos_vispera_garantias", "pct_valor_vispera_garantias")
    diciembre = ("pct_contratos_diciembre", "pct_valor_diciembre")
    assert _valores(base, VISPERA, *vispera, anio=2022) == [0.3, 0.28125]
    assert _valores(base, VISPERA, *diciembre, anio=2022) == [0.2, 0.46875]
    for medida in vispera:
        assert _fila(base, A_MANO, medida)[::5] == (None, "Año sin restricción")
        assert _fila(base, LA_DE_SIEMPRE, medida, anio=2026)[::5] == (None, "Año incompleto")
    for medida in diciembre:
        assert _fila(base, A_MANO, medida)[::5] == (0, None)
        assert _fila(base, LA_DE_SIEMPRE, medida, anio=2026)[::5] == (None, "Año incompleto")


@pytest.mark.parametrize(
    ("entidad", "medida", "anio", "nota"),
    [
        (A_MANO, "pct_contratos_vispera_garantias", 2025, "Año sin restricción"),
        (A_MANO, "pct_valor_vispera_garantias", 2025, "Año sin restricción"),
        (LA_DE_SIEMPRE, "pct_contratos_vispera_garantias", 2026, "Año incompleto"),
        (LA_DE_SIEMPRE, "pct_valor_diciembre", 2026, "Año incompleto"),
    ],
)
def test_un_anio_que_no_se_puede_medir_no_entra_al_juntar(base, entidad, medida, anio, nota):
    """Para juntar años se suman los numeradores y los denominadores. Con los contratos de un año
    sin restricción, la víspera de todos los años saldría mucho más baja."""
    fila = _fila(base, entidad, medida, anio=anio)
    assert (fila.numerador, fila.denominador, fila.nota) == (None, None, nota)
    assert fila.n_total > 0  # la fila sigue, y dice cuántos contratos hay


def test_con_29_no_se_muestra_y_se_explica(base):
    pocos = _fila(base, CON_29, "pct_contratos_directa")
    assert pocos == (None, 29, 29, 29, 29, "Menos de 30 contratos")
    assert _fila(base, CON_30, "pct_contratos_directa") == (1, 30, 30, 30, 30, None)
    # Un conteo se muestra siempre.
    assert _fila(base, CON_29, "contratos") == (29, 29, None, 29, 29, None)
    procesos = _fila(base, LA_DE_SIEMPRE, "pct_un_oferente")
    assert procesos == (None, 0, 7, 7, 8, "Menos de 30 procesos")


def test_si_el_valor_suma_cero_no_hay_participacion(base):
    del_reparto = ("pct_mayor_proveedor", "pct_cinco_mayores", "hhi")
    for medida in ("pct_valor_directa", *del_reparto, "razon_adiciones"):
        assert _fila(base, EN_CERO, medida)[::5] == (None, "El denominador es cero"), medida
    assert _fila(base, EN_CERO, "pct_contratos_directa").valor == 1
    assert _fila(base, EN_CERO, "valor") == (0, 0, None, 30, 30, None)


def test_i05_e_i06_no_traen_numerador(base):
    """El mayor proveedor de dos entidades juntas no es la suma de los dos mayores."""
    for medida in ("pct_mayor_proveedor", "pct_cinco_mayores", "hhi"):
        assert _fila(base, A_MANO, medida)[1:3] == (None, 100_000_000), medida


def _altas(warehouse: Path, entidad: int) -> dict[str, int]:
    """Cuántos contratos en prioridad Alta tiene una entidad, por grupo de modalidad."""
    return dict(
        _consultar(
            warehouse,
            "SELECT grupo_modalidad, count(*) FROM main.int_contratos__prioridad "
            "JOIN main.int_contratos__firmados USING (id_contrato) "
            "JOIN main.dim_entidad USING (entidad_key) "
            f"WHERE codigo_entidad = '{70_000_000 + entidad}' AND prioridad = 'Alta' "
            "GROUP BY grupo_modalidad",
        )
    )


def test_i12_a_mano(base):
    """Los competitivos y los directos van aparte: no los miran las mismas reglas. La Alta del
    régimen especial no está en ninguno de los dos."""
    assert _altas(base, CON_ALTAS) == {"Competitiva": 4, "Directa": 1, "Régimen especial": 1}
    assert _fila(base, CON_ALTAS, "pct_competitivos_alta") == (0.1, 4, 40, 40, 91, None)
    assert _fila(base, CON_ALTAS, "pct_directos_alta") == (0.02, 1, 50, 50, 91, None)


def test_i12_cuenta_los_que_no_se_evaluaron_completos(base):
    """A los 40 les falta su proceso, y con él dos reglas. Sin ellos no habría nada que dividir."""
    incompletos = (
        "SELECT count(*) FROM main.int_contratos__prioridad "
        "JOIN main.int_contratos__firmados USING (id_contrato) "
        "JOIN main.dim_entidad USING (entidad_key) "
        f"WHERE codigo_entidad = '{70_000_000 + CON_ALTAS}' AND grupo_modalidad = 'Competitiva' "
        "AND reglas_evaluadas < reglas_aplicables"
    )
    assert _consultar(base, incompletos) == [(40,)]
    assert _fila(base, CON_ALTAS, "pct_competitivos_alta").denominador == 40


@pytest.mark.parametrize("anio", CON_PERSONAS)
def test_i12_por_privacidad(base, anio):
    """Las Altas de las empresas se ven en ``fct_contratos``, así que una resta dice cuántas son de
    personas. Se tapa si son de una a cuatro personas, o si más de la mitad está en Alta."""
    personas, altas = CON_PERSONAS[anio]
    todos = personas + 2
    fila = _fila(base, DE_PERSONAS, "pct_competitivos_alta", anio=anio)
    if anio in (2016, 2019, 2020):
        assert fila == (None, altas, todos, todos, fila.n_total, "Menos de 30 contratos")
    else:
        # Sin los totales: con ellos, cualquiera haría la división.
        assert fila == (None, None, None, todos, fila.n_total, "Por privacidad")


def test_i12_se_tapa_aunque_haya_contratos_suficientes(base):
    fila = _fila(base, DE_PERSONAS, "pct_directos_alta", anio=2018)
    assert fila == (None, None, None, 34, 40, "Por privacidad")


def test_i12_dice_que_no_hubo_contratos_de_un_grupo(base):
    fila = _fila(base, DE_PERSONAS, "pct_directos_alta", anio=2016)
    assert fila == (None, 0, 0, 0, 2, "Menos de 30 contratos")


def test_i12_solo_cuenta_todos_los_contratos(base):
    """En dos ámbitos, la resta entre los dos dejaría ver grupos más pequeños."""
    sql = "SELECT DISTINCT ambito FROM main.ind_entidad_anual WHERE indicador = 'I12'"
    assert _consultar(base, sql) == [(TODOS,)]


def test_la_primera_semana_de_enero(correr_dbt, tmp_path):
    """La foto llega con días de atraso: hasta el 10 de enero, a 2026 le pueden faltar firmas."""
    warehouse = _construir(
        correr_dbt,
        tmp_path,
        dia="2027-01-10",
        contratos=[
            # La restricción de 2026 empezó el 31 de enero, y su víspera, 30 días antes.
            *_varios(10, PRIMERA_SEMANA, fecha_de_firma="2026-01-01T00:00:00.000"),
            *_varios(30, PRIMERA_SEMANA, fecha_de_firma="2026-12-10T09:00:00.000"),
            *_varios(2, PRIMERA_SEMANA, fecha_de_firma="2027-01-02T09:00:00.000"),
        ],
    )

    def completos() -> dict[int, bool]:
        return dict(
            _consultar(warehouse, "SELECT DISTINCT anio, anio_completo FROM main.ind_entidad_anual")
        )

    assert completos() == {2026: False, 2027: False}
    # Los de enero de 2026 tienen su índice, 154,07. Con que a uno le falte, el año es provisional.
    en_2026, en_2027 = 10 * 988317 + 30 * 940460.75, 2 * 940460.75
    for anio, contratos, pesos in ((2026, 40, en_2026), (2027, 2, en_2027)):
        assert _fila(warehouse, PRIMERA_SEMANA, "contratos", anio=anio).valor == contratos
        constante = _fila(warehouse, PRIMERA_SEMANA, "valor_constante", anio=anio)
        assert (constante.valor, constante.nota) == (pesos, "IPC provisional")
    de_i10 = ("pct_contratos_diciembre", "pct_contratos_vispera_garantias")
    for medida in de_i10:
        fila = _fila(warehouse, PRIMERA_SEMANA, medida, anio=2026)
        assert fila[::5] == (None, "Año incompleto"), medida

    # Un día después, 2026 ya está completo.
    _ejecutar(warehouse, "UPDATE main.fct_contratos SET fecha_extraccion = DATE '2027-01-11'")
    modelo = ("--select", "ind_entidad_anual")
    assert correr_dbt(tmp_path / "raw", warehouse, "run", *modelo).success
    assert completos() == {2026: True, 2027: False}
    assert _valores(warehouse, PRIMERA_SEMANA, *de_i10, anio=2026) == [0.75, 0.25]


@pytest.mark.parametrize(
    ("dano", "prueba"),
    [
        (
            "INSERT INTO main.ind_entidad_anual SELECT * FROM main.ind_entidad_anual LIMIT 1",
            "ind_entidad_anual_grano_unico",
        ),
        (
            "UPDATE main.ind_entidad_anual SET numerador = numerador - 1 "
            "WHERE medida = 'contratos' AND anio = 2022 AND ambito = 'Sin extremos'",
            "ind_entidad_anual_cuadra",
        ),
        (
            "UPDATE main.ind_entidad_anual SET numerador = numerador - 0.01 "
            "WHERE medida = 'valor' AND anio = 2022 AND ambito = 'Todos'",
            "ind_entidad_anual_cuadra",
        ),
        (
            "DELETE FROM main.ind_entidad_anual WHERE indicador = 'I04' AND anio = 2024",
            "ind_entidad_anual_cuadra",
        ),
        (
            "UPDATE main.ind_entidad_anual SET numerador = numerador + 1 "
            "WHERE medida = 'oferentes_promedio' AND anio = 2024",
            "ind_entidad_anual_cuadra",
        ),
        (
            "INSERT INTO main.ind_entidad_anual "
            "SELECT * REPLACE (1999 AS anio) FROM main.ind_entidad_anual LIMIT 1",
            "ind_entidad_anual_cuadra",
        ),
        # Los 30 millones de una entidad pasan a la otra, que tenía cero.
        (
            "UPDATE main.ind_entidad_anual SET numerador = 30000000 - numerador "
            "WHERE medida = 'valor' AND entidad_key IN (SELECT entidad_key FROM main.dim_entidad "
            f"WHERE codigo_entidad IN ('{70_000_000 + CON_30}', '{70_000_000 + EN_CERO}'))",
            "ind_entidad_anual_cuadra",
        ),
        (
            "DELETE FROM main.ind_entidad_anual "
            "WHERE medida = 'pct_valor_directa' AND ambito = 'Sin extremos'",
            "ind_entidad_anual_cuadra",
        ),
        (
            "UPDATE main.ind_entidad_anual SET nota = NULL WHERE nota = 'IPC provisional'",
            "ind_entidad_anual_cuadra",
        ),
        (
            "UPDATE main.ind_entidad_anual SET valor = 1.2 WHERE medida = 'pct_mayor_proveedor' "
            "AND valor = 0.4",
            "participaciones_entre_0_y_1",
        ),
        (
            "UPDATE main.ind_entidad_anual SET valor = -0.1 WHERE medida = 'razon_dias' "
            "AND valor = 0.005464",
            "razones_desde_0",
        ),
        (
            "UPDATE main.ind_entidad_anual SET valor = 10001 "
            "WHERE medida = 'hhi' AND valor = 10000",
            "hhi_entre_0_y_10000",
        ),
        (
            "UPDATE main.ind_entidad_anual SET nota = NULL WHERE nota = 'Menos de 30 procesos'",
            "ind_entidad_anual_se_explica",
        ),
        (
            "UPDATE main.ind_entidad_anual SET valor = 1, nota = NULL "
            "WHERE medida = 'pct_contratos_directa' AND numerador = 29 AND denominador = 29",
            "ind_entidad_anual_se_explica",
        ),
        (
            "UPDATE main.ind_entidad_anual SET n_total = n_base - 1 WHERE medida = 'contratos'",
            "ind_entidad_anual_se_explica",
        ),
        (
            "UPDATE main.ind_entidad_anual SET valor = 0, nota = NULL "
            "WHERE medida = 'pct_cinco_mayores' AND nota = 'El denominador es cero'",
            "ind_entidad_anual_se_explica",
        ),
        (
            "UPDATE main.ind_entidad_anual SET numerador = NULL WHERE medida = 'pct_un_oferente'",
            "ind_entidad_anual_se_explica",
        ),
        (
            "UPDATE main.ind_entidad_anual SET numerador = 0, denominador = n_base "
            "WHERE nota = 'Año sin restricción'",
            "ind_entidad_anual_se_explica",
        ),
        (
            "UPDATE main.ind_entidad_anual SET valor = valor + 0.01 "
            "WHERE medida = 'pct_valor_directa' AND valor = 0.4",
            "ind_entidad_anual_se_explica",
        ),
        (
            "UPDATE main.ind_entidad_anual SET entidad_key = 'huérfana'",
            "ind_entidad_anual_con_entidad",
        ),
        ("UPDATE main.ind_entidad_anual SET fecha_anio_key = 1", "ind_entidad_anual_con_fecha"),
        (
            "UPDATE main.ind_entidad_anual SET numerador = 0 WHERE nota = 'Por privacidad'",
            "ind_entidad_anual_se_explica",
        ),
        (
            "INSERT INTO main.ind_entidad_anual SELECT * REPLACE ('Sin extremos' AS ambito) "
            "FROM main.ind_entidad_anual WHERE indicador = 'I12' LIMIT 1",
            "ind_entidad_anual_cuadra",
        ),
        (
            "DELETE FROM main.ind_entidad_anual WHERE medida = 'pct_directos_alta' AND n_base = 0",
            "ind_entidad_anual_cuadra",
        ),
        # Lo que se ve de una casilla que se debe tapar, y al revés.
        (
            "UPDATE main.ind_entidad_anual SET nota = 'Menos de 30 contratos', numerador = 0, "
            "denominador = n_base WHERE nota = 'Por privacidad' AND n_base = 3",
            "ind_entidad_anual_protege",
        ),
        (
            "UPDATE main.ind_entidad_anual SET nota = 'Menos de 30 contratos', numerador = 4, "
            "denominador = n_base WHERE nota = 'Por privacidad' AND n_base = 8",
            "ind_entidad_anual_protege",
        ),
        (
            "UPDATE main.ind_entidad_anual SET nota = 'Por privacidad', numerador = NULL, "
            "denominador = NULL WHERE medida = 'pct_competitivos_alta' AND numerador = 3",
            "ind_entidad_anual_protege",
        ),
        (
            "UPDATE main.ind_entidad_anual SET numerador = 5 "
            "WHERE medida = 'pct_competitivos_alta' AND numerador = 4",
            "ind_entidad_anual_protege",
        ),
        (
            "UPDATE main.ind_entidad_anual SET n_base = 49 "
            "WHERE medida = 'pct_directos_alta' AND numerador = 1",
            "ind_entidad_anual_protege",
        ),
    ],
    ids=[
        "una fila repetida",
        "un contrato de menos",
        "un centavo de menos",
        "unos procesos de menos",
        "un oferente de más",
        "una fila de más",
        "el valor de otra entidad",
        "una medida que falta",
        "un IPC provisional sin nota",
        "una participación de 1,2",
        "una razón negativa",
        "un HHI de 10.001",
        "un nulo sin nota",
        "un valor con 29 contratos",
        "una base mayor que el total",
        "un reparto de cero sin nota",
        "un numerador que falta",
        "un total en un año que no se puede juntar",
        "un valor que no es su cociente",
        "entidad",
        "fecha",
        "un total en una casilla tapada",
        "I12 en otro ámbito",
        "una casilla sin directos que falta",
        "un año con una persona",
        "un año con cuatro Altas de seis personas",
        "una casilla tapada de más",
        "una Alta de más",
        "un directo de menos",
    ],
)
def test_las_pruebas_de_ind_entidad_anual_detectan_el_dano(base, correr_dbt, dano, prueba):
    assert _detecta(base, correr_dbt, prueba, dano)


def test_las_pruebas_de_los_indicadores_detienen_el_build(base, correr_dbt):
    """Ninguna solo avisa: con un indicador mal calculado no se publica nada."""
    manifiesto = correr_dbt.artefactos / "target" / "manifest.json"
    nodos = json.loads(manifiesto.read_text(encoding="utf-8"))["nodes"].values()
    pruebas = {
        nodo["name"]: nodo["config"]["severity"].lower()
        for nodo in nodos
        if nodo["resource_type"] == "test"
        and any(".ind_" in n or "participacion" in n for n in nodo["depends_on"]["nodes"])
    }
    assert {"ind_entidad_anual_cuadra", "participaciones_suman_uno"} <= set(pruebas)
    assert set(pruebas.values()) == {"error"}
