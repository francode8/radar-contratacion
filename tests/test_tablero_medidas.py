"""Las medidas del tablero, miradas sin Power BI.

Aquí se revisa lo que está escrito. Si cada una da la cifra que debe se sabe en una máquina con
Windows: ``cifras.dax`` las pide todas, y ``radar.tablero`` dice qué tiene que salir.
"""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
import sidemantic_dax as dax

from proyecto_pbip import (
    Medida,
    Modelo,
    formulas,
    leer_cortes,
    leer_modelo,
    llamadas,
    lo_que_hay,
    nodos,
)

RAIZ = Path(__file__).resolve().parents[1]
MODELO = RAIZ / "powerbi" / "Radar.SemanticModel"
CIFRAS = MODELO / "DAXQueries" / "cifras.dax"

APRENDER, DE_APOYO = "Para aprender", "De apoyo"
CARPETAS = {
    *("Base", "Por periodo", "Modalidad", "Competencia", "Cambios", "Alertas", "Fichas", "Frases"),
    *(APRENDER, DE_APOYO),
}
# Un texto no lleva formato de número. Lo son las de «Frases», las que terminan en «en letras» y
# estas.
DE_TEXTO = {
    *("Cultura", "Color del periodo", "Celda del mapa", "Años sin terminar"),
    *("Años sin porcentaje", "Años sin porcentaje de directos", "Años sin porcentaje de cambios"),
    *("Por qué salió", "Explicación", "Grupo de pares", "Nota de la cifra"),
    *("Ámbito de la fila", "Lista de años"),
}
# El lector no conoce estas dos palabras. Power BI sí.
QUE_EL_LECTOR_NO_CONOCE = {"USERCULTURE", "BOTH"}
# Se llama casi como la columna ind_entidad_anual[valor], y el lector no se decide. Un nombre sin
# su tabla es para Power BI el de una medida.
CON_NOMBRE_DE_COLUMNA = {"[Valor]"}
# Reparte el valor de un solo proveedor: ahí «el 72 %» no sale de una muestra.
SIN_MINIMO = "% del valor del proveedor"


@pytest.fixture(scope="module")
def modelo() -> Modelo:
    return leer_modelo(MODELO)


@pytest.fixture(scope="module")
def medidas(modelo) -> dict[str, Medida]:
    return modelo.tablas["Medidas"].medidas


# --- Cómo está escrita cada una ------------------------------------------------------------------


def test_cada_medida_se_explica(modelo, medidas):
    """Quien abre el modelo ve la descripción al pasar por encima, y las busca por carpetas."""
    assert [t.nombre for t in modelo.tablas.values() if t.medidas] == ["Medidas"]
    assert {medida.carpeta for medida in medidas.values()} == CARPETAS
    for nombre, medida in medidas.items():
        assert medida.descripcion, nombre
        assert medida.descripcion[-1] in ".»", nombre
        es_texto = medida.carpeta == "Frases" or nombre.endswith("en letras") or nombre in DE_TEXTO
        assert bool(medida.formato or medida.formato_calculado) != es_texto, nombre
        assert medida.oculta == (medida.carpeta == DE_APOYO), nombre
    assert medidas.keys() >= DE_TEXTO


def test_las_formulas_se_leen_y_usan_lo_que_existe(modelo):
    conocido = lo_que_hay(modelo)
    de_medidas = {n: f for n, f in formulas(modelo).items() if n.startswith("Medidas[")}
    assert de_medidas
    con_excepcion, problemas = set(), {}
    for nombre, formula in de_medidas.items():
        for problema in (
            *dax.validate_expression(formula, report_unrecognized_functions=True),
            *dax.validate_expression_against_model(formula, conocido),
        ):
            (nombrado,) = re.findall(r"`(.+?)`", problema.message)
            if nombrado in QUE_EL_LECTOR_NO_CONOCE | CON_NOMBRE_DE_COLUMNA:
                con_excepcion.add(nombrado)
            else:
                problemas.setdefault(nombre, []).append(problema.message)
    assert problemas == {}
    assert con_excepcion == QUE_EL_LECTOR_NO_CONOCE | CON_NOMBRE_DE_COLUMNA


def _divisiones(formula: object) -> Iterator[object]:
    yield from llamadas(formula, "DIVIDE")
    for nodo in nodos(formula):
        if isinstance(nodo, dax.Binary) and nodo.op is dax.BinaryOp.div:
            yield nodo


