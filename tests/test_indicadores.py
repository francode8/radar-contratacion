"""Los indicadores: pesos constantes, procesos, proveedores y la tabla por entidad y año.

Cada caso es inventado y trae la cuenta hecha a mano. Los casos comparten una sola base, porque
construirla es lo que más tarda.
"""

import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import DIA, SIN_FIRMA, contrato, escribir_raw

UN_MILLON = "1000000"
# Más de tres billones de pesos. Van dos iguales, para que ninguno pase el percentil de Q05.
ENORME = "3141592653589.79"


def _firmado(dia: str, valor: str = UN_MILLON) -> dict[str, str]:
    return {"fecha_de_firma": f"{dia}T10:15:00.000", "valor_del_contrato": valor}


PRECIOS = [
    contrato(1, **_firmado("2018-12-10")),
    contrato(2, **_firmado("2025-12-31")),
    contrato(3, **_firmado("2026-12-10")),
    contrato(4, **_firmado("2018-12-10", ENORME)),
    contrato(5, **_firmado("2018-12-10", ENORME)),
    contrato(6, **SIN_FIRMA),
    # Antes de 2015 no hay calendario ni índice.
    contrato(7, **_firmado("2014-12-31")),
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
    modelos = ("--select", "+fct_contratos", "--indirect-selection", "cautious")
    resultado = correr_dbt(raw, warehouse, "build", *modelos, "--exclude-resource-type", "seed")
    malos = {n: e for n, e in _estados(resultado).items() if e in {"fail", "error"}}
    assert resultado.success, malos
    return warehouse


@pytest.fixture(scope="module")
def base(correr_dbt, tmp_path_factory) -> Path:
    """Todos los casos en una base. No se modifica: quien la dañe, usa una ``_copia``."""
    return _construir(correr_dbt, tmp_path_factory.mktemp("indicadores"), contratos=PRECIOS)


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
