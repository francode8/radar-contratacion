"""Pruebas del ejecutor de las consultas de perfilamiento (``sql/exploracion/``)."""

import duckdb
import pytest

from radar.exploracion.consultas import (
    Consulta,
    ErrorDeConsulta,
    Resultado,
    a_markdown,
    ejecutar,
    leer_consultas,
    main,
)


def test_leer_consultas_separa_por_marca():
    texto = (
        "-- Encabezado del archivo: lo anterior a la primera marca se ignora.\n"
        "SELECT 'antes de la marca';\n"
        "-- consulta: Filas por tabla\n"
        "SELECT 1 AS n;\n"
        "\n"
        "-- consulta:   Nulos por columna  \n"
        "-- un comentario dentro de la consulta\n"
        "SELECT 2 AS n\n"
    )
    assert leer_consultas(texto) == [
        Consulta("Filas por tabla", "SELECT 1 AS n;"),
        Consulta("Nulos por columna", "-- un comentario dentro de la consulta\nSELECT 2 AS n"),
    ]


def test_archivo_sin_marcas_falla():
    with pytest.raises(ValueError, match="-- consulta: <título>"):
        leer_consultas("SELECT 1;\n")


@pytest.mark.parametrize("cuerpo", ["", "\n  \n", "-- solo un comentario\n"])
def test_consulta_vacia_falla(cuerpo):
    with pytest.raises(ValueError, match="«Vacía» está vacía"):
        leer_consultas(f"-- consulta: Llena\nSELECT 1;\n-- consulta: Vacía\n{cuerpo}")


def test_consulta_sin_titulo_falla():
    with pytest.raises(ValueError, match="Falta el título"):
        leer_consultas("-- consulta:   \nSELECT 1;\n")


@pytest.fixture
def con():
    with duckdb.connect() as conexion:
        conexion.execute(
            "CREATE TABLE contratos_raw AS "
            "SELECT * FROM (VALUES ('1', 'a'), ('2', NULL)) AS t(valor, nota)"
        )
        yield conexion


def test_ejecutar_devuelve_columnas_y_filas(con):
    consulta = Consulta(
        "Suma", "SELECT sum(valor::INTEGER) AS total, count(nota) AS con_nota FROM contratos_raw"
    )
    assert ejecutar(con, [consulta]) == [Resultado("Suma", ("total", "con_nota"), [(3, 1)])]


def test_ejecutar_ddl_sin_resultado(con):
    resultados = ejecutar(
        con,
        [
            Consulta(
                "Vista tipada",
                "CREATE OR REPLACE TEMP VIEW contratos AS "
                "SELECT valor::INTEGER AS valor FROM contratos_raw",
            ),
            Consulta("Usa la vista", "SELECT max(valor) AS maximo FROM contratos"),
        ],
    )
    assert resultados == [
        Resultado("Vista tipada", (), []),
        Resultado("Usa la vista", ("maximo",), [(2,)]),
    ]


def test_ejecutar_pivot_devuelve_tabla(con):
    # PIVOT es una sentencia «MULTI» para DuckDB, pero sí devuelve filas.
    consulta = Consulta("Pivote", "PIVOT (SELECT valor FROM contratos_raw) ON valor USING count(*)")
    assert ejecutar(con, [consulta]) == [Resultado("Pivote", ("1", "2"), [(1, 1)])]


def test_ejecutar_error_nombra_la_consulta(con):
    with pytest.raises(ErrorDeConsulta, match=r"«Rota».*no_existe"):
        ejecutar(con, [Consulta("Rota", "SELECT no_existe FROM contratos_raw")])


def test_a_markdown_escapa_barras_y_saltos():
    resultado = Resultado("Ejemplo", ("objeto", "a|b"), [("a|b\nc", None), ("x\r\ny", 3)])
    assert a_markdown(resultado).splitlines() == [
        "### Ejemplo",
        "",
        "| objeto | a\\|b |",
        "| --- | --- |",
        "| a\\|b c |  |",
        "| x y | 3 |",
    ]


@pytest.mark.parametrize(("max_filas", "nota"), [(2, "… 3 filas más"), (4, "… 1 fila más")])
def test_a_markdown_trunca(max_filas, nota):
    resultado = Resultado("Muchas", ("n",), [(i,) for i in range(5)])
    lineas = a_markdown(resultado, max_filas=max_filas).splitlines()
    assert lineas[2:] == ["| n |", "| --- |", *(f"| {i} |" for i in range(max_filas)), "", nota]


