"""Reglas de calidad: cada problema se marca, se cuenta en ``dq_resultados`` y se explica.

La muestra sintética trae al menos un caso de cada regla, así que los conteos se comprueban uno a
uno. ``mil_contratos`` sirve para lo que una muestra pequeña no puede mostrar: el percentil y los
topes.
"""

import csv
import re
import shutil
from pathlib import Path

import duckdb
import pytest

from conftest import RAIZ, BuildSintetico
from muestra_sintetica import adicion, contrato, escribir_raw, modificacion, proceso, proveedor
from radar import calidad

DOCUMENTO = RAIZ / "docs" / "calidad_datos.md"
SEED = RAIZ / "transform" / "seeds" / "reglas_calidad.csv"

# Regla → (registros, total) en la muestra. El total es el de las filas de su tabla; el de N03, el
# de las filas de la fuente, porque esa regla cuenta las que el staging quita.
CONTEOS_DE_LA_MUESTRA = {
    "Q01": (1, 23),
    "Q02": (1, 23),
    "Q03": (1, 23),
    "Q04": (1, 23),
    "Q05": (2, 23),
    "Q06": (1, 23),
    "E01": (2, 23),
    "E02": (3, 6),
    "N01": (1, 23),
    "N02": (1, 23),
    "N03": (1, 6),
    "N04": (17, 24),
    "N06": (3, 6),
    "N07": (2, 23),
    "N08": (2, 6),
    "N09": (1, 6),
    "N10": (1, 23),
    "N11": (1, 23),
    "N12": (1, 6),
    "N13": (1, 5),
    "N14": (1, 23),
    "N15": (1, 23),
    "N16": (1, 23),
    "N17": (3, 23),
    "N18": (1, 23),
    "N19": (1, 2),
    "N20": (1, 2),
    "N21": (1, 21),
    "N22": (1, 21),
    "N23": (1, 23),
}


def _consultar(warehouse: Path, sql: str) -> list[tuple]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(sql).fetchall()


def _estados(resultado) -> dict[str, str]:
    assert resultado.result is not None, resultado.exception
    return {r.node.name: str(r.status) for r in resultado.result}


def _marcados(warehouse: Path, regla: str) -> set[str]:
    filas = _consultar(
        warehouse, f"SELECT id_contrato FROM main.int_contratos__calidad WHERE {regla}"
    )
    return {id_contrato.removeprefix("CO1.PCCNTR.") for (id_contrato,) in filas}


def _reglas_del_seed() -> dict[str, dict[str, str]]:
    with SEED.open(encoding="utf-8", newline="") as archivo:
        return {fila["regla"]: fila for fila in csv.DictReader(archivo)}


def _tabla(documento: str, primera_columna: str) -> list[list[str]]:
    """Las filas de la tabla de Markdown cuyo encabezado empieza por ``primera_columna``."""
    lineas = documento.split(f"\n| {primera_columna} |", 1)[1].splitlines()[2:]
    filas = []
    for linea in lineas:
        if not linea.startswith("|"):
            break
        filas.append([celda.strip() for celda in linea.strip("|").split("|")])
    return filas


@pytest.fixture(scope="module")
def mil_contratos(correr_dbt, tmp_path_factory) -> BuildSintetico:
    """Mil contratos con valores de 1 a 1.000 pesos; once, sin modalidad."""
    carpeta = tmp_path_factory.mktemp("mil")
    filas = {
        "contratos": [
            contrato(
                numero,
                valor_del_contrato=str(numero),
                proceso_de_compra="CO1.BDOS.2000001",
                urlproceso="",
                **({"modalidad_de_contratacion": "No Definido"} if numero <= 11 else {}),
            )
            for numero in range(1, 1001)
        ],
        "procesos": [proceso(1)],
        "proveedores": [proveedor(1)],
    }
    escribir_raw(carpeta / "raw", filas)
    warehouse = carpeta / "radar.duckdb"
    estados = _estados(correr_dbt(carpeta / "raw", warehouse))
    return BuildSintetico(carpeta / "raw", warehouse, estados)


def test_dq_resultados_cuenta_cada_problema_de_la_muestra(build_sintetico):
    filas = _consultar(
        build_sintetico.warehouse, "SELECT regla, registros, total FROM main.dq_resultados"
    )
    assert {regla: (registros, total) for regla, registros, total in filas} == CONTEOS_DE_LA_MUESTRA


