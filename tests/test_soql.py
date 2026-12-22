"""Pruebas del constructor de consultas SoQL (radar.extract.soql)."""

import pytest

from radar.extract.soql import (
    columna,
    en_anio,
    en_lista,
    fuera_de_anios,
    igual,
    literal,
    lotes,
    seleccion,
    todas,
)


def test_literal_texto_duplica_comillas():
    assert literal("D'Arte") == "'D''Arte'"


def test_literal_conserva_tildes_y_comas():
    assert (
        literal("San Andrés, Providencia y Santa Catalina")
        == "'San Andrés, Providencia y Santa Catalina'"
    )


def test_literal_entero():
    assert literal(2025) == "2025"


@pytest.mark.parametrize("valor", [True, 1.5, None])
def test_literal_rechaza_otros_tipos(valor):
    with pytest.raises(TypeError):
        literal(valor)


def test_igual():
    assert igual("departamento", "Atlántico") == "departamento = 'Atlántico'"


def test_en_lista():
    assert en_lista("id_contrato", ["A", "B"]) == "id_contrato in('A','B')"


def test_en_lista_escapa_cada_valor():
    assert en_lista("codigo", ["O'Neil", "B"]) == "codigo in('O''Neil','B')"


def test_en_lista_vacia_falla():
    with pytest.raises(ValueError, match="id_contrato"):
        en_lista("id_contrato", [])


def test_en_anio_es_intervalo_semiabierto():
    assert en_anio("fecha_de_firma", 2025) == (
        "fecha_de_firma >= '2025-01-01T00:00:00' AND fecha_de_firma < '2026-01-01T00:00:00'"
    )


@pytest.mark.parametrize("anio", ["2025", 2025.0, True])
def test_en_anio_rechaza_anio_no_entero(anio):
    with pytest.raises(TypeError):
        en_anio("fecha_de_firma", anio)


def test_fuera_de_anios_es_lo_que_no_trae_ningun_anio():
    assert fuera_de_anios("fecha_de_firma", 2015, 2026) == (
        "fecha_de_firma IS NULL OR fecha_de_firma < '2015-01-01T00:00:00' "
        "OR fecha_de_firma >= '2027-01-01T00:00:00'"
    )


@pytest.mark.parametrize(("desde", "hasta"), [("2015", 2026), (2015, 2026.0), (True, 2026)])
def test_fuera_de_anios_rechaza_anio_no_entero(desde, hasta):
    with pytest.raises(TypeError):
        fuera_de_anios("fecha_de_firma", desde, hasta)


def test_fuera_de_anios_rechaza_un_rango_al_reves():
    with pytest.raises(ValueError, match=r"2026.*2015"):
        fuera_de_anios("fecha_de_firma", 2026, 2015)


def test_todas_agrupa_con_parentesis():
    assert todas("a = 1", "b = 2") == "(a = 1) AND (b = 2)"
    assert todas("a = 1") == "(a = 1)"


def test_todas_sin_condiciones_falla():
    with pytest.raises(ValueError):
        todas()


def test_lotes_quita_vacios_y_duplicados_y_ordena():
    assert lotes(["b", None, "a", "", " ", "b", "c"], 2) == [("a", "b"), ("c",)]


def test_lotes_sin_valores_no_produce_lotes():
    assert lotes([None, ""], 3) == []


@pytest.mark.parametrize("tamano", [0, -1, True])
def test_lotes_tamano_invalido_falla(tamano):
    with pytest.raises(ValueError):
        lotes(["a"], tamano)


def test_seleccion():
    assert seleccion(["id_contrato", "valor_del_contrato"]) == "id_contrato,valor_del_contrato"


def test_seleccion_vacia_falla():
    with pytest.raises(ValueError):
        seleccion([])


@pytest.mark.parametrize("nombre", ["valor del contrato", "x;drop", "Departamento", "", "a'b"])
def test_columna_invalida_falla(nombre):
    with pytest.raises(ValueError):
        columna(nombre)


@pytest.mark.parametrize(
    "construir",
    [
        lambda c: igual(c, "x"),
        lambda c: en_lista(c, ["x"]),
        lambda c: en_anio(c, 2025),
        lambda c: seleccion([c]),
    ],
    ids=["igual", "en_lista", "en_anio", "seleccion"],
)
def test_constructores_validan_la_columna(construir):
    with pytest.raises(ValueError):
        construir("x') or (1=1")


def test_columna_de_sistema_es_valida():
    assert columna(":id") == ":id"
