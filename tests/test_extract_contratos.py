"""Pruebas del extractor mínimo de contratos (F2), contra el doble de la API (sin internet)."""

from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import pytest

from radar.extract import contratos
from radar.extract.carga import ErrorDeCarga
from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata
from radar.extract.contratos import (
    COLUMNAS_NECESARIAS,
    archivo_raw,
    extraer_contratos,
    hoy_en_colombia,
)

DIA = date(2026, 12, 21)
CONTRATOS = "jbjy-vk9h"


def _leer(archivo: Path) -> tuple[list[tuple[str, str]], int]:
    """Columnas y tipos del Parquet, y sus filas, sin las columnas de la partición."""
    with duckdb.connect() as con:
        origen = "read_parquet(?, hive_partitioning = false)"
        columnas = [
            (nombre, tipo)
            for nombre, tipo, *_ in con.execute(
                f"DESCRIBE SELECT * FROM {origen}", [str(archivo)]
            ).fetchall()
        ]
        filas = con.execute(f"SELECT count(*) FROM {origen}", [str(archivo)]).fetchone()[0]
    return columnas, filas


def _todo(carpeta: Path) -> list[str]:
    """Todo lo que hay bajo la carpeta (archivos y subcarpetas), como rutas relativas."""
    return sorted(str(ruta.relative_to(carpeta)) for ruta in carpeta.rglob("*"))


def _sin_columna(alcance, columna: str):
    dataset = alcance.datasets["contratos"]
    recortado = replace(dataset, columnas=tuple(c for c in dataset.columnas if c != columna))
    return replace(alcance, datasets={**alcance.datasets, "contratos": recortado})


def _usar_cliente(monkeypatch, cliente: ClienteSocrata) -> None:
    monkeypatch.setattr(ClienteSocrata, "desde_entorno", classmethod(lambda cls, **_: cliente))


def test_escribe_el_parquet_en_su_particion(alcance, crear_api, tmp_path):
    cliente, _ = crear_api()
    raw = tmp_path / "raw"
    extraccion = extraer_contratos(cliente, alcance, raw, anio=2025, fecha_extraccion=DIA)
    esperado = raw / "contratos" / "fecha_extraccion=2026-12-21" / "contratos_2025.parquet"
    assert extraccion.archivo == esperado
    assert archivo_raw(raw, DIA, 2025) == esperado
    columnas, filas = _leer(esperado)
    assert columnas == [(c, "VARCHAR") for c in alcance.datasets["contratos"].columnas]
    assert filas == 3
    assert extraccion.resumen.filas == 3
    assert _todo(raw) == [
        "contratos",
        "contratos/fecha_extraccion=2026-12-21",
        "contratos/fecha_extraccion=2026-12-21/contratos_2025.parquet",
    ]


def test_toda_peticion_lleva_select_de_la_lista_blanca(alcance, crear_api, tmp_path):
    cliente, api = crear_api()
    extraer_contratos(cliente, alcance, tmp_path / "raw", anio=2025, fecha_extraccion=DIA)
    lista_blanca = list(alcance.datasets["contratos"].columnas)
    csv = [p for p in api.peticiones if p.url.path == f"/resource/{CONTRATOS}.csv"]
    conteos = [p for p in api.peticiones if p.url.path == f"/resource/{CONTRATOS}.json"]
    assert csv and conteos
    assert len(csv) + len(conteos) == len(api.peticiones)
    assert all(p.url.params["$select"].split(",") == lista_blanca for p in csv)
    assert all(p.url.params["$select"] == "count(*) AS n" for p in conteos)


def test_filtra_por_departamento_y_anio(alcance, crear_api, tmp_path):
    cliente, api = crear_api()
    extraer_contratos(cliente, alcance, tmp_path / "raw", anio=2025, fecha_extraccion=DIA)
    where = (
        "(departamento in('Atlántico')) AND "
        "(fecha_de_firma >= '2025-01-01T00:00:00' AND fecha_de_firma < '2026-01-01T00:00:00')"
    )
    assert api.peticiones
    assert all(p.url.params["$where"] == where for p in api.peticiones)