def test_dq_resultados_tiene_sus_columnas_y_tipos(build_sintetico):
    columnas = _consultar(build_sintetico.warehouse, "DESCRIBE main.dq_resultados")
    assert [(nombre, tipo) for nombre, tipo, *_ in columnas] == [
        ("regla", "VARCHAR"),
        ("tabla", "VARCHAR"),
        ("problema", "VARCHAR"),
        ("tratamiento", "VARCHAR"),
        ("registros", "BIGINT"),
        ("total", "BIGINT"),
        ("porcentaje", "DECIMAL(5,2)"),
        ("tope_porcentaje", "DECIMAL(5,2)"),
        ("fecha_extraccion", "DATE"),
    ]


def test_cada_regla_tiene_su_resultado(build_sintetico):
    """Una regla sin conteo, o un conteo sin regla que lo explique, no sirve."""
    resultados = _consultar(build_sintetico.warehouse, "SELECT regla FROM main.dq_resultados")
    assert sorted(regla for (regla,) in resultados) == sorted(_reglas_del_seed())


def test_q03_solo_mira_estados_que_deberian_tener_firma(correr_dbt, tmp_path):
    """Ninguno trae firma, y solo unos son raros: los demás todavía la esperan."""
    firmados = ("En ejecución", "Modificado", "Cerrado", "Terminado", "Cedido", "Suspendido")
    pendientes = ("Aprobado", "Enviado Proveedor", "En aprobación")
    esperados = {
        variante: estado in firmados
        for estado in (*firmados, *pendientes)
        for variante in (estado, estado.upper())
    }
    contratos = [
        contrato(numero, estado_contrato=estado, fecha_de_firma=None)
        for numero, estado in enumerate(esperados, 1)
    ]
    raw, warehouse = tmp_path / "raw", tmp_path / "radar.duckdb"
    escribir_raw(raw, {"contratos": contratos})
    resultado = correr_dbt(raw, warehouse, "run", "--select", "+int_contratos__calidad")
    assert resultado.success, _estados(resultado)
    sin_firma = _consultar(
        warehouse,
        "SELECT estado_contrato, q03 FROM main.stg_secop__contratos "
        "JOIN main.int_contratos__calidad USING (id_contrato)",
    )
    assert dict(sin_firma) == esperados


def test_q05_usa_el_percentil_y_el_monto_fijo(build_sintetico, mil_contratos):
    # De 1 a 1.000 pesos, el percentil 99,9 es 999: solo lo pasa el de mil pesos.
    assert _marcados(mil_contratos.warehouse, "q05") == {"1001000"}
    # Aquí los dos más grandes valen lo mismo y ninguno pasa el percentil: los marca el monto.
    assert _marcados(build_sintetico.warehouse, "q05") == {"1000017", "1000024"}


def test_q01_y_q05_en_su_limite(correr_dbt, tmp_path):
    """Un contrato de un solo día no termina antes de empezar, y un peso menos no es extremo."""
    un_dia = "2025-03-05T00:00:00.000"
    contratos = [
        contrato(1, fecha_de_inicio_del_contrato=un_dia, fecha_de_fin_del_contrato=un_dia),
        contrato(2, valor_del_contrato="99999999999"),
        # Dos iguales, para que ninguno pase el percentil.
        contrato(3, valor_del_contrato="100000000000"),
        contrato(4, valor_del_contrato="100000000000"),
    ]
    raw, warehouse = tmp_path / "raw", tmp_path / "radar.duckdb"
    escribir_raw(raw, {"contratos": contratos})
    resultado = correr_dbt(raw, warehouse, "run", "--select", "+int_contratos__calidad")
    assert resultado.success, _estados(resultado)
    assert _marcados(warehouse, "q01") == set()
    assert _marcados(warehouse, "q05") == {"1000003", "1000004"}


def test_n21_y_n22_en_su_limite(build_sintetico, correr_dbt, tmp_path):
    """Registrarse el mismo día de la firma no es un problema, ni valer justo el umbral de R08."""
    warehouse = tmp_path / build_sintetico.warehouse.name
    shutil.copy2(build_sintetico.warehouse, warehouse)
    uno, otro = "id_contrato WHEN 'CO1.PCCNTR.1000001' THEN", "WHEN 'CO1.PCCNTR.1000002' THEN"
    with duckdb.connect(str(warehouse)) as con:
        con.execute(
            "UPDATE main.int_contratos__firmados "
            f"SET dias_desde_registro = CASE {uno} 0 {otro} -1 END"
        )
        con.execute(
            "UPDATE main.alerta_r08_valor_atipico "
            f"SET valor_observado = CASE {uno} -umbral {otro} -umbral - 0.0001 END"
        )
    resultado = correr_dbt(build_sintetico.raw, warehouse, "run", "--select", "dq_resultados")
    assert resultado.success, _estados(resultado)
    conteos = _consultar(
        warehouse,
        "SELECT regla, registros FROM main.dq_resultados WHERE regla IN ('N21', 'N22')",
    )
    assert dict(conteos) == {"N21": 1, "N22": 1}