def test_a_markdown_sin_filas_y_sin_resultado():
    assert a_markdown(Resultado("Vacía", ("n",), [])).splitlines()[-1] == "_Sin filas._"
    assert a_markdown(Resultado("Vista", (), [])).splitlines() == [
        "### Vista",
        "",
        "_Sentencia sin resultado: crea o cambia objetos._",
    ]


def _muestra(tmp_path):
    base = tmp_path / "muestra.duckdb"
    with duckdb.connect(str(base)) as conexion:
        conexion.execute(
            "CREATE TABLE contratos_raw AS SELECT * FROM (VALUES ('1'), ('2')) t(valor)"
        )
    return base


def _sql(tmp_path, nombre, texto):
    archivo = tmp_path / "sql" / nombre
    archivo.parent.mkdir(exist_ok=True)
    archivo.write_text(texto, encoding="utf-8")
    return str(archivo)


def test_main_escribe_un_md_por_archivo(tmp_path, capsys):
    base = _muestra(tmp_path)
    tipos = _sql(
        tmp_path,
        "00_tipos.sql",
        "-- consulta: Vista tipada\n"
        "CREATE OR REPLACE TEMP VIEW contratos AS "
        "SELECT valor::INTEGER AS valor FROM contratos_raw;\n",
    )
    volumen = _sql(
        tmp_path,
        "01_volumen.sql",
        "-- consulta: Total\nSELECT sum(valor) AS total FROM contratos;\n",
    )
    salida = tmp_path / "resultados"

    assert main([tipos, volumen, "--base", str(base), "--salida", str(salida)]) == 0

    assert sorted(p.name for p in salida.iterdir()) == ["00_tipos.md", "01_volumen.md"]
    texto = (salida / "01_volumen.md").read_text(encoding="utf-8")
    assert texto.startswith("# Resultados de 01_volumen.sql\n")
    assert "### Total\n\n| total |\n| --- |\n| 3 |" in texto
    assert str(salida) in capsys.readouterr().out
    # Perfilar no modifica la muestra: la vista es temporal y la base se abre en solo lectura.
    with duckdb.connect(str(base), read_only=True) as conexion:
        tablas = conexion.execute("SELECT table_name FROM information_schema.tables").fetchall()
    assert tablas == [("contratos_raw",)]


def test_main_sin_base_falla_con_mensaje(tmp_path, capsys):
    archivo = _sql(tmp_path, "01.sql", "-- consulta: X\nSELECT 1;\n")
    base = tmp_path / "no_existe.duckdb"
    assert main([archivo, "--base", str(base), "--salida", str(tmp_path / "r")]) == 1
    assert "make muestra" in capsys.readouterr().err
    assert not base.exists()
    assert not (tmp_path / "r").exists()


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("-- consulta: Columna inexistente\nSELECT no_existe FROM contratos_raw;\n", "no_existe"),
        ("SELECT 1;\n", "-- consulta: <título>"),
        (None, "No such file"),
    ],
)
def test_error_sql_indica_archivo_y_consulta(tmp_path, capsys, texto, esperado):
    base = _muestra(tmp_path)
    if texto is None:
        archivo = str(tmp_path / "sql" / "02_rota.sql")
    else:
        archivo = _sql(tmp_path, "02_rota.sql", texto)
    bien = _sql(tmp_path, "01_bien.sql", "-- consulta: Bien\nSELECT 1 AS uno;\n")
    salida = tmp_path / "r"

    assert main([bien, archivo, "--base", str(base), "--salida", str(salida)]) == 1

    error = capsys.readouterr().err
    assert f"Error en {archivo}:" in error
    assert esperado in error
    if texto and texto.startswith("-- consulta"):
        assert "«Columna inexistente»" in error
    assert "Traceback" not in error
    # Todo o nada: si un archivo falla no se escribe ningún resultado.
    assert not salida.exists()


def test_main_no_puede_modificar_la_muestra(tmp_path, capsys):
    base = _muestra(tmp_path)
    archivo = _sql(
        tmp_path,
        "03_escribe.sql",
        "-- consulta: Copia\nCREATE TABLE copia AS FROM contratos_raw;\n",
    )
    assert main([archivo, "--base", str(base), "--salida", str(tmp_path / "r")]) == 1
    assert "«Copia»" in capsys.readouterr().err
    with duckdb.connect(str(base), read_only=True) as conexion:
        tablas = conexion.execute("SELECT table_name FROM information_schema.tables").fetchall()
    assert tablas == [("contratos_raw",)]