def test_si_el_conteo_no_cuadra_no_queda_parquet(alcance, crear_api, tmp_path):
    raw = tmp_path / "raw"
    previo = archivo_raw(raw, DIA, 2025)
    previo.parent.mkdir(parents=True)
    previo.write_bytes(b"extraccion anterior")
    cliente, _ = crear_api(conteos={CONTRATOS: 99})
    with pytest.raises(ErrorDeCarga, match="la API cuenta 99 filas, pero se descargaron 3"):
        extraer_contratos(cliente, alcance, raw, anio=2025, fecha_extraccion=DIA)
    assert previo.read_bytes() == b"extraccion anterior"
    assert _todo(raw) == [
        "contratos",
        "contratos/fecha_extraccion=2026-12-21",
        "contratos/fecha_extraccion=2026-12-21/contratos_2025.parquet",
    ]


def test_un_anio_sin_contratos_falla_y_deja_el_raw_como_estaba(alcance, crear_api, tmp_path):
    raw = tmp_path / "raw"
    cliente, _ = crear_api()
    previo = extraer_contratos(cliente, alcance, raw, anio=2025, fecha_extraccion=DIA).archivo
    contenido = previo.read_bytes()
    antes = _todo(raw)

    cliente, _ = crear_api(filas={"contratos": []})
    with pytest.raises(ErrorDeCarga, match="no trae contratos firmados en 2015"):
        extraer_contratos(cliente, alcance, raw, anio=2015, fecha_extraccion=date(2026, 12, 22))

    assert previo.read_bytes() == contenido
    assert _todo(raw) == antes


def test_si_falla_la_api_no_queda_parquet(alcance, crear_api, tmp_path):
    raw = tmp_path / "raw"
    cliente, _ = crear_api(fallar_en=CONTRATOS)
    with pytest.raises(ErrorDeSocrata):
        extraer_contratos(cliente, alcance, raw, anio=2025, fecha_extraccion=DIA)
    assert _todo(raw) == []


def test_repetir_el_mismo_dia_reescribe_solo_ese_archivo(
    alcance, crear_api, filas_sinteticas, tmp_path
):
    raw = tmp_path / "raw"
    for _ in range(2):
        cliente, _ = crear_api()
        extraer_contratos(cliente, alcance, raw, anio=2025, fecha_extraccion=DIA)
    de_2025 = archivo_raw(raw, DIA, 2025)
    assert _todo(raw / "contratos") == [
        "fecha_extraccion=2026-12-21",
        "fecha_extraccion=2026-12-21/contratos_2025.parquet",
    ]
    assert _leer(de_2025)[1] == 3

    antes = (de_2025.read_bytes(), de_2025.stat().st_mtime_ns)
    de_antes = {**filas_sinteticas["contratos"][0], "fecha_de_firma": "2024-03-04T10:15:00.000"}
    cliente, _ = crear_api(filas={"contratos": [de_antes]})
    extraer_contratos(cliente, alcance, raw, anio=2024, fecha_extraccion=DIA)
    assert archivo_raw(raw, DIA, 2024).is_file()
    assert (de_2025.read_bytes(), de_2025.stat().st_mtime_ns) == antes


@pytest.mark.parametrize("columna", COLUMNAS_NECESARIAS)
def test_falla_sin_pedir_nada_si_falta_una_columna_que_usa_el_mart(
    alcance, crear_api, tmp_path, columna
):
    cliente, api = crear_api()
    with pytest.raises(ErrorDeCarga, match=columna):
        extraer_contratos(
            cliente,
            _sin_columna(alcance, columna),
            tmp_path / "raw",
            anio=2025,
            fecha_extraccion=DIA,
        )
    assert api.peticiones == []


