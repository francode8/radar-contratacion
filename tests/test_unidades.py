"""Las unidades de descarga: contratos por departamento y año, y lo demás por lotes de IDs."""

from dataclasses import replace

import duckdb
import pytest

from radar.extract.unidades import Unidad, lotes_de_ids, particiones_de_contratos

RESTO = "Atlántico sin firma entre 2015 y 2026"


def _la_traen(unidades: tuple[Unidad, ...], fila: dict[str, str | None]) -> list[str]:
    """Las unidades cuyo ``$where`` trae la fila, evaluado en DuckDB."""
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE fila AS SELECT ?::VARCHAR AS departamento, ?::VARCHAR AS fecha_de_firma",
            [fila["departamento"], fila["fecha_de_firma"]],
        )
        return [
            unidad.nombre
            for unidad in unidades
            if con.execute(f"SELECT count(*) FROM fila WHERE {unidad.where}").fetchone()[0]
        ]


def _la_aceptan(unidades: tuple[Unidad, ...], fila: dict[str, str | None]) -> list[str]:
    """Las unidades que dan la fila por suya cuando llega en el CSV."""
    return [u.nombre for u in unidades if u.pertenece(*(fila[columna] for columna in u.control))]


@pytest.mark.parametrize(
    ("fecha", "particion"),
    [
        (None, RESTO),
        ("2014-12-31T23:59:59.900", RESTO),
        ("2015-01-01T00:00:00.000", "Atlántico 2015"),
        ("2026-12-31T23:59:59.900", "Atlántico 2026"),
        ("2027-01-01T00:00:00.000", RESTO),
    ],
)
def test_cada_fecha_cae_en_una_sola_particion(alcance, fecha, particion):
    unidades = particiones_de_contratos(alcance, 2015, 2026, con_resto=True)
    assert len(unidades) == 13
    fila = {"departamento": "Atlántico", "fecha_de_firma": fecha}
    assert _la_traen(unidades, fila) == [particion]
    assert _la_aceptan(unidades, fila) == [particion]


def test_un_solo_anio_no_trae_el_resto(alcance):
    [unidad] = particiones_de_contratos(alcance, 2025, 2025, con_resto=False)
    assert unidad.nombre == "Atlántico 2025"
    sin_firma = {"departamento": "Atlántico", "fecha_de_firma": None}
    assert _la_traen((unidad,), sin_firma) == _la_aceptan((unidad,), sin_firma) == []


@pytest.mark.parametrize(
    ("fecha", "particion"),
    [("2025-06-01T00:00:00.000", "Bolívar 2025"), (None, "Bolívar sin firma entre 2025 y 2026")],
)
def test_dos_departamentos_tienen_particiones_separadas(alcance, fecha, particion):
    dos = replace(alcance, departamentos=("Atlántico", "Bolívar"))
    unidades = particiones_de_contratos(dos, 2025, 2026, con_resto=True)
    assert len(unidades) == 6
    fila = {"departamento": "Bolívar", "fecha_de_firma": fecha}
    assert _la_traen(unidades, fila) == [particion]
    assert _la_aceptan(unidades, fila) == [particion]


def test_los_lotes_traen_cada_id_una_vez_y_rechazan_los_ajenos():
    lotes = lotes_de_ids("codigo", ["b", None, "a", "", "b", "c"], 2)
    assert [(lote.nombre, lote.where) for lote in lotes] == [
        ("lote 1", "codigo in('a','b')"),
        ("lote 2", "codigo in('c')"),
    ]
    assert lotes[0].control == ("codigo",)
    assert [lotes[0].pertenece(codigo) for codigo in ("a", "b", "c", None)] == [
        True,
        True,
        False,
        False,
    ]