def _mira_el_minimo(medidas: dict[str, Medida], nombre: str) -> bool:
    """Si cada división, o lo que trae otra tabla, va dentro de un ``IF ( … >= 30, … )``.

    Una medida que solo llama a otras lo mira si lo miran las que empiezan por «%».
    """
    formula = dax.parse_expression(medidas[nombre].expresion)
    con_minimo = [
        llamada
        for llamada in llamadas(formula, "IF")
        if any(
            isinstance(nodo, dax.Binary)
            and nodo.op is dax.BinaryOp.gte
            and nodo.right == dax.Number("30")
            for nodo in nodos(llamada.args[0])
        )
    ]
    if con_minimo:
        cubiertas = [d for llamada in con_minimo for d in _divisiones(llamada.args[1])]
        return len(cubiertas) == len(list(_divisiones(formula)))
    llama = {
        nodo.name
        for nodo in nodos(formula)
        if isinstance(nodo, dax.BracketRef) and nodo.name in medidas
    }
    que_dividen = {n for n in llama if n.startswith("%") or n == "Indicador en conjunto"}
    return (
        not list(_divisiones(formula))
        and bool(que_dividen)
        and all(_mira_el_minimo(medidas, otra) for otra in que_dividen)
    )


def test_los_porcentajes_miran_el_minimo_de_treinta(medidas):
    """«Son 8 de 12» no es «el 67 %». Las de aprender están como en el diseño, sin el mínimo."""
    porcentajes = {
        nombre
        for nombre, medida in medidas.items()
        if nombre.startswith("%") and medida.carpeta != APRENDER
    }
    assert SIN_MINIMO in porcentajes
    assert len(porcentajes) > 10
    sin_mirarlo = {nombre for nombre in porcentajes if not _mira_el_minimo(medidas, nombre)}
    assert sin_mirarlo == {SIN_MINIMO}


def test_los_numeros_en_texto_usan_la_cultura_de_quien_mira(modelo):
    """Con un Windows en inglés, la tarjeta dice «40,038». La frase de arriba tiene que decir lo
    mismo, y sin el tercer argumento ``FORMAT`` usa la cultura del modelo."""
    cuantos = 0
    for nombre, formula in formulas(modelo).items():
        if not nombre.startswith("Medidas["):
            continue
        for llamada in llamadas(dax.parse_expression(formula), "FORMAT"):
            cuantos += 1
            assert llamada.args[2:] == [dax.BracketRef("Cultura")], nombre
    assert cuantos > 50


def test_las_medidas_de_aprender_son_las_del_diseno(medidas):
    diseno = (RAIZ / "docs" / "diseno_tecnico.md").read_text(encoding="utf-8")
    seccion = diseno.split("### Medidas DAX que vas a dominar\n")[1]
    bloque = seccion.split("```dax\n")[1].split("\n```")[0]
    del_diseno = {
        nombre: formula.strip()
        for nombre, formula in (medida.split(" =", maxsplit=1) for medida in bloque.split("\n\n"))
    }
    assert len(del_diseno) == 10
    de_aprender = [medida for medida in medidas.values() if medida.carpeta == APRENDER]
    assert {medida.nombre: medida.expresion for medida in de_aprender} == del_diseno


# --- La consulta con la que se comparan ----------------------------------------------------------


def test_la_consulta_se_lee_y_usa_lo_que_existe(modelo):
    consulta = CIFRAS.read_text(encoding="utf-8")
    problemas = [
        problema.message
        for problema in (
            *dax.validate_query(consulta, report_unrecognized_functions=True),
            *dax.validate_query_against_model(consulta, lo_que_hay(modelo)),
        )
    ]
    # El lector no sabe que en SUMMARIZECOLUMNS puede haber varias columnas antes de un filtro.
    con_excepcion = ("`SUMMARIZECOLUMNS`", *(f"`{nombre}`" for nombre in CON_NOMBRE_DE_COLUMNA))
    assert [p for p in problemas if not any(algo in p for algo in con_excepcion)] == []


def test_ninguna_medida_se_queda_sin_comparar(medidas):
    """Que ``cifras.dax`` pida los mismos cortes que ``radar.tablero`` se mira con los datos
    inventados, en test_muestra_tablero.py."""
    pedidas = set()
    for corte in leer_cortes(CIFRAS.read_text(encoding="utf-8")):
        for nombre, formula in corte.medidas.items():
            assert formula == dax.BracketRef(nombre), (corte.nombre, nombre)
            pedidas.add(nombre)
    # La cultura y el color dependen de quién mira y de qué escogió. Las de apoyo se comparan con
    # las medidas que las usan, y las de aprender no salen en ninguna página.
    aparte = {"Cultura", "Color del periodo", "Tiene la regla elegida"}
    aparte |= {m.nombre for m in medidas.values() if m.carpeta in (APRENDER, DE_APOYO)}
    assert medidas.keys() - pedidas == aparte
    assert pedidas <= medidas.keys()