def test_una_regla_sobre_su_tope_detiene_el_build(build_sintetico, mil_contratos):
    """Once de mil sin modalidad son el 1,1 %, y el tope de Q04 es 1 %: algo cambió en la fuente."""
    fallidas = {n for n, estado in mil_contratos.estados.items() if estado in {"fail", "error"}}
    assert fallidas == {"dq_resultados_bajo_su_tope"}
    # En la muestra es el 4 %, pero con tan pocos contratos un porcentaje no dice nada.
    assert build_sintetico.estados["dq_resultados_bajo_su_tope"] == "pass"


@pytest.mark.parametrize(
    ("registros", "total", "estado"),
    [(10, 1000, "pass"), (11, 1000, "fail"), (11, 999, "pass")],
)
def test_el_tope_de_q04_en_el_limite_y_con_menos_de_mil_filas(
    build_sintetico, correr_dbt, tmp_path, registros, total, estado
):
    warehouse = tmp_path / build_sintetico.warehouse.name
    shutil.copy2(build_sintetico.warehouse, warehouse)
    with duckdb.connect(str(warehouse)) as con:
        tope = con.execute(
            "UPDATE main.dq_resultados SET registros = ?, total = ? "
            "WHERE regla = 'Q04' RETURNING tope_porcentaje",
            [registros, total],
        ).fetchone()
    assert tope == (1,)
    resultado = correr_dbt(
        build_sintetico.raw, warehouse, "test", "--select", "dq_resultados_bajo_su_tope"
    )
    assert _estados(resultado) == {"dq_resultados_bajo_su_tope": estado}


@pytest.mark.parametrize(
    "dano",
    [
        "DELETE FROM main.mart_contratos_mensual WHERE mes = DATE '2025-12-01'",
        "UPDATE main.dq_resultados SET registros = 0 WHERE regla = 'N03'",
        "DELETE FROM main.dq_resultados WHERE regla = 'E01'",
        "DELETE FROM main.int_contratos__proceso WHERE id_contrato = 'CO1.PCCNTR.1000001'",
        "DELETE FROM main.int_contratos__calidad WHERE id_contrato = 'CO1.PCCNTR.1000001'",
        "DELETE FROM main.int_contratos__proveedor WHERE id_contrato = 'CO1.PCCNTR.1000001'",
        "DELETE FROM main.int_contratos__inicial WHERE id_contrato = 'CO1.PCCNTR.1000001'",
        "DELETE FROM main.fct_contratos WHERE id_contrato = 'CO1.PCCNTR.1000001'",
        "DELETE FROM main.fct_modificaciones WHERE id_contrato = 'CO1.PCCNTR.1000001'",
    ],
    ids=[
        "falta un contrato en el mart",
        "una repetición sin contar",
        "falta la regla E01",
        "falta un contrato en proceso",
        "falta un contrato en calidad",
        "falta un contrato en proveedor",
        "falta un contrato en inicial",
        "falta un contrato en el hecho",
        "falta una modificación",
    ],
)
def test_una_exclusion_sin_contar_detiene_el_build(build_sintetico, correr_dbt, tmp_path, dano):
    warehouse = tmp_path / build_sintetico.warehouse.name
    shutil.copy2(build_sintetico.warehouse, warehouse)
    with duckdb.connect(str(warehouse)) as con:
        con.execute(dano)
    resultado = correr_dbt(
        build_sintetico.raw, warehouse, "test", "--select", "exclusiones_contadas"
    )
    assert _estados(resultado) == {"exclusiones_contadas": "fail"}


