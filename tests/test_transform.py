"""Pruebas del proyecto dbt (``transform/``): corren ``dbt build`` de verdad, sin internet.

Los Parquet crudos se escriben en ``tmp_path`` con el extractor y la API falsa, o directo con
DuckDB cuando hace falta algo que el extractor no dejaría pasar (un ``id_contrato`` repetido).
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import (
    adicion,
    contrato,
    escribir_raw,
    modificacion,
    proceso,
    proveedor,
)
from radar.extract.foto import extraer_foto

DIA = date(2026, 12, 21)
COLUMNAS_MART = (
    "mes, departamento, modalidad_de_contratacion, contratos, valor_contratos, fecha_extraccion"
)


def _carpetas(tmp_path: Path) -> tuple[Path, Path]:
    base = tmp_path / "carpeta con tildes ó"
    return base / "raw", base / "warehouse" / "radar.duckdb"


def _extraer(alcance, crear_api, raw: Path, anio: int | None = 2025, **opciones) -> None:
    cliente, _ = crear_api(**opciones)
    extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA, anio=anio)


def _escribir_raw(raw: Path, dia: str, filas: list[dict[str, str]], columnas: list[str]) -> None:
    """Un Parquet crudo de solo texto, como los del extractor, en la partición de ``dia``."""
    archivo = raw / "contratos" / f"fecha_extraccion={dia}" / "contratos_2025.parquet"
    archivo.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as con:
        con.execute("CREATE TABLE t (" + ", ".join(f'"{c}" VARCHAR' for c in columnas) + ")")
        marcas = ", ".join("?" for _ in columnas)
        con.executemany(
            f"INSERT INTO t VALUES ({marcas})", [[fila.get(c) for c in columnas] for fila in filas]
        )
        con.execute("COPY t TO ? (FORMAT parquet)", [str(archivo)])


def _mart(warehouse: Path) -> list[tuple]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(
            f"SELECT {COLUMNAS_MART} FROM main.mart_contratos_mensual ORDER BY mes"
        ).fetchall()


def _fallidas(resultado) -> set[str]:
    """Los nodos que fallaron o dieron error; si dbt ni siquiera corrió, su excepción."""
    if resultado.result is None:
        return {f"dbt no corrió: {resultado.exception}"}
    return {r.node.name for r in resultado.result.results if str(r.status) in {"fail", "error"}}


@pytest.mark.parametrize("variable", ["RADAR_RAW", "RADAR_WAREHOUSE"])
def test_dbt_con_variable_vacia_usa_la_ruta_por_defecto(
    alcance, crear_api, correr_dbt, tmp_path, monkeypatch, variable
):
    monkeypatch.chdir(tmp_path)
    raw = tmp_path / "data" / "raw"
    warehouse = tmp_path / "data" / "warehouse" / "radar.duckdb"
    warehouse.parent.mkdir(parents=True)
    _extraer(alcance, crear_api, raw)
    resultado = correr_dbt(
        "" if variable == "RADAR_RAW" else raw,
        "" if variable == "RADAR_WAREHOUSE" else warehouse,
    )
    assert resultado.success, _fallidas(resultado)
    assert warehouse.is_file()
    assert len(_mart(warehouse)) == 3


def test_el_mart_agrega_por_mes_de_firma(alcance, crear_api, correr_dbt, tmp_path):
    raw, warehouse = _carpetas(tmp_path)
    _extraer(alcance, crear_api, raw)
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)
    # La firma del 31 de diciembre a las 23:59:59.900 cae en diciembre, no en enero.
    assert _mart(warehouse) == [
        (date(2025, 3, 1), "Atlántico", "Contratación directa", 1, Decimal("15000000.00"), DIA),
        (date(2025, 6, 1), "Atlántico", "Mínima cuantía", 1, Decimal("0.00"), DIA),
        (
            date(2025, 12, 1),
            "Atlántico",
            "Licitación pública Obra Publica",
            1,
            Decimal("850000000.00"),
            DIA,
        ),
    ]


def test_el_mart_suma_los_contratos_del_mismo_grupo(
    alcance, crear_api, correr_dbt, filas_sinteticas, tmp_path
):
    # Otro contrato directo en marzo, con centavos y firmado en el último instante del mes.
    otro = {
        "id_contrato": "CO1.PCCNTR.1000004",
        "departamento": "Atlántico",
        "modalidad_de_contratacion": "Contratación directa",
        "fecha_de_firma": "2025-03-31T23:59:59.999",
        "valor_del_contrato": "1000000.50",
    }
    raw, warehouse = _carpetas(tmp_path)
    _extraer(alcance, crear_api, raw, filas={"contratos": [*filas_sinteticas["contratos"], otro]})
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)
    marzo = _mart(warehouse)[0]
    assert marzo == (
        date(2025, 3, 1),
        "Atlántico",
        "Contratación directa",
        2,
        Decimal("16000000.50"),
        DIA,
    )
    assert len(_mart(warehouse)) == 3


def test_el_mart_usa_solo_la_ultima_extraccion(alcance, crear_api, correr_dbt, tmp_path):
    raw, warehouse = _carpetas(tmp_path)
    # Una extracción vieja, con otro contrato y sin la columna valor_del_contrato.
    viejo = {
        "id_contrato": "CO1.PCCNTR.1999999",
        "departamento": "Atlántico",
        "modalidad_de_contratacion": "Contratación directa",
        "fecha_de_firma": "2025-01-15T00:00:00.000",
    }
    _escribir_raw(raw, "2026-01-01", [viejo], list(viejo))
    _extraer(alcance, crear_api, raw)
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)
    mart = _mart(warehouse)
    assert sum(fila[3] for fila in mart) == 3
    assert {fila[0] for fila in mart} == {date(2025, 3, 1), date(2025, 6, 1), date(2025, 12, 1)}
    assert {fila[5] for fila in mart} == {DIA}


def test_un_contrato_sin_firma_queda_en_staging_y_no_en_el_mart(
    alcance, crear_api, correr_dbt, filas_sinteticas, tmp_path
):
    """La foto completa trae contratos sin fecha de firma, y el mart agrupa por mes de firma."""
    sin_firma = {
        "id_contrato": "CO1.PCCNTR.1000004",
        "departamento": "Atlántico",
        "modalidad_de_contratacion": "Contratación directa",
        "valor_del_contrato": "1000000",
    }
    contratos = [*filas_sinteticas["contratos"], sin_firma]
    raw, warehouse = _carpetas(tmp_path)
    _extraer(alcance, crear_api, raw, anio=None, filas={"contratos": contratos})
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)
    with duckdb.connect(str(warehouse), read_only=True) as con:
        en_staging = con.execute(
            "SELECT count(*), count(fecha_de_firma) FROM main.stg_secop__contratos"
        ).fetchone()
    assert en_staging == (4, 3)
    mart = _mart(warehouse)
    assert sum(fila[3] for fila in mart) == 3
    assert sum(fila[4] for fila in mart) == Decimal("865000000.00")
    assert None not in {fila[0] for fila in mart}


def test_una_fecha_de_firma_que_no_convierte_detiene_el_build(
    correr_dbt, filas_sinteticas, tmp_path
):
    """Sin fecha es un caso conocido; una fecha que no se entiende, no: saldría del mart."""
    contratos = filas_sinteticas["contratos"]
    contratos[2]["fecha_de_firma"] = "marzo 4"
    raw, warehouse = _carpetas(tmp_path)
    escribir_raw(raw, {"contratos": contratos})
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert _fallidas(resultado) == {"source_convierte_secop_contratos_fecha_de_firma__fecha"}


def test_un_valor_escrito_que_no_convierte_detiene_el_build(correr_dbt, tmp_path):
    """Quedaría nulo en el staging, y nadie sabría que la fuente cambió su forma de escribir."""
    filas = {
        "contratos": [
            contrato(1, es_pyme="Tal vez", valor_facturado="5 millones", dias_adicionados="30.5"),
            contrato(2, duraci_n_del_contrato="1.5 Mes(es)"),
            contrato(3, duraci_n_del_contrato="6 Lustro(s)"),
        ],
        "procesos": [proceso(numero) for numero in (1, 2)] + [proceso(3, precio_base="caro")],
        "adiciones": [adicion(1, del_contrato=1, fecharegistro="ayer")],
        "modificaciones": [modificacion(1, del_contrato=1, valor_modificacion="el doble")],
        "proveedores": [proveedor(1, espyme="Tal vez")],
    }
    raw, warehouse = _carpetas(tmp_path)
    escribir_raw(raw, filas)
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert _fallidas(resultado) == {
        f"source_convierte_secop_{columna}"
        for columna in (
            "contratos_es_pyme__si_no",
            "contratos_valor_facturado__monto",
            "contratos_dias_adicionados__entero",
            "contratos_duraci_n_del_contrato__duracion",
            "contratos_duraci_n_del_contrato__unidad_de_duracion",
            "procesos_precio_base__monto",
            "adiciones_fecharegistro__fecha",
            "modificaciones_valor_modificacion__monto_grande",
            "proveedores_espyme__si_no",
        )
    }


def test_una_fecha_mala_de_una_extraccion_vieja_no_detiene_el_build(
    correr_dbt, filas_sinteticas, tmp_path
):
    """La fuente la corrigió: solo cuenta lo que trae la extracción más reciente."""
    primero, *otros = filas_sinteticas["contratos"]
    raw, warehouse = _carpetas(tmp_path)
    escribir_raw(raw, {"contratos": [{**primero, "fecha_de_firma": "31/12/2025"}]}, "2026-12-20")
    escribir_raw(raw, {"contratos": [{**primero, "fecha_de_firma": None}, *otros]}, "2026-12-21")
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)


def test_un_contrato_repetido_detiene_el_build(correr_dbt, filas_sinteticas, tmp_path):
    raw, warehouse = _carpetas(tmp_path)
    primero = filas_sinteticas["contratos"][0]
    escribir_raw(raw, {"contratos": [primero, primero]})
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert "unique_stg_secop__contratos_id_contrato" in _fallidas(resultado)


def test_un_valor_que_no_convierte_detiene_el_build(
    alcance, crear_api, correr_dbt, filas_sinteticas, tmp_path
):
    contratos = filas_sinteticas["contratos"]
    contratos[2]["valor_del_contrato"] = "No Definido"
    raw, warehouse = _carpetas(tmp_path)
    _extraer(alcance, crear_api, raw, filas={"contratos": contratos})
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert "not_null_stg_secop__contratos_valor_del_contrato" in _fallidas(resultado)
