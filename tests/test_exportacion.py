"""Pruebas del exportador de marts a Parquet, con bases DuckDB armadas en ``tmp_path``."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from radar import __version__
from radar.export import parquet
from radar.export.parquet import ErrorDeExportacion, ResumenExportacion, exportar

DIA = date(2026, 12, 21)
RUTAS = (parquet.RUTA_WAREHOUSE, parquet.RUTA_EXPORT)
COLUMNAS = {
    "mes": "DATE",
    "departamento": "VARCHAR",
    "modalidad_de_contratacion": "VARCHAR",
    "contratos": "BIGINT",
    "valor_contratos": "DECIMAL(18,2)",
    "fecha_extraccion": "DATE",
}
# Desordenadas a propósito: el Parquet sale ordenado por mes.
FILAS = [
    (date(2025, 6, 1), "Atlántico", "Mínima cuantía", 1, Decimal("0.00"), DIA),
    (date(2025, 3, 1), "Atlántico", "Contratación directa", 2, Decimal("16000000.50"), DIA),
]


@pytest.fixture(autouse=True)
def entorno(monkeypatch, tmp_path):
    """Sin las variables de la terminal y lejos de ``data/``, aunque algo falle."""
    monkeypatch.setattr(parquet, "RUTA_WAREHOUSE", tmp_path / "data" / "radar.duckdb")
    monkeypatch.setattr(parquet, "RUTA_EXPORT", tmp_path / "data" / "export")
    for variable in ("RADAR_WAREHOUSE", "RADAR_EXPORT"):
        monkeypatch.delenv(variable, raising=False)


def _base(carpeta: Path, filas=FILAS, columnas=COLUMNAS, nombre="radar.duckdb") -> Path:
    """Una base como la de dbt, con main.mart_contratos_mensual."""
    base = carpeta / nombre
    base.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(base)) as con:
        definicion = ", ".join(f'"{c}" {t}' for c, t in columnas.items())
        con.execute(f"CREATE TABLE main.mart_contratos_mensual ({definicion})")
        if filas:
            marcas = ", ".join("?" for _ in columnas)
            con.executemany(f"INSERT INTO main.mart_contratos_mensual VALUES ({marcas})", filas)
    return base


def _carpeta(tmp_path: Path) -> Path:
    return tmp_path / "carpeta con tildes ó"


def _leer(archivo: Path) -> tuple[list[tuple[str, str]], list[tuple]]:
    with duckdb.connect() as con:
        tipos = [
            (nombre, tipo)
            for nombre, tipo, *_ in con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)", [str(archivo)]
            ).fetchall()
        ]
        filas = con.execute("SELECT * FROM read_parquet(?)", [str(archivo)]).fetchall()
    return tipos, filas


def test_exporta_el_mart_con_sus_columnas_y_tipos(tmp_path):
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    resumen = exportar(_base(carpeta), salida)
    archivo = salida / "mart_contratos_mensual.parquet"
    assert resumen == [ResumenExportacion("mart_contratos_mensual", archivo, 2)]
    tipos, filas = _leer(archivo)
    assert tipos == list(COLUMNAS.items())
    assert filas == [FILAS[1], FILAS[0]]
    with duckdb.connect() as con:
        compresion = con.execute(
            "SELECT DISTINCT compression FROM parquet_metadata(?)", [str(archivo)]
        ).fetchall()
    assert compresion == [("SNAPPY",)]
    assert sorted(ruta.name for ruta in salida.iterdir()) == ["mart_contratos_mensual.parquet"]


def test_el_parquet_lleva_fuente_y_licencia(tmp_path):
    carpeta = _carpeta(tmp_path)
    exportar(_base(carpeta), carpeta / "export")
    archivo = carpeta / "export" / "mart_contratos_mensual.parquet"
    with duckdb.connect() as con:
        pares = con.execute(
            "SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)", [str(archivo)]
        ).fetchall()
    metadatos = dict(pares)
    assert metadatos["licencia"] == "CC BY-SA 4.0"
    assert "jbjy-vk9h" in metadatos["fuente"]
    assert metadatos["atribucion"] == (
        "Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co"
    )
    assert metadatos["generado_por"] == f"radar-contratacion {__version__}"
    assert metadatos["fecha_extraccion"] == "2026-12-21"


def test_exportar_no_publica_si_la_relectura_no_coincide(tmp_path, monkeypatch):
    """El Parquet se relee antes de publicarlo: si no es igual al mart, queda el anterior."""
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    archivo = salida / "mart_contratos_mensual.parquet"
    previo = archivo.read_bytes()

    def _no_coincide(*_argumentos) -> None:
        raise ErrorDeExportacion("la relectura no coincide")

    monkeypatch.setattr(parquet, "_verificar", _no_coincide)
    otra = _base(carpeta, filas=FILAS[:1], nombre="otra.duckdb")
    with pytest.raises(ErrorDeExportacion, match="la relectura no coincide"):
        exportar(otra, salida)
    assert archivo.read_bytes() == previo
    assert sorted(ruta.name for ruta in salida.iterdir()) == ["mart_contratos_mensual.parquet"]


def test_columna_no_declarada_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    archivo = salida / "mart_contratos_mensual.parquet"
    previo = archivo.read_bytes()

    con_documento = {**COLUMNAS, "documento_proveedor": "VARCHAR"}
    filas = [(*fila, "1000000001") for fila in FILAS]
    otra = _base(carpeta, filas=filas, columnas=con_documento, nombre="otra.duckdb")
    with pytest.raises(ErrorDeExportacion, match="documento_proveedor"):
        exportar(otra, salida)
    assert archivo.read_bytes() == previo
    assert sorted(ruta.name for ruta in salida.iterdir()) == ["mart_contratos_mensual.parquet"]


def test_columna_que_falta_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    sin_valor = {c: t for c, t in COLUMNAS.items() if c != "valor_contratos"}
    filas = [(*fila[:4], fila[5]) for fila in FILAS]
    with pytest.raises(ErrorDeExportacion, match="valor_contratos"):
        exportar(_base(carpeta, filas=filas, columnas=sin_valor), carpeta / "export")
    assert not (carpeta / "export" / "mart_contratos_mensual.parquet").exists()


def test_tipo_distinto_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    con_double = {**COLUMNAS, "valor_contratos": "DOUBLE"}
    with pytest.raises(ErrorDeExportacion, match=r"valor_contratos.*DOUBLE.*DECIMAL\(18,2\)"):
        exportar(_base(carpeta, columnas=con_double), carpeta / "export")
    assert not (carpeta / "export" / "mart_contratos_mensual.parquet").exists()


def test_sin_el_mart_falla_con_mensaje(tmp_path):
    carpeta = _carpeta(tmp_path)
    base = carpeta / "radar.duckdb"
    carpeta.mkdir()
    with duckdb.connect(str(base)) as con:
        con.execute("CREATE TABLE main.otra (x INTEGER)")
    with pytest.raises(ErrorDeExportacion, match="make build"):
        exportar(base, carpeta / "export")


def test_mart_vacio_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    with pytest.raises(ErrorDeExportacion, match="vacía"):
        exportar(_base(carpeta, filas=[]), carpeta / "export")
    assert not (carpeta / "export" / "mart_contratos_mensual.parquet").exists()


def test_main_sin_base_sale_con_1(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    codigo = parquet.main(
        ["--base", str(carpeta / "no-existe.duckdb"), "--salida", str(carpeta / "export")]
    )
    assert codigo == 1
    error = capsys.readouterr().err
    assert error.startswith("Error: no existe ")
    assert "make build" in error
    assert not (carpeta / "export").exists()


def test_main_exporta_y_resume(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    assert parquet.main(["--base", str(_base(carpeta)), "--salida", str(salida)]) == 0
    texto = capsys.readouterr().out
    assert "mart_contratos_mensual: 2 filas" in texto
    assert str(salida / "mart_contratos_mensual.parquet") in texto


def test_main_lee_las_carpetas_del_entorno(monkeypatch, tmp_path):
    carpeta = _carpeta(tmp_path)
    # dbt conserva hasta el espacio final del nombre de la base.
    monkeypatch.setenv("RADAR_WAREHOUSE", str(_base(carpeta, nombre="radar.duckdb ")))
    monkeypatch.setenv("RADAR_EXPORT", str(carpeta / "export"))
    assert parquet.main([]) == 0
    assert (carpeta / "export" / "mart_contratos_mensual.parquet").is_file()


def test_las_opciones_mandan_sobre_el_entorno(monkeypatch, tmp_path):
    carpeta = _carpeta(tmp_path)
    monkeypatch.setenv("RADAR_WAREHOUSE", str(carpeta / "no-existe.duckdb"))
    monkeypatch.setenv("RADAR_EXPORT", str(carpeta / "no se usa"))
    salida = carpeta / "export"
    assert parquet.main(["--base", str(_base(carpeta)), "--salida", str(salida)]) == 0
    assert (salida / "mart_contratos_mensual.parquet").is_file()
    assert not (carpeta / "no se usa").exists()


@pytest.mark.parametrize("valor", [None, ""])
def test_sin_variables_usa_las_carpetas_de_data(monkeypatch, tmp_path, valor):
    if valor is not None:
        for variable in ("RADAR_WAREHOUSE", "RADAR_EXPORT"):
            monkeypatch.setenv(variable, valor)
    datos = Path(__file__).resolve().parents[1] / "data"
    assert (datos / "warehouse" / "radar.duckdb", datos / "export") == RUTAS
    _base(tmp_path / "data")
    assert parquet.main([]) == 0
    assert (tmp_path / "data" / "export" / "mart_contratos_mensual.parquet").is_file()


def test_main_con_un_mart_que_no_cumple_sale_con_1(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    base = _base(carpeta, columnas={**COLUMNAS, "valor_contratos": "DOUBLE"})
    assert parquet.main(["--base", str(base), "--salida", str(carpeta / "export")]) == 1
    assert capsys.readouterr().err.startswith("Error: ")


def test_reexportar_reemplaza_el_archivo(tmp_path):
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    otras = [(date(2025, 1, 1), "Atlántico", "Mínima cuantía", 7, Decimal("70.00"), DIA)]
    exportar(_base(carpeta, filas=otras, nombre="otra.duckdb"), salida)
    assert _leer(salida / "mart_contratos_mensual.parquet")[1] == otras


def test_la_relectura_detecta_un_parquet_distinto_de_la_tabla(tmp_path):
    # La guarda contra un archivo escrito a medias o distinto: una fila de más la hace fallar.
    carpeta = _carpeta(tmp_path)
    base = _base(carpeta)
    archivo = carpeta / "distinto.parquet"
    columnas = ", ".join(COLUMNAS)
    consulta = f"SELECT {columnas} FROM main.mart_contratos_mensual"
    with duckdb.connect(str(base)) as con:
        con.execute(
            f"COPY ({consulta} UNION ALL {consulta} LIMIT 3) TO ? (FORMAT parquet)", [str(archivo)]
        )
        with pytest.raises(ErrorDeExportacion, match="no coincide"):
            parquet._verificar(con, consulta, columnas, archivo)
