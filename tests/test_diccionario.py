"""El diccionario de datos (docs/diccionario_datos.md) frente a la lista blanca de alcance.yml."""

import re
from pathlib import Path

import duckdb
import pytest

from radar.alcance import cargar_alcance
from test_staging import NOMBRES

DICCIONARIO = Path(__file__).resolve().parents[1] / "docs" / "diccionario_datos.md"
ENCABEZADO = [
    "Columna",
    "Definición",
    "Tipo (fuente → radar)",
    "% nulos",
    "Dato personal",
    "Ejemplo",
    "Problemas",
]
# Columnas que identifican a una persona o son texto libre. La prueba solo exige las que sigan en
# la lista blanca: si una sale, ya no se descarga.
MARCAS_CONOCIDAS = {
    "contratos": {
        "documento_proveedor": "sí",
        "proveedor_adjudicado": "sí",
        "codigo_proveedor": "sí",
        "objeto_del_contrato": "texto libre",
        # La escribe la entidad: casi siempre es un código, pero a veces trae texto.
        "referencia_del_contrato": "texto libre",
    },
    "procesos": {"codigoproveedor": "sí"},
    "adiciones": {"descripcion": "texto libre"},
    "modificaciones": {"descripcion": "texto libre", "proposito_modificacion": "texto libre"},
    "proveedores": {"nit": "sí", "codigo": "sí"},
}


def _secciones(texto: str) -> dict[str, dict]:
    """Por cada sección «## <clave> · <id> · <nombre>»: su id, su encabezado y sus filas."""
    secciones: dict[str, dict] = {}
    actual = None
    for linea in texto.splitlines():
        if linea.startswith("## "):
            titulo = re.fullmatch(r"## (\w+) · (\w{4}-\w{4}) · .+", linea)
            actual = None
            if titulo:
                actual = {"id": titulo.group(2), "encabezado": None, "filas": []}
                secciones[titulo.group(1)] = actual
        elif actual is not None and linea.startswith("|"):
            celdas = [celda.strip() for celda in linea.strip().strip("|").split("|")]
            if actual["encabezado"] is None:
                actual["encabezado"] = celdas
            elif not set("".join(celdas)) <= set("-: "):
                actual["filas"].append(dict(zip(actual["encabezado"], celdas, strict=True)))
    return secciones


@pytest.fixture(scope="module")
def diccionario():
    return _secciones(DICCIONARIO.read_text(encoding="utf-8"))


def test_diccionario_cubre_exactamente_la_lista_blanca(diccionario):
    alcance = cargar_alcance()
    assert set(diccionario) == set(alcance.datasets)
    for clave, dataset in alcance.datasets.items():
        seccion = diccionario[clave]
        assert seccion["id"] == dataset.id, clave
        assert seccion["encabezado"] == ENCABEZADO, clave
        columnas = [fila["Columna"] for fila in seccion["filas"]]
        assert len(columnas) == len(set(columnas)), f"{clave}: columnas repetidas"
        assert set(columnas) == {f"`{columna}`" for columna in dataset.columnas}, clave


def test_los_tipos_coinciden_con_el_diccionario(diccionario):
    """El tipo de la fuente está en dos sitios: el contrato del extractor y el diccionario."""
    for clave, dataset in cargar_alcance().datasets.items():
        documentados = {
            fila["Columna"].strip("`"): fila["Tipo (fuente → radar)"].split(" → ")[0]
            for fila in diccionario[clave]["filas"]
        }
        assert dataset.tipos == documentados, clave


@pytest.mark.parametrize("tabla", list(NOMBRES))
def test_los_tipos_del_diccionario_coinciden_con_el_staging(diccionario, build_sintetico, tabla):
    documentados = {
        fila["Columna"].strip("`"): fila["Tipo (fuente → radar)"].split(" → ")[1]
        for fila in diccionario[tabla]["filas"]
    }
    with duckdb.connect(str(build_sintetico.warehouse), read_only=True) as con:
        columnas = con.execute(f"DESCRIBE main.stg_secop__{tabla}").fetchall()
    tipos = {nombre: tipo for nombre, tipo, *_ in columnas}
    assert documentados == {
        columna: tipos[NOMBRES[tabla].get(columna, columna)] for columna in documentados
    }


def test_datos_personales_y_texto_libre_sin_ejemplos(diccionario):
    for clave, seccion in diccionario.items():
        for fila in seccion["filas"]:
            assert fila["Dato personal"] in {"sí", "no", "texto libre"}, (clave, fila["Columna"])
            if fila["Dato personal"] != "no":
                assert fila["Ejemplo"] == "—", (clave, fila["Columna"])


def test_columnas_personales_conocidas_estan_marcadas(diccionario):
    alcance = cargar_alcance()
    for clave, marcas in MARCAS_CONOCIDAS.items():
        filas = {fila["Columna"].strip("`"): fila for fila in diccionario[clave]["filas"]}
        for columna, marca in marcas.items():
            if columna in alcance.datasets[clave].columnas:
                assert filas[columna]["Dato personal"] == marca, (clave, columna)
