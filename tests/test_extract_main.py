"""El comando ``python -m radar.extract``: opciones, avisos, resumen y errores."""

import errno
import logging
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest

from radar.extract import foto, manifiesto
from radar.extract.cliente import ClienteSocrata
from radar.extract.foto import particion

DIA = date(2026, 12, 22)
TOKEN = "tok-secreto-xyz"
RUTA_RAW = foto.RUTA_RAW
RUTA_PRUEBA = foto.RUTA_PRUEBA


@pytest.fixture(autouse=True)
def entorno(monkeypatch, tmp_path):
    """Un día fijo, sin las variables de la terminal y lejos de ``data/``, aunque algo falle."""
    monkeypatch.setattr(foto, "hoy_en_colombia", lambda: DIA)
    monkeypatch.setattr(foto, "RUTA_RAW", tmp_path / "data" / "raw")
    monkeypatch.setattr(foto, "RUTA_PRUEBA", tmp_path / "data" / "prueba" / "raw")
    monkeypatch.delenv("RADAR_RAW", raising=False)


@pytest.fixture
def usar_api(crear_api, monkeypatch):
    """Hace que el comando use una API falsa, y la devuelve."""

    def _usar(**opciones):
        cliente, api = crear_api(**opciones)
        monkeypatch.setattr(ClienteSocrata, "desde_entorno", classmethod(lambda cls, **_: cliente))
        return api

    return _usar


@pytest.fixture
def sin_cliente(monkeypatch):
    def _fallar(cls, **_):
        raise AssertionError("no debía crear el cliente")

    monkeypatch.setattr(ClienteSocrata, "desde_entorno", classmethod(_fallar))


@pytest.mark.usefixtures("sin_cliente")
@pytest.mark.parametrize("anio", [2014, DIA.year + 1])
def test_un_anio_fuera_del_alcance_sale_con_2(tmp_path, capsys, anio):
    assert foto.main(["--anio", str(anio), "--raw", str(tmp_path / "raw")]) == 2
    error = capsys.readouterr().err
    assert error == f"Error: el año debe estar entre 2015 y 2026, y llegó {anio}.\n"
    assert not (tmp_path / "raw").exists()


@pytest.mark.usefixtures("sin_cliente")
@pytest.mark.parametrize("tam_lote", ["0", "-5"])
def test_un_lote_sin_ids_sale_con_2(tmp_path, capsys, tam_lote):
    assert foto.main(["--tam-lote", tam_lote, "--raw", str(tmp_path / "raw")]) == 2
    assert "--tam-lote" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("en_github", "comienzo"), [("true", "::warning::"), ("false", "Aviso: "), (None, "Aviso: ")]
)
def test_en_github_el_aviso_sale_en_la_pagina_de_la_corrida(
    usar_api, monkeypatch, tmp_path, capsys, en_github, comienzo
):
    """Un secret vacío no detiene nada, y nadie abre el registro de una corrida que salió bien."""
    if en_github is not None:
        monkeypatch.setenv("GITHUB_ACTIONS", en_github)
    usar_api()
    assert foto.main(["--raw", str(tmp_path / "raw")]) == 0
    assert f"{comienzo}Sin SOCRATA_APP_TOKEN" in capsys.readouterr().err.splitlines()[0]


@pytest.mark.parametrize(("en_github", "comienzo"), [("true", "::error::"), ("false", "Error: ")])
def test_un_error_de_la_api_sale_con_1_y_sin_traza(
    alcance, usar_api, monkeypatch, tmp_path, capsys, en_github, comienzo
):
    monkeypatch.setenv("GITHUB_ACTIONS", en_github)
    contratos = alcance.datasets["contratos"].id
    usar_api(fallar_en=contratos)
    assert foto.main(["--raw", str(tmp_path / "raw")]) == 1
    error = capsys.readouterr().err
    assert f"\n{comienzo}No se pudo consultar {contratos} en datos.gov.co tras 7 intentos" in error
    assert "Traceback" not in error


