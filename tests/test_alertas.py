"""Las alertas para revisión: a qué contratos mira cada regla, cuándo se activa y qué dice.

Cada caso es inventado y trae la cuenta hecha a mano, con un contrato a cada lado de cada límite.
Los casos comparten una sola base, porque construirla es lo que más tarda.
"""

import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import (
    DIA,
    SIN_FIRMA,
    adicion,
    contrato,
    escribir_raw,
    modificacion,
    proceso,
    proveedor,
)

MINIMA, DIRECTA = "Mínima cuantía", "Contratación directa"
ESPECIAL, VENTA = "Contratación régimen especial", "Enajenación de bienes con subasta"
MODELOS = ("+int_contratos__firmados", "+dim_regla", "dim_entidad")


def _firmado(dia: str) -> dict[str, str]:
    return {"fecha_de_firma": f"{dia}T10:15:00.000"}


def _empresa(numero: int) -> dict[str, str]:
    """Una empresa: la única clase de proveedor que no está protegida."""
    return {
        "tipodocproveedor": "NIT",
        "documento_proveedor": str(900_000_000 + numero),
        "proveedor_adjudicado": f"Proveedor Ficticio {numero} S.A.S.",
        "codigo_proveedor": str(700_000_000 + numero),
    }


def _registrada(numero: int, cuando: str) -> dict[str, str]:
    """El registro de ``_empresa(numero)``. La fuente escribe la hora en UTC."""
    return proveedor(
        numero, fecha_creacion=cuando, tipo_empresa="Sociedad por acciones simplificada"
    )


# --- Los contratos firmados ----------------------------------------------------------------------

FIRMADOS = {
    "contratos": [
        # Uno con todo lo que una regla puede mirar. Subió de 20 a 30 millones, duró 30 días más y
        # se firmó en diciembre de 2018, cuando el índice de precios valía 100.
        contrato(
            1,
            **_empresa(2),
            **_firmado("2018-12-10"),
            nit_entidad="890000002",
            codigo_entidad="70000002",
            modalidad_de_contratacion=MINIMA,
            justificacion_modalidad_de="Presupuesto inferior al 10% de la menor cuantía",
            tipo_de_contrato="Suministros",
            codigo_de_categoria_principal="V1.72141100",
            fecha_de_inicio_del_contrato="2018-12-11T00:00:00.000",
            fecha_de_fin_del_contrato="2019-07-11T00:00:00.000",
            valor_del_contrato="30000000",
            valor_de_pago_adelantado="6000000",
        ),
        contrato(2, **SIN_FIRMA),
        # Antes de 2015 no hay calendario, ni salario mínimo.
        contrato(3, **_firmado("2014-12-31")),
        contrato(4, **_firmado("2015-01-01")),
        # Todavía no se conoce el salario mínimo de 2027.
        contrato(5, **_firmado("2027-01-05")),
        # No dice su causal ni su clase, y su proveedor no está en el registro.
        contrato(
            6,
            justificacion_modalidad_de="No Definido",
            codigo_de_categoria_principal="UNSPECIFIED",
            codigo_proveedor="799999999",
        ),
        contrato(7, justificacion_modalidad_de="Una causal nueva"),
        contrato(8, justificacion_modalidad_de="Arrendamiento de inmuebles"),
        contrato(9, modalidad_de_contratacion="No Definido"),
        contrato(10, modalidad_de_contratacion=ESPECIAL),
        contrato(11, modalidad_de_contratacion=VENTA),
        # Cambió, y nada dice cuánto valía al firmarse.
        contrato(12, valor_del_contrato="7000000"),
    ],
    "procesos": [
        proceso(
            1,
            modalidad_de_contratacion=MINIMA,
            respuestas_al_procedimiento="4",
            proveedores_unicos_con="3",
            valor_total_adjudicacion="20000000",
        ),
    ],
    "adiciones": [adicion(1, 1), adicion(12, 12)],
    "modificaciones": [
        modificacion(
            1,
            1,
            valor_modificacion="30000000",
            fecha_inicio_contrato="2018-12-11T05:00:00.000",
            fecha_fin_contrato="2019-07-11T05:00:00.000",
            dias_extendidos="30",
        ),
        modificacion(12, 12, valor_modificacion="7000000"),
    ],
    # A las tres de la mañana del 4 de octubre en UTC, en Colombia todavía es 3 de octubre.
    "proveedores": [proveedor(1), _registrada(2, "2018-10-04T03:00:00.000")],
}

