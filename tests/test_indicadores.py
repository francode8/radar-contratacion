"""Los indicadores: pesos constantes, procesos, proveedores y la tabla por entidad y año.

Cada caso es inventado y trae la cuenta hecha a mano. Los casos comparten una sola base, porque
construirla es lo que más tarda.
"""

import itertools
import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import AVISO, DIA, SIN_FIRMA, contrato, escribir_raw, proceso

UN_MILLON = "1000000"
MINIMA, DIRECTA = "Mínima cuantía", "Contratación directa"
ESPECIAL = "Contratación régimen especial"
TODOS, SIN_SERVICIOS = "Todos", "Sin prestación de servicios"
SIN_EXTREMOS, SIN_AMBOS = "Sin extremos", "Sin prestación de servicios ni extremos"
# Más de tres billones de pesos. Van dos iguales, para que ninguno pase el percentil de Q05.
ENORME = "3141592653589.79"
MODELOS = (
    "+ind_proceso",
    "+int_proveedores__participacion",
    "+dim_entidad",
    "+dim_modalidad",
    "+dim_fecha",
)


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
]
CON_PROCESO = [
    *(contrato(n, modalidad_de_contratacion=MINIMA) for n in (101, 104, 106, 107, 108, 109)),
    contrato(
        102,
        modalidad_de_contratacion=MINIMA,
        proceso_de_compra="CO1.BDOS.2000101",
        urlproceso=f"{AVISO}CO1.NTC.101",
    ),
    contrato(103),
    # El contrato dice que es directo, y su proceso, que hubo competencia.
    contrato(110, modalidad_de_contratacion=DIRECTA),
]

_numeros = itertools.count(1001)


def _varios(
    cuantos: int, entidad: int, proveedor: int = 1, valor: str = UN_MILLON, **cambios: str
) -> list[dict[str, str]]:
    """Contratos iguales de un proveedor con una entidad. Cada caso usa una entidad propia, para que
    ninguno cambie la cuenta de otro."""
    partes = {
        "nit_entidad": str(890_000_000 + entidad),
        "codigo_entidad": str(70_000_000 + entidad),
        "documento_proveedor": str(1_000_000_000 + proveedor),
        "codigo_proveedor": str(700_000_000 + proveedor),
    }
    return [
        contrato(next(_numeros), valor_del_contrato=valor, **partes, **cambios)
        for _ in range(cuantos)
    ]


# Las entidades de los casos.
A_MANO, NEGATIVO = 2, 3

# La cuenta a mano: 30 contratos de 2025 por 100 millones, de cuatro proveedores.
CIEN_MILLONES = [
    *_varios(10, A_MANO, proveedor=1, valor="4000000"),
    *_varios(10, A_MANO, proveedor=2, valor="3000000", modalidad_de_contratacion=ESPECIAL),
    *_varios(5, A_MANO, proveedor=3, valor="4000000", modalidad_de_contratacion=ESPECIAL),
    *_varios(5, A_MANO, proveedor=4, valor="2000000", modalidad_de_contratacion=ESPECIAL),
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
            *_varios(1, NEGATIVO),
            *_varios(1, NEGATIVO, valor="-500000"),
        ],
        procesos=PROCESOS,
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
    modelo = ("--select", "fct_contratos", "--indirect-selection", "cautious")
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


def test_solo_entran_procesos_competitivos_con_contrato(base):
    """Ni el 103, que es directo, ni el 904, otra fase del 104 que no terminó en contrato."""
    assert sorted(_procesos(base, "n_oferentes")) == [101, 104, 106, 107, 108, 109, 110]


def test_manda_la_modalidad_del_proceso(base):
    modalidades = _procesos(
        base,
        "(SELECT modalidad FROM main.dim_modalidad AS d "
        "WHERE d.modalidad_key = ind_proceso.modalidad_key)",
    )
    assert modalidades[110] == MINIMA


@pytest.mark.parametrize(
    ("numero", "dias"),
    [(101, 5), (106, 0), (107, None), (108, None)],
    ids=["cinco días", "el mismo día", "sin cierre", "cierra antes de publicarse"],
)
def test_ventana_de_ofertas(base, numero, dias):
    """Del 20 de febrero a las 17:00 al 25 a las 9:00 van cinco días de calendario."""
    assert _procesos(base, "ventana_dias")[numero] == dias


def test_cero_oferentes_es_un_dato_que_falta(base):
    """Terminó en contrato: alguien ofertó, aunque la fuente diga cero."""
    oferentes = _procesos(base, "n_oferentes")
    assert (oferentes[101], oferentes[109]) == (3, None)


@pytest.mark.parametrize(
    ("dano", "prueba"),
    [
        ("DELETE FROM main.ind_proceso WHERE ventana_dias = 0", "ind_proceso_esta_completo"),
        ("UPDATE main.ind_proceso SET ventana_dias = -1", "entre_ind_proceso_ventana_dias__0"),
        ("UPDATE main.ind_proceso SET n_oferentes = 0", "entre_ind_proceso_n_oferentes__1"),
        ("UPDATE main.ind_proceso SET entidad_key = 'huérfana'", "ind_proceso_con_entidad"),
        ("UPDATE main.ind_proceso SET modalidad_key = 'huérfana'", "ind_proceso_con_modalidad"),
        ("UPDATE main.ind_proceso SET fecha_publicacion_key = 1", "ind_proceso_con_fecha"),
    ],
    ids=["falta un proceso", "ventana negativa", "cero oferentes", "entidad", "modalidad", "fecha"],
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
    """La fuente lo escribió mal (Q02), y una suma con él daría participaciones de más de uno."""
    contratos, valor = _consultar(
        base,
        "SELECT count(*), sum(valor) FROM main.int_contratos__ambito "
        "JOIN main.dim_entidad USING (entidad_key) "
        f"WHERE ambito = '{TODOS}' AND codigo_entidad = '{70_000_000 + NEGATIVO}'",
    )[0]
    assert (contratos, valor) == (2, 1_000_000)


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
