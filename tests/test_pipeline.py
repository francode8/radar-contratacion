"""El corte vertical completo: extracción → dbt → exportación, y el objetivo ``make pipeline``."""

import os
import re
import shlex
import shutil
import subprocess
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from radar.export import parquet
from radar.export.parquet import exportar
from radar.extract import foto, manifiesto
from radar.extract.cliente import ClienteSocrata
from radar.extract.foto import extraer_foto

RAIZ = Path(__file__).resolve().parents[1]
DIA = date(2026, 12, 21)
PASOS = ("python -m radar.extract", "dbt build", "python -m radar.export.parquet")
necesita_make = pytest.mark.skipif(shutil.which("make") is None, reason="make no está disponible")


def test_corte_vertical_sin_internet(alcance, crear_api, correr_dbt, tmp_path):
    carpeta = tmp_path / "carpeta con tildes ó"
    raw, warehouse = carpeta / "raw", carpeta / "warehouse" / "radar.duckdb"
    cliente, _ = crear_api()
    extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA)
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success
    [resumen] = exportar(warehouse, carpeta / "export")
    assert resumen.filas == 3
    with duckdb.connect() as con:
        filas = con.execute(
            "SELECT * FROM read_parquet(?) ORDER BY mes", [str(resumen.archivo)]
        ).fetchall()
        metadatos = dict(
            con.execute(
                "SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)",
                [str(resumen.archivo)],
            ).fetchall()
        )
    assert filas == [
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
    assert metadatos["licencia"] == "CC BY-SA 4.0"
    assert metadatos["fecha_extraccion"] == "2026-12-21"


def _plan_de_make(objetivo: str, *argumentos: str) -> list[str]:
    """Las líneas que correría ``make <objetivo>``, sin correrlo (``make -n``).

    Sin las variables de la terminal ni las de un ``make`` que esté corriendo las pruebas.
    """
    ajenas = {"ANIO", "MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "MAKELEVEL"}
    entorno = {
        nombre: valor
        for nombre, valor in os.environ.items()
        if nombre not in ajenas and not nombre.startswith("RADAR_")
    }
    resultado = subprocess.run(
        ["make", "-n", objetivo, *argumentos],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        check=True,
    )
    return resultado.stdout.splitlines()


def _comandos(plan: list[str]) -> list[str]:
    """La línea de cada paso, en el orden en que corren."""
    return [linea for linea in plan if any(paso in linea for paso in PASOS)]


@necesita_make
def test_make_pipeline_corre_los_tres_pasos_en_orden():
    plan = _plan_de_make("pipeline")
    comandos = _comandos(plan)
    assert len(comandos) == 3
    assert all(paso in comando for paso, comando in zip(PASOS, comandos, strict=True))
    assert not [linea for linea in plan if "--anio" in linea or "RADAR_" in linea]


@necesita_make
def test_make_con_un_anio_trabaja_en_data_prueba():
    plan = _plan_de_make("pipeline", "ANIO=2024")
    comandos = _comandos(plan)
    assert len(comandos) == 3
    assert comandos[0].endswith("--anio 2024")
    for comando in comandos:
        assert dict(re.findall(r"\b(RADAR_\w+)=(\S+)", comando)) == {
            "RADAR_RAW": "data/prueba/raw",
            "RADAR_WAREHOUSE": "data/prueba/warehouse/radar.duckdb",
            "RADAR_EXPORT": "data/prueba/export",
        }
    assert "mkdir -p data/prueba/warehouse" in plan


@necesita_make
def test_un_anio_posterior_no_cambia_lo_que_lee_make_build(
    alcance, crear_api, correr_dbt, filas_sinteticas, tmp_path, monkeypatch
):
    """dbt lee la fecha más reciente: en la misma carpeta, el mart quedaría con un solo año."""
    contratos = filas_sinteticas["contratos"]
    contratos[1]["fecha_de_firma"] = "2024-05-02T09:00:00.000"
    monkeypatch.chdir(tmp_path)
    datos = tmp_path / "data"
    raw, warehouse = datos / "raw", datos / "warehouse" / "radar.duckdb"
    monkeypatch.setattr(foto, "RUTA_RAW", raw)
    monkeypatch.setattr(foto, "RUTA_PRUEBA", datos / "prueba" / "raw")
    monkeypatch.setattr(parquet, "RUTA_WAREHOUSE", warehouse)
    monkeypatch.setattr(parquet, "RUTA_EXPORT", datos / "export")

    def _archivos_de_produccion():
        return {
            ruta.relative_to(datos): manifiesto.sha256(ruta)
            for carpeta in (raw, warehouse.parent, datos / "export")
            for ruta in carpeta.rglob("*")
            if ruta.is_file()
        }

    def _anios_del_mart() -> list[tuple[int, int]]:
        assert correr_dbt(raw, warehouse).success
        with duckdb.connect(str(warehouse), read_only=True) as con:
            return con.execute(
                "SELECT year(mes), sum(contratos) FROM main.mart_contratos_mensual "
                "GROUP BY ALL ORDER BY ALL"
            ).fetchall()

    extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    antes = _anios_del_mart()
    assert antes == [(2024, 1), (2025, 2)]
    [resumen] = exportar(warehouse, datos / "export")
    originales = _archivos_de_produccion()

    # Las opciones de cada comando pueden cambiar la carpeta que indica el entorno.
    extraer, construir, publicar = _comandos(_plan_de_make("pipeline", "ANIO=2025"))
    despues = DIA + timedelta(days=2)
    monkeypatch.setattr(foto, "hoy_en_colombia", lambda: despues)
    monkeypatch.setattr(ClienteSocrata, "desde_entorno", classmethod(lambda cls: crear_api()[0]))
    monkeypatch.setenv("RADAR_RAW", re.search(r"RADAR_RAW=(\S+)", extraer)[1])
    assert foto.main(shlex.split(extraer.split(PASOS[0])[1])) == 0
    prueba = manifiesto.leer(foto.particion(foto.RUTA_PRUEBA, "contratos", despues))
    assert prueba["resultado"]["filas"] == 2

    rutas = dict(re.findall(r"\b(RADAR_\w+)=(\S+)", construir))
    assert correr_dbt(rutas["RADAR_RAW"], rutas["RADAR_WAREHOUSE"]).success
    for nombre, valor in re.findall(r"\b(RADAR_\w+)=(\S+)", publicar):
        monkeypatch.setenv(nombre, valor)
    assert parquet.main(shlex.split(publicar.split(PASOS[2])[1])) == 0
    assert _archivos_de_produccion() == originales
    assert (datos / "prueba" / "export" / resumen.archivo.name).is_file()
    assert _anios_del_mart() == antes