GRUPOS = (FIRMADOS,)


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
    """La base con esas filas. El salario mínimo queda hasta 2026 aunque el seed ya traiga más años:
    así ninguna cuenta cambia cuando se actualice."""
    raw, warehouse = carpeta / "raw", carpeta / "radar.duckdb"
    escribir_raw(raw, filas, dia)
    assert correr_dbt(raw, warehouse, "seed").success
    _ejecutar(warehouse, "DELETE FROM main.smmlv WHERE anio > 2026")
    modelos = ("--select", *MODELOS, "--indirect-selection", "cautious")
    resultado = correr_dbt(raw, warehouse, "build", *modelos, "--exclude-resource-type", "seed")
    malos = {n: e for n, e in _estados(resultado).items() if e in {"fail", "error"}}
    assert resultado.success, malos
    return warehouse


def _compilada(correr_dbt, prueba: str) -> str:
    """La consulta de una prueba de dbt, ya compilada."""
    (archivo,) = (correr_dbt.artefactos / "target" / "compiled").rglob(f"{prueba}.sql")
    return archivo.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def base(correr_dbt, tmp_path_factory) -> Path:
    """Todos los casos en una base. No se modifica: quien la dañe, usa una ``_copia``."""
    filas = {
        tabla: [fila for grupo in GRUPOS for fila in grupo.get(tabla, [])]
        for tabla in ("contratos", "procesos", "adiciones", "modificaciones", "proveedores")
    }
    return _construir(correr_dbt, tmp_path_factory.mktemp("alertas"), **filas)


def _id(numero: int) -> str:
    return f"CO1.PCCNTR.{1_000_000 + numero}"


def _firmados(warehouse: Path, columna: str) -> dict[int, object]:
    """Número de cada contrato firmado → esa columna."""
    sql = f"SELECT id_contrato, {columna} FROM main.int_contratos__firmados"
    filas = _consultar(warehouse, sql)
    assert len(dict(filas)) == len(filas), "hay contratos repetidos"
    return {int(id_.removeprefix("CO1.PCCNTR.")) - 1_000_000: valor for id_, valor in filas}


def test_solo_entran_los_firmados(base):
    """Con una firma en el calendario, que empieza el 1 de enero de 2015."""
    assert {numero for numero in _firmados(base, "true") if numero < 100} == {1, *range(4, 13)}


def test_un_firmado_trae_lo_que_miran_las_reglas(base):
    with duckdb.connect(str(base), read_only=True) as con:
        consulta = con.execute(
            "SELECT firmados.* EXCLUDE (entidad_key, proveedor_key), codigo_entidad, "
            "proveedor_nombre_publico FROM main.int_contratos__firmados AS firmados "
            "JOIN main.dim_entidad USING (entidad_key) "
            "JOIN main.dim_proveedor USING (proveedor_key) WHERE id_contrato = ?",
            [_id(1)],
        )
        columnas = [nombre for nombre, *_ in consulta.description]
        (fila,) = consulta.fetchall()
    assert dict(zip(columnas, fila, strict=True)) == {
        "id_contrato": _id(1),
        "codigo_entidad": "70000002",
        "proveedor_nombre_publico": "Proveedor Ficticio 2 S.A.S.",
        "protegido": False,
        "es_persona": False,
        "grupo_modalidad": "Competitiva",
        "con_ley_80": True,
        "sin_mercado": False,
        "tipo_de_contrato": "Suministros",
        "es_prestacion_servicios": False,
        "clase": "721411",
        "familia": "7214",
        "id_del_proceso": "CO1.REQ.3000001",
        "fecha_firma": date(2018, 12, 10),
        "es_dia_habil": True,
        "nombre_dia": "lunes",
        "es_festivo": False,
        "smmlv": Decimal("781242.00"),
        "valor_contrato": Decimal("30000000.00"),
        # 30.000.000 × 152,27 ÷ 100.
        "valor_contrato_constante": Decimal("45681000.00"),
        "valor_inicial_estimado": Decimal("20000000.00"),
        "valor_al_firmarse": Decimal("20000000.00"),
        # Del 11 de diciembre al 11 de junio, y 30 días más.
        "plazo_inicial_dias": 182,
        "dias_adicionados": 30,
        "n_oferentes": 3,
        "valor_de_pago_adelantado": Decimal("6000000.00"),
        # Del 3 de octubre al 10 de diciembre.
        "dias_desde_registro": 68,
    }


def test_lo_que_no_se_sabe_queda_nulo(base):
    """Sin información no es un grupo: la regla que lo necesite dirá que no se puede evaluar."""
    for columna in ("clase", "familia", "id_del_proceso", "dias_desde_registro", "n_oferentes"):
        assert _firmados(base, columna)[6] is None, columna


def test_sin_un_valor_inicial_se_usa_el_actual(base):
    assert _firmados(base, "valor_inicial_estimado")[12] is None
    assert _firmados(base, "valor_al_firmarse")[12] == Decimal("7000000.00")


