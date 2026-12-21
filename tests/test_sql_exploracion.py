"""Las consultas de ``sql/exploracion/`` corren sobre datos sintéticos y sus vistas tipan bien."""

from datetime import datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from radar.exploracion.consultas import ejecutar, leer_consultas
from radar.exploracion.muestra import descargar_muestra

CARPETA = Path(__file__).resolve().parents[1] / "sql" / "exploracion"
ARCHIVOS = sorted(CARPETA.glob("*.sql"))


def _consultas(archivo: Path):
    return leer_consultas(archivo.read_text(encoding="utf-8"))


def test_estan_los_once_archivos_y_tipos_va_primero():
    assert len(ARCHIVOS) == 11
    assert ARCHIVOS[0].name == "00_tipos.sql"


@pytest.mark.parametrize("archivo", ARCHIVOS, ids=lambda archivo: archivo.name)
def test_cada_archivo_tiene_consultas_con_titulo(archivo):
    titulos = [consulta.titulo for consulta in _consultas(archivo)]
    assert titulos
    assert len(set(titulos)) == len(titulos), "títulos repetidos"


@pytest.fixture
def muestra_sintetica(alcance, crear_api, tmp_path):
    """La muestra armada por ``descargar_muestra`` con la API falsa: las mismas tablas ``*_raw``."""
    base = tmp_path / "muestra.duckdb"
    descargar_muestra(crear_api()[0], alcance, base)
    with duckdb.connect(str(base), read_only=True) as con:
        yield con


def test_todas_las_consultas_corren_sobre_datos_sinteticos(muestra_sintetica):
    assert ARCHIVOS
    for archivo in ARCHIVOS:
        resultados = ejecutar(muestra_sintetica, _consultas(archivo))
        assert resultados, archivo.name


def test_vistas_tipadas_convierten_valores_y_fechas(muestra_sintetica):
    ejecutar(muestra_sintetica, _consultas(CARPETA / "00_tipos.sql"))

    def contrato(id_contrato: str, columnas: str):
        return muestra_sintetica.execute(
            f"SELECT {columnas} FROM contratos WHERE id_contrato = ?", [id_contrato]
        ).fetchall()[0]

    tipados = contrato("CO1.PCCNTR.1000002", "valor_del_contrato, fecha_de_firma, dias_adicionados")
    assert tipados == (
        Decimal("850000000.00"),
        datetime(2025, 12, 31, 23, 59, 59, 900000),
        30,
    )
    # «No Definido» en un campo numérico o de fecha queda nulo: no es cero ni una fecha.
    assert contrato("CO1.PCCNTR.1000003", "dias_adicionados, fecha_inicio_liquidacion") == (
        None,
        None,
    )
    # Los identificadores numéricos de la fuente se quedan como texto.
    assert contrato("CO1.PCCNTR.1000001", "nit_entidad, codigo_entidad") == (
        "890000001",
        "70000001",
    )
    assert muestra_sintetica.execute(
        "SELECT dias_extendidos, valor_modificacion FROM modificaciones "
        "WHERE identificador = 'MarketplaceCO10000001'"
    ).fetchall() == [(30, Decimal("50000000.00"))]


def test_entero_no_redondea_lo_que_no_es_entero(muestra_sintetica):
    # DuckDB convierte «30.5» a 31 con un CAST directo; la macro prefiere dejarlo nulo.
    ejecutar(muestra_sintetica, _consultas(CARPETA / "00_tipos.sql"))
    assert muestra_sintetica.execute(
        "SELECT entero('30.5'), entero('30.000000'), entero(' 7 '), entero('No Definido')"
    ).fetchall() == [(None, 30, 7, None)]


def _validacion(con):
    ejecutar(con, _consultas(CARPETA / "00_tipos.sql"))
    (resultado,) = ejecutar(con, _consultas(CARPETA / "10_validacion_manual.sql"))
    return resultado


def test_validacion_manual_trae_la_ultima_modificacion_publicada(muestra_sintetica):
    resultado = _validacion(muestra_sintetica)
    clave = resultado.columnas.index("id_contrato")
    filas = {
        fila[clave]: dict(zip(resultado.columnas, fila, strict=True)) for fila in resultado.filas
    }
    contrato = filas["CO1.PCCNTR.1000002"]
    assert (contrato["valor_ultima_modificacion"], contrato["aprobacion_ultima_modificacion"]) == (
        Decimal("50000000.00"),
        datetime(2026, 3, 2, 15, 0),
    )


def test_validacion_manual_no_trae_datos_del_proveedor(muestra_sintetica):
    # La hoja que sale de esta consulta se versiona en docs/perfilamiento.md.
    columnas = _validacion(muestra_sintetica).columnas
    assert [columna for columna in columnas if "proveedor" in columna] == []