def test_un_error_de_carga_sale_con_1_y_sin_traza(usar_api, tmp_path, capsys):
    usar_api(filas={"contratos": []})
    assert foto.main(["--raw", str(tmp_path / "raw")]) == 1
    error = capsys.readouterr().err
    assert "Error: La API no trae contratos del alcance entre 2015 y 2026." in error
    assert "Traceback" not in error


def test_un_disco_lleno_sale_con_1_y_sin_traza(usar_api, monkeypatch, tmp_path, capsys):
    def _sin_espacio(self, *_, **__):
        raise OSError(errno.ENOSPC, "No space left on device")

    usar_api()
    monkeypatch.setattr(Path, "write_text", _sin_espacio)
    raw = tmp_path / "raw"
    assert foto.main(["--raw", str(raw)]) == 1
    error = capsys.readouterr().err
    assert f"Error: no se pudo escribir en {raw}: [Errno 28] No space left on device" in error
    assert "Traceback" not in error
    assert list(raw.iterdir()) == []


@pytest.mark.parametrize(
    "clase", [duckdb.IOException, duckdb.ConversionException, duckdb.InternalException]
)
def test_un_error_de_duckdb_solo_muestra_su_clase(clase, usar_api, monkeypatch, tmp_path, capsys):
    """Su texto puede traer el valor que no pudo leer, y en GitHub el registro es público."""

    def _fallar(*_):
        raise clase("Could not convert string 'Persona Ficticia Uno' to INT32")

    usar_api()
    monkeypatch.setattr(foto, "_escribir_parquet", _fallar)
    assert foto.main(["--raw", str(tmp_path / "raw")]) == 1
    error = capsys.readouterr().err
    assert f"({clase.__name__})" in error
    assert "Persona" not in error and "Traceback" not in error


def test_radar_raw_decide_la_carpeta_y_raw_manda_sobre_ella(
    usar_api, monkeypatch, tmp_path, capsys
):
    por_entorno, por_opcion = tmp_path / "carpeta con tildes ó", tmp_path / "otra"
    monkeypatch.setenv("RADAR_RAW", str(por_entorno))
    usar_api()
    assert foto.main([]) == 0
    assert particion(por_entorno, "contratos", DIA).is_dir()
    assert str(por_entorno) in capsys.readouterr().out
    usar_api()
    assert foto.main(["--raw", str(por_opcion)]) == 0
    assert particion(por_opcion, "contratos", DIA).is_dir()


@pytest.mark.parametrize("valor", [None, "", "  ", " crudo "])
def test_radar_raw_conserva_los_espacios_y_vacia_usa_data_raw(
    usar_api, monkeypatch, tmp_path, valor
):
    monkeypatch.chdir(tmp_path)
    if valor is not None:
        monkeypatch.setenv("RADAR_RAW", valor)
    assert Path(__file__).resolve().parents[1] / "data" / "raw" == RUTA_RAW
    usar_api()
    assert foto.main([]) == 0
    destino = tmp_path / valor if valor else tmp_path / "data" / "raw"
    assert particion(destino, "contratos", DIA).is_dir()


def test_resume_lo_que_trajo_y_lo_que_costo_cada_tabla(alcance, usar_api, tmp_path, capsys):
    api = usar_api()
    api.fallas[alcance.datasets["procesos"].id] = [503]
    assert foto.main(["--raw", str(tmp_path / "raw")]) == 0
    salida = capsys.readouterr().out
    assert "Foto completa" in salida
    lineas = [re.split(r"\s{2,}", linea.strip()) for linea in salida.splitlines()]
    tabla = lineas[lineas.index(["tabla", "filas", "páginas", "consultas", "reintentos", "s"]) :]
    assert [linea[:5] for linea in tabla[1:6]] == [
        ["contratos", "3", "13", "27", "0"],
        ["procesos", "3", "1", "3", "1"],
        ["adiciones", "2", "1", "2", "0"],
        ["modificaciones", "2", "1", "2", "0"],
        ["proveedores", "2", "1", "2", "0"],
    ]
    assert all(re.fullmatch(r"\d+,\d", linea[5]) for linea in tabla[1:6])