def test_la_ley_80_y_las_causales_sin_mercado(base):
    con_ley_80 = _firmados(base, "con_ley_80")
    assert {numero for numero in range(4, 13) if con_ley_80[numero]} == {4, 5, 6, 7, 8, 12}
    # Una causal que falta o que el mapa no conoce cuenta como si tuviera mercado.
    sin_mercado = _firmados(base, "sin_mercado")
    assert {numero for numero in range(4, 13) if sin_mercado[numero]} == {8}


def test_el_registro_del_proveedor_esta_en_hora_de_colombia(base, correr_dbt, tmp_path):
    """Se registró a las diez de la noche del 3 de marzo, hora de Colombia, y firmó al otro día."""
    warehouse = _construir(
        correr_dbt,
        tmp_path,
        contratos=[contrato(1, **_empresa(1), **_firmado("2025-03-04"))],
        proveedores=[_registrada(1, "2025-03-04T03:00:00.000")],
    )
    assert _firmados(warehouse, "dias_desde_registro") == {1: 1}


# --- El salario mínimo ---------------------------------------------------------------------------


def test_sin_el_salario_minimo_del_ano_usa_el_ultimo_y_avisa(base, correr_dbt, tmp_path):
    """La primera semana de enero, el seed todavía no trae el del año. El contrato no se pierde."""
    salarios = _firmados(base, "smmlv")
    assert salarios[5] == Decimal("1750905.00")
    assert salarios[4] == Decimal("644350.00")
    en_enero = "UPDATE main.fct_contratos SET fecha_extraccion = DATE '2027-01-04'"
    warehouse = _copia(base, tmp_path, en_enero)
    resultado = correr_dbt(base.parent / "raw", warehouse, "test", "--select", "smmlv_al_dia")
    assert (resultado.success, _estados(resultado)) == (True, {"smmlv_al_dia": "warn"})


@pytest.mark.parametrize(
    ("foto", "faltan"),
    [("2026-12-22", []), ("2026-12-31", []), ("2027-01-01", [2027]), ("2028-05-01", [2027, 2028])],
)
def test_sabe_de_que_anos_falta_el_salario_minimo(base, correr_dbt, foto, faltan):
    with duckdb.connect(str(base)) as con:
        con.execute("BEGIN")
        con.execute("UPDATE main.fct_contratos SET fecha_extraccion = ?", [foto])
        anios = con.execute(_compilada(correr_dbt, "smmlv_al_dia")).fetchall()
        con.execute("ROLLBACK")
    assert [anio for (anio,) in anios] == faltan


def test_un_hueco_en_el_salario_minimo_detiene_el_build(base, correr_dbt, tmp_path):
    """No se usa el de otro año sin decirlo: eso es solo para el que no ha salido."""
    warehouse = _copia(base, tmp_path, "DELETE FROM main.smmlv WHERE anio = 2018")
    modelo = ("--select", "int_contratos__firmados", "--indirect-selection", "cautious")
    resultado = correr_dbt(base.parent / "raw", warehouse, "build", *modelo)
    assert not resultado.success
    assert _estados(resultado)["firmados_con_salario_minimo"] == "fail"


# --- Lo que comparten las reglas -----------------------------------------------------------------


def test_dim_regla_trae_cada_version(base):
    columnas = _consultar(base, "DESCRIBE main.dim_regla")
    assert [(nombre, tipo) for nombre, tipo, *_ in columnas] == [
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
    ]
    assert _consultar(
        base, "SELECT * EXCLUDE (regla_key) FROM main.dim_regla ORDER BY regla, version"
    ) == _consultar(base, "SELECT * FROM main.reglas_alerta ORDER BY regla, version")
    claves = _consultar(base, "SELECT regla_key, regla, version FROM main.dim_regla")
    assert all(clave == f"{regla}-{version}" for clave, regla, version in claves)


def test_numero_en_espanol(correr_dbt, tmp_path):
    """Con punto en los miles y coma en los decimales, como se lee en Colombia."""
    casos = {
        ("1234.5", 1): "1.234,5",
        ("0", 1): "0,0",
        ("999.95", 1): "1.000,0",
        ("1430000000 / 1e6", 0): "1.430",
        ("12", 0): "12",
        ("cast('0.4520' as decimal(18, 4)) * 100", 1): "45,2",
        ("1234567.891", 2): "1.234.567,89",
    }
    expresiones = [
        f"{{{{ numero({valor!r}, {decimales}) }}}} as n{i}"
        for i, (valor, decimales) in enumerate(casos)
    ]
    resultado = correr_dbt(
        tmp_path / "raw",
        tmp_path / "radar.duckdb",
        "show",
        "--inline",
        f"select {', '.join(expresiones)}",
    )
    assert resultado.success, resultado.exception
    (fila,) = resultado.result.results[0].agate_table.rows
    assert dict(zip(casos, fila, strict=True)) == casos