def test_una_tabla_vacia_no_rompe_la_calidad(correr_dbt, tmp_path):
    """Si hoy no hay adiciones ni modificaciones, cuentan 0 de 0 aunque ayer sí hubiera."""
    ayer = {
        "contratos": [contrato(1)],
        "adiciones": [adicion(1, 1, tipo="No definido")],
        "modificaciones": [modificacion(1, 1)],
    }
    escribir_raw(tmp_path / "raw", ayer, "2026-12-20")
    escribir_raw(tmp_path / "raw", {"contratos": [contrato(1)]})
    warehouse = tmp_path / "radar.duckdb"
    resultado = correr_dbt(tmp_path / "raw", warehouse)
    assert resultado.success, _estados(resultado)
    filas = _consultar(
        warehouse,
        "SELECT regla, registros, total, porcentaje FROM main.dq_resultados "
        "WHERE tabla <> 'contratos' ORDER BY regla",
    )
    assert filas == [
        (regla, 0, 0, 0)
        for regla in ("E02", "N03", "N04", "N06", "N08", "N09", "N12", "N13", "N19", "N20")
    ]


def test_make_calidad_imprime_la_tabla_en_markdown(build_sintetico, capsys):
    assert calidad.main(["--base", str(build_sintetico.warehouse)]) == 0
    salida = capsys.readouterr().out
    assert "Foto del 2026-12-21" in salida
    lineas = [linea for linea in salida.splitlines() if linea.startswith("| ")]
    assert lineas[0] == "| Regla | Tabla | Problema | Tratamiento | Registros | De | % | Tope |"
    assert len(lineas) == 1 + len(CONTEOS_DE_LA_MUESTRA)
    (q01,) = (linea for linea in lineas if linea.startswith("| Q01 "))
    assert q01.endswith("| Se marca | 1 | 23 | 4,35 | 1 % |")
    (n01,) = (linea for linea in lineas if linea.startswith("| N01 "))
    assert n01.endswith("| — |")


def test_make_calidad_sin_base_dice_que_hacer(tmp_path, capsys):
    assert calidad.main(["--base", str(tmp_path / "no_existe.duckdb")]) == 1
    assert "corre make build" in capsys.readouterr().err


def test_make_calidad_sin_dq_resultados_pide_reconstruir_la_base(tmp_path, capsys):
    base = tmp_path / "radar.duckdb"
    with duckdb.connect(str(base)) as con:
        con.execute("CREATE TABLE mart_contratos_mensual (mes DATE)")

    assert calidad.main(["--base", str(base)]) == 1
    salida = capsys.readouterr()
    assert salida.out == ""
    assert "corre make build" in salida.err
    assert "Traceback" not in salida.err


def test_el_documento_explica_cada_regla():
    """docs/calidad_datos.md trae las reglas del seed, con el mismo texto, y una explicación."""
    documento = DOCUMENTO.read_text(encoding="utf-8")
    escritas = {fila[0]: (*fila[1:4], fila[7]) for fila in _tabla(documento, "Regla | Tabla")}
    assert escritas == {
        regla: (
            fila["tabla"],
            fila["problema"],
            fila["tratamiento"],
            f"{fila['tope_porcentaje']} %" if fila["tope_porcentaje"] else "—",
        )
        for regla, fila in _reglas_del_seed().items()
    }
    explicadas = re.findall(r"^- \*\*([A-Z]\d\d) · ", documento, re.MULTILINE)
    assert sorted(explicadas) == sorted(escritas)


def test_el_documento_dice_que_prueba_avisa_y_cual_detiene(build_sintetico):
    documento = DOCUMENTO.read_text(encoding="utf-8")

    def nombradas(columna: str) -> set[str]:
        return {n for fila in _tabla(documento, columna) for n in re.findall(r"`(\w+)`", fila[1])}

    # La muestra trae un caso de cada aviso (test_lo_que_avisa_no_detiene), menos los que dependen
    # de la fecha: el del IPC se prueba en test_indicadores y el del salario mínimo, en
    # test_alertas.
    estados = build_sintetico.estados
    avisan = nombradas("Avisa")
    en_la_muestra = {prueba for prueba, estado in estados.items() if estado == "warn"}
    assert avisan == en_la_muestra | {"ipc_al_dia", "smmlv_al_dia", "umbrales_valor_al_dia"}
    for nombre in nombradas("Detiene"):
        # `unique`, `convierte` y las otras genéricas llevan la tabla y la columna en su nombre.
        pruebas = {p for p in estados if re.match(rf"(source_)?{nombre}(_|$)", p)}
        assert pruebas, f"no hay ninguna prueba {nombre}"
        assert not avisan & pruebas, nombre
