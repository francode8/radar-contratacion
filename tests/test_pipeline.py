"""El corte vertical completo: extracción → dbt → exportación, y el objetivo ``make pipeline``."""

import shutil
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from radar.export.parquet import exportar
from radar.extract.contratos import extraer_contratos

RAIZ = Path(__file__).resolve().parents[1]
DIA = date(2026, 12, 21)


def test_corte_vertical_sin_internet(alcance, crear_api, correr_dbt, tmp_path):
    carpeta = tmp_path / "carpeta con tildes ó"
    raw, warehouse = carpeta / "raw", carpeta / "warehouse" / "radar.duckdb"
    cliente, _ = crear_api()
    extraer_contratos(cliente, alcance, raw, anio=2025, fecha_extraccion=DIA)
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


def _plan_de_make(*argumentos: str) -> str:
    """Lo que correría ``make pipeline``, sin correrlo (``make -n``)."""
    resultado = subprocess.run(
        ["make", "-n", "pipeline", *argumentos],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        check=True,
    )
    return resultado.stdout


@pytest.mark.skipif(shutil.which("make") is None, reason="make no está disponible")
def test_make_pipeline_corre_los_tres_pasos_en_orden():
    salida = _plan_de_make()
    pasos = ["radar.extract.contratos --anio 2025", "dbt build", "radar.export.parquet"]
    posiciones = [salida.find(paso) for paso in pasos]
    assert -1 not in posiciones, salida
    assert posiciones == sorted(posiciones)
    assert "radar.extract.contratos --anio 2024" in _plan_de_make("ANIO=2024")