def test_falla_sin_pedir_nada_si_el_alcance_no_filtra_por_departamento(
    alcance, crear_api, tmp_path
):
    dataset = replace(alcance.datasets["contratos"], filtro_departamento=None)
    sin_filtro = replace(alcance, datasets={**alcance.datasets, "contratos": dataset})
    cliente, api = crear_api()
    with pytest.raises(ErrorDeCarga, match="filtro_departamento"):
        extraer_contratos(cliente, sin_filtro, tmp_path / "raw", anio=2025, fecha_extraccion=DIA)
    assert api.peticiones == []


@pytest.mark.parametrize("anio", [2014, DIA.year + 1])
def test_main_rechaza_un_anio_fuera_del_alcance(monkeypatch, tmp_path, capsys, anio):
    def sin_cliente(cls, **_):
        raise AssertionError("no debía crear el cliente")

    monkeypatch.setattr(contratos, "hoy_en_colombia", lambda: DIA)
    monkeypatch.setattr(ClienteSocrata, "desde_entorno", classmethod(sin_cliente))
    assert contratos.main(["--anio", str(anio), "--raw", str(tmp_path / "raw")]) != 0
    assert "entre 2015 y 2026" in capsys.readouterr().err
    assert not (tmp_path / "raw").exists()


def test_main_sin_token_avisa_y_resume(crear_api, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(contratos, "hoy_en_colombia", lambda: DIA)
    cliente, _ = crear_api()
    _usar_cliente(monkeypatch, cliente)
    raw = tmp_path / "raw"
    assert contratos.main(["--raw", str(raw)]) == 0
    salida = capsys.readouterr()
    assert "sin SOCRATA_APP_TOKEN" in salida.err
    assert "3 filas" in salida.out
    assert str(raw / "contratos" / "fecha_extraccion=2026-12-21" / "contratos_2025.parquet") in (
        salida.out
    )


def test_main_con_error_de_la_api_sale_con_1_y_sin_traza(crear_api, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(contratos, "hoy_en_colombia", lambda: DIA)
    cliente, _ = crear_api(fallar_en=CONTRATOS)
    _usar_cliente(monkeypatch, cliente)
    assert contratos.main(["--raw", str(tmp_path / "raw")]) == 1
    error = capsys.readouterr().err
    assert f"Error: No se pudo consultar {CONTRATOS} en datos.gov.co tras 7 intentos" in error
    assert "Traceback" not in error


def test_el_token_no_aparece_en_la_salida_ni_en_el_parquet(
    crear_api, monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(contratos, "hoy_en_colombia", lambda: DIA)
    cliente, _ = crear_api(token="tok-secreto-xyz")
    _usar_cliente(monkeypatch, cliente)
    raw = tmp_path / "raw"
    assert contratos.main(["--raw", str(raw)]) == 0
    salida = capsys.readouterr()
    assert "tok-secreto-xyz" not in salida.out + salida.err
    assert "sin SOCRATA_APP_TOKEN" not in salida.err
    archivos = [ruta for ruta in raw.rglob("*") if ruta.is_file()]
    assert archivos
    assert all(b"tok-secreto-xyz" not in ruta.read_bytes() for ruta in archivos)


def test_funciona_en_ruta_con_espacios_y_tildes(alcance, crear_api, tmp_path):
    raw = tmp_path / "carpeta con tildes ó" / "raw"
    cliente, _ = crear_api()
    extraccion = extraer_contratos(cliente, alcance, raw, anio=2025, fecha_extraccion=DIA)
    assert extraccion.archivo == archivo_raw(raw, DIA, 2025)
    assert _leer(extraccion.archivo)[1] == 3


@pytest.mark.parametrize(
    ("ahora", "hoy"),
    [
        (datetime(2026, 12, 22, 3, 0, tzinfo=UTC), date(2026, 12, 21)),
        (datetime(2026, 12, 22, 4, 59, tzinfo=UTC), date(2026, 12, 21)),
        (datetime(2026, 12, 22, 5, 0, tzinfo=UTC), date(2026, 12, 22)),
    ],
)
def test_hoy_en_colombia_usa_utc_menos_5(ahora, hoy):
    assert hoy_en_colombia(ahora) == hoy
