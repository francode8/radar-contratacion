"""Generador del seed ``umbrales_valor``: copia de la base los umbrales de la regla R08."""

import csv
from pathlib import Path

import duckdb
import pytest

from radar.semillas import umbrales

GRUPOS = """
    CREATE TABLE int_grupos__umbrales AS
    SELECT * FROM (VALUES
        ('801116', 'Suministros', true, 16.5, 0.25, 40, DATE '2026-12-22', DATE '2025-12-01'),
        ('801116', 'Obra, con coma', true, 16.5, 0.5, 31, DATE '2026-12-22', DATE '2025-12-01'),
        ('721411', 'Obra', true, 20.123456, 1.349, 1234, DATE '2026-12-22', DATE '2025-12-01'),
        ('721411', 'Obra', false, 21.0, 0.000001, 30, DATE '2026-12-22', DATE '2025-12-01')
    ) AS t (clase, tipo_de_contrato, es_persona, mediana_log, mad_log, contratos, foto, ipc_base)
"""
SEED = """\
clase,tipo_de_contrato,es_persona,mediana_log,mad_log,contratos,foto,ipc_base
721411,Obra,false,21.000000,0.000001,30,2026-12-22,2025-12-01
721411,Obra,true,20.123456,1.349000,1234,2026-12-22,2025-12-01
801116,"Obra, con coma",true,16.500000,0.500000,31,2026-12-22,2025-12-01
801116,Suministros,true,16.500000,0.250000,40,2026-12-22,2025-12-01
"""


@pytest.fixture
def base(tmp_path) -> Path:
    base = tmp_path / "radar.duckdb"
    with duckdb.connect(str(base)) as con:
        con.execute(GRUPOS)
    return base


@pytest.fixture
def archivo(tmp_path) -> Path:
    archivo = tmp_path / "umbrales_valor.csv"
    archivo.write_text("lo que había\n", encoding="utf-8")
    return archivo


def _correr(base: Path, archivo: Path) -> int:
    return umbrales.main(["--base", str(base), "--archivo", str(archivo)])


def test_make_umbrales_escribe_lo_mismo_dos_veces(base, archivo, capsys):
    """En orden y con seis decimales: así, un cambio en el archivo es un cambio en los umbrales."""
    for _ in range(2):
        assert _correr(base, archivo) == 0
        assert archivo.read_bytes().decode("utf-8") == SEED
    assert "Grupos: 4." in capsys.readouterr().out
    assert sorted(ruta.name for ruta in archivo.parent.iterdir()) == [
        "radar.duckdb",
        "umbrales_valor.csv",
    ]


def test_sin_base_dice_que_hacer(tmp_path, archivo, capsys):
    assert _correr(tmp_path / "no_existe.duckdb", archivo) == 1
    assert "corre make build" in capsys.readouterr().err
    assert archivo.read_text(encoding="utf-8") == "lo que había\n"


@pytest.mark.parametrize(
    "dano", ["DROP TABLE int_grupos__umbrales", "DELETE FROM int_grupos__umbrales"]
)
def test_sin_grupos_no_borra_los_que_hay(base, archivo, capsys, dano):
    """Pasa con una base de antes de la F8, o con la de un solo año."""
    with duckdb.connect(str(base)) as con:
        con.execute(dano)
    assert _correr(base, archivo) == 1
    assert "no tiene grupos" in capsys.readouterr().err
    assert archivo.read_text(encoding="utf-8") == "lo que había\n"


def test_si_falla_a_la_mitad_queda_el_de_antes(archivo):
    with pytest.raises(csv.Error):
        umbrales.escribir(archivo, [("721411", "Obra"), None])
    assert archivo.read_text(encoding="utf-8") == "lo que había\n"