def test_tam_lote_llega_a_la_descarga(usar_api, tmp_path, capsys):
    usar_api()
    assert foto.main(["--tam-lote", "1", "--raw", str(tmp_path / "raw")]) == 0
    assert re.search(r"adiciones +2 +3 +6 +0 ", capsys.readouterr().out)


def test_el_anio_en_curso_es_valido(usar_api, filas_sinteticas, tmp_path):
    filas_sinteticas["contratos"][0]["fecha_de_firma"] = "2026-03-04T10:15:00.000"
    usar_api()
    assert foto.main(["--anio", str(DIA.year), "--raw", str(tmp_path / "raw")]) == 0


def test_un_anio_sin_raw_deja_solo_la_prueba_y_su_manifiesto(usar_api):
    assert RUTA_RAW.parent / "prueba" / "raw" == RUTA_PRUEBA
    usar_api()
    assert foto.main(["--anio", "2025"]) == 0
    assert not foto.RUTA_RAW.exists()
    datos = manifiesto.leer(particion(foto.RUTA_PRUEBA, "contratos", DIA))
    assert datos["foto_completa"] is False
    assert datos["alcance"]["anios"] == [2025, 2025]


def test_un_anio_lo_dice_en_el_resumen(usar_api, tmp_path, capsys):
    usar_api()
    assert foto.main(["--anio", "2025", "--raw", str(tmp_path / "raw")]) == 0
    salida = capsys.readouterr().out
    assert "2025" in salida
    assert "Foto completa" not in salida


def test_el_avance_sale_por_stderr_sin_ids_ni_consultas(usar_api, monkeypatch, tmp_path, capsys):
    """httpx registra cada URL en INFO, y las de los lotes llevan los IDs."""
    # basicConfig no actúa si ya hay manejadores, y pytest pone los suyos al empezar la prueba.
    monkeypatch.setattr(logging.getLogger(), "handlers", [])
    monkeypatch.setattr(logging.getLogger(), "level", logging.WARNING)
    usar_api()
    assert foto.main(["--raw", str(tmp_path / "raw")]) == 0
    avance = capsys.readouterr().err
    assert "contratos: 13 particiones" in avance
    assert "proveedores: 1 lote" in avance
    assert not [texto for texto in ("http", "CO1.", "700000001", "$where") if texto in avance]


def test_con_registro_en_info_no_salen_las_consultas_de_httpx(usar_api, caplog):
    caplog.set_level(logging.INFO)
    caplog.set_level(logging.INFO, logger="httpx")
    usar_api()
    assert foto.main([]) == 0
    assert "contratos: 13 particiones" in caplog.text
    assert "httpx" not in {registro.name for registro in caplog.records}


def test_el_token_no_aparece_en_ninguna_parte(usar_api, tmp_path, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    api = usar_api(token=TOKEN)
    assert foto.main(["--raw", str(tmp_path / "raw")]) == 0
    assert all(peticion.headers["X-App-Token"] == TOKEN for peticion in api.peticiones)
    salida = capsys.readouterr()
    assert "Sin SOCRATA_APP_TOKEN" not in salida.err
    assert TOKEN not in salida.out + salida.err + caplog.text
    archivos = [ruta for ruta in (tmp_path / "raw").rglob("*") if ruta.is_file()]
    assert len(archivos) == 10
    assert not [ruta for ruta in archivos if TOKEN.encode() in ruta.read_bytes()]


def test_se_corre_como_modulo():
    resultado = subprocess.run(
        [sys.executable, "-m", "radar.extract", "--help"], capture_output=True, text=True
    )
    assert resultado.returncode == 0, resultado.stderr
    for opcion in ("--anio", "--raw", "--tam-lote"):
        assert opcion in resultado.stdout
    assert "data/prueba/raw/" in resultado.stdout
