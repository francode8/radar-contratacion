"""La sal de los seudónimos: sin ella dbt no construye nada, y no queda escrita en ninguna parte.

Con la sal, cualquiera podría calcular la clave de todas las cédulas y saber de quién es cada
contrato (ADR-005).
"""

import hashlib
import shutil
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import MUESTRA, SAL_INVENTADA, escribir_raw
from radar import sal as modulo_sal

OTRA_SAL = "otra sal inventada, distinta de la primera y tambien larga"
SIN_SAL = {"falta": None, "vacía": "", "espacios": " " * 40, "corta": SAL_INVENTADA[:31]}


def _mostrar(correr_dbt, carpeta: Path, consulta: str, sal: str = SAL_INVENTADA) -> tuple:
    """La única fila de una consulta que usa las macros del proyecto (``dbt show --inline``)."""
    resultado = correr_dbt(
        carpeta / "raw", carpeta / "radar.duckdb", "show", "--inline", consulta, sal=sal
    )
    assert resultado.success, resultado.exception
    (fila,) = resultado.result.results[0].agate_table.rows
    return tuple(fila)


def _archivos_con(texto: str, *carpetas: Path) -> set[str]:
    buscado = texto.encode()
    return {
        ruta.name
        for carpeta in carpetas
        for ruta in carpeta.rglob("*")
        if ruta.is_file() and buscado in ruta.read_bytes()
    }


def _celdas_con(texto: str, warehouse: Path) -> dict[str, int]:
    """Cuántas celdas de cada columna de texto traen ``texto``: en el archivo van comprimidas."""
    with duckdb.connect(str(warehouse), read_only=True) as con:
        columnas = con.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'main' AND data_type = 'VARCHAR'"
        ).fetchall()
        assert columnas
        conteos = {
            f"{tabla}.{columna}": con.execute(
                f'SELECT count(*) FROM main."{tabla}" WHERE contains("{columna}", ?)', [texto]
            ).fetchone()[0]
            for tabla, columna in columnas
        }
    return {columna: celdas for columna, celdas in conteos.items() if celdas}


@pytest.mark.parametrize("sal", SIN_SAL.values(), ids=SIN_SAL)
def test_sin_sal_dbt_no_empieza(correr_dbt, tmp_path, sal):
    """Con una sal vacía el build terminaría bien, y las claves se podrían deshacer."""
    raw, warehouse = tmp_path / "raw", tmp_path / "base" / "radar.duckdb"
    escribir_raw(raw, MUESTRA)
    resultado = correr_dbt(raw, warehouse, sal=sal)
    assert not resultado.success
    mensaje = str(resultado.exception)
    assert "SAL_SEUDONIMOS" in mensaje
    assert ".env.example" in mensaje
    assert not (sal and sal in mensaje)
    # En una copia: el error guarda la conexión que falló, y con ella la base sigue abierta.
    copia = shutil.copytree(warehouse.parent, tmp_path / "copia") / warehouse.name
    with duckdb.connect(str(copia)) as con:
        assert con.execute("SELECT count(*) FROM information_schema.tables").fetchone() == (0,)


def test_las_pruebas_no_usan_la_sal_de_env(correr_dbt, tmp_path, monkeypatch):
    """dbt lee por su cuenta el ``.env`` de la carpeta, y ahí está la sal de verdad."""
    (tmp_path / ".env").write_text(f"SAL_SEUDONIMOS={SAL_INVENTADA}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    escribir_raw(tmp_path / "raw", MUESTRA)
    resultado = correr_dbt(tmp_path / "raw", tmp_path / "radar.duckdb", sal=None)
    assert "SAL_SEUDONIMOS" in str(resultado.exception)


def test_la_sal_no_queda_escrita(correr_dbt, tmp_path):
    """dbt guarda el SQL compilado y el manifiesto, y la F6 publicará ese manifiesto."""
    raw, warehouse = tmp_path / "raw", tmp_path / "base" / "radar.duckdb"
    escribir_raw(raw, MUESTRA)
    lugares = (correr_dbt.artefactos, warehouse.parent)
    clave = "select {{ seudonimo(\"'900000001'\") }} as clave"
    for comando in (("build",), ("show", "--inline", clave), ("docs", "generate")):
        resultado = correr_dbt(raw, warehouse, *comando)
        assert resultado.success, resultado.exception
        # La búsqueda sí lee los archivos: encuentra lo que siempre está.
        control = _archivos_con("mart_contratos_mensual", *lugares)
        assert {"manifest.json", "dbt.log", "radar.duckdb"} <= control
        assert _archivos_con(SAL_INVENTADA, *lugares) == set(), comando
    assert _celdas_con("ALCALDÍA FICTICIA", warehouse)
    assert _celdas_con(SAL_INVENTADA, warehouse) == {}


def test_la_clave_depende_de_la_sal(correr_dbt, tmp_path):
    """La misma sal da siempre la misma clave: de eso depende comparar una semana con otra."""
    consulta = "select {{ seudonimo(\"'900000001'\") }} as clave"
    (clave,) = _mostrar(correr_dbt, tmp_path, consulta)
    assert clave == hashlib.sha256(f"{SAL_INVENTADA}900000001".encode()).hexdigest()[:32]
    # Un espacio o un salto de línea de más al copiarla no la cambia.
    assert _mostrar(correr_dbt, tmp_path, consulta, sal=f" {SAL_INVENTADA}\n") == (clave,)
    assert _mostrar(correr_dbt, tmp_path, consulta, sal=OTRA_SAL) != (clave,)


def test_la_clave_sustituta_sale_de_la_clave_natural(correr_dbt, tmp_path):
    """No lleva sal: identifica a una entidad o a una modalidad, que son públicas."""
    completa, incompleta = _mostrar(
        correr_dbt,
        tmp_path,
        "select {{ clave([\"'890000001'\", \"'70000001'\"]) }} as completa, "
        "{{ clave([\"'890000001'\", 'null']) }} as incompleta",
    )
    assert completa == hashlib.md5(b"890000001|70000001").hexdigest()
    assert incompleta == "-1"


@pytest.mark.parametrize("sal", SIN_SAL.values(), ids=SIN_SAL)
def test_make_sal_dice_que_hacer_sin_mostrarla(monkeypatch, capsys, sal):
    if sal is None:
        monkeypatch.delenv("SAL_SEUDONIMOS", raising=False)
    else:
        monkeypatch.setenv("SAL_SEUDONIMOS", sal)
    assert modulo_sal.main() == 1
    salida = capsys.readouterr()
    assert salida.out == ""
    assert "SAL_SEUDONIMOS" in salida.err
    assert ".env.example" in salida.err
    assert not (sal and sal in salida.err)


def test_make_sal_confirma_sin_mostrarla(monkeypatch, capsys):
    monkeypatch.setenv("SAL_SEUDONIMOS", SAL_INVENTADA)
    assert modulo_sal.main() == 0
    salida = capsys.readouterr()
    assert "lista" in salida.out
    assert SAL_INVENTADA not in salida.out + salida.err
