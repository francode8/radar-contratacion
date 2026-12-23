"""La documentación de dbt: completa, y sin la sal, rutas de este equipo ni datos personales."""

import json
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import MUESTRA, SAL_INVENTADA, escribir_raw
from radar import documentacion
from radar.documentacion import ErrorDeDocumentacion, publicar

TOKEN = "un token inventado"
ENTORNO = {"SAL_SEUDONIMOS": SAL_INVENTADA, "SOCRATA_APP_TOKEN": TOKEN}
RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def documentada(correr_dbt, tmp_path_factory) -> tuple[Path, Path]:
    """``dbt docs generate`` sobre la muestra. Devuelve la carpeta de artefactos y la base."""
    carpeta = tmp_path_factory.mktemp("documentada")
    raw, warehouse = carpeta / "raw", carpeta / "radar.duckdb"
    escribir_raw(raw, MUESTRA)
    for comando in (("build", "--exclude-resource-type", "test"), ("docs", "generate", "--static")):
        resultado = correr_dbt(raw, warehouse, *comando)
        assert resultado.success, resultado.exception
    return correr_dbt.artefactos / "target", warehouse


def test_la_pagina_no_trae_la_sal_ni_rutas_ni_nombres(documentada, tmp_path):
    """Es pública. Trae el SQL y las descripciones de cada modelo, y ningún dato."""
    artefactos, warehouse = documentada
    destino = tmp_path / "docs" / "index.html"
    publicar(artefactos / "static_index.html", destino, ENTORNO)
    pagina = destino.read_text(encoding="utf-8")
    assert "fct_contratos" in pagina
    assert SAL_INVENTADA not in pagina
    assert str(RAIZ) not in pagina
    assert str(Path.home()) not in pagina
    with duckdb.connect(str(warehouse), read_only=True) as con:
        proveedores = con.execute(
            "SELECT DISTINCT nombre, documento FROM main.int_contratos__proveedor"
        ).fetchall()
    datos = {dato for fila in proveedores for dato in fila if dato}
    assert "Persona Ficticia Uno" in datos
    assert [dato for dato in datos if dato in pagina] == []


def test_la_portada_dice_que_los_datos_no_son_los_reales(documentada):
    """La página pública se arma con la muestra inventada, y eso no se nota al mirarla."""
    artefactos, _ = documentada
    manifiesto = json.loads((artefactos / "manifest.json").read_text(encoding="utf-8"))
    portada = manifiesto["docs"]["doc.radar.__overview__"]["block_contents"]
    assert "muestra inventada" in portada
    assert "github.com/francode8/radar-contratacion/releases/latest" in portada


@pytest.mark.parametrize(
    ("secreto", "se_llama"),
    [
        (SAL_INVENTADA, "la sal"),
        (TOKEN, "el token"),
        (str(RAIZ / "transform"), "la carpeta del proyecto"),
        (str(Path.home() / "Downloads"), "la carpeta del usuario"),
    ],
    ids=["la sal", "el token", "la carpeta del proyecto", "la carpeta del usuario"],
)
def test_una_ruta_local_o_un_secreto_detienen_la_publicacion(tmp_path, secreto, se_llama):
    pagina, destino = tmp_path / "static_index.html", tmp_path / "docs" / "index.html"
    destino.parent.mkdir()
    destino.write_text("la anterior", encoding="utf-8")
    pagina.write_text(f"<html>{json.dumps({'ruta': secreto})}</html>", encoding="utf-8")
    with pytest.raises(ErrorDeDocumentacion) as fallo:
        publicar(pagina, destino, ENTORNO)
    assert se_llama in str(fallo.value)
    assert secreto not in str(fallo.value)
    assert [ruta.name for ruta in destino.parent.iterdir()] == ["index.html"]
    assert destino.read_text(encoding="utf-8") == "la anterior"


@pytest.mark.parametrize("entorno", [{}, {"SOCRATA_APP_TOKEN": ""}], ids=["sin token", "vacío"])
def test_el_token_es_opcional(tmp_path, entorno):
    pagina, destino = tmp_path / "static_index.html", tmp_path / "index.html"
    pagina.write_text("<html></html>", encoding="utf-8")
    publicar(pagina, destino, {"SAL_SEUDONIMOS": SAL_INVENTADA, **entorno})
    assert destino.is_file()


@pytest.mark.parametrize("solo_ascii", [True, False])
def test_la_sal_se_reconoce_como_la_escribe_json(tmp_path, solo_ascii):
    """La página es JSON por dentro: las comillas y las tildes pueden salir escritas distinto."""
    sal = 'una frase «inventada», con "comillas" y con tildes: ñandú'
    pagina, destino = tmp_path / "static_index.html", tmp_path / "docs" / "index.html"
    pagina.write_text(json.dumps({"sql": sal}, ensure_ascii=solo_ascii), encoding="utf-8")
    with pytest.raises(ErrorDeDocumentacion, match="la sal"):
        publicar(pagina, destino, {"SAL_SEUDONIMOS": sal})
    assert not destino.exists()


def test_sin_sal_no_se_puede_revisar_la_pagina(tmp_path):
    pagina = tmp_path / "static_index.html"
    pagina.write_text("<html></html>", encoding="utf-8")
    with pytest.raises(ErrorDeDocumentacion, match="SAL_SEUDONIMOS"):
        publicar(pagina, tmp_path / "docs" / "index.html", {})
    assert not (tmp_path / "docs").exists()


def test_make_docs_dice_donde_quedo_o_que_fallo(tmp_path, monkeypatch, capsys):
    pagina, destino = tmp_path / "static_index.html", tmp_path / "docs" / "index.html"
    monkeypatch.setattr(documentacion, "PAGINA", pagina)
    monkeypatch.setenv("SAL_SEUDONIMOS", SAL_INVENTADA)
    assert documentacion.main(["--destino", str(destino)]) == 1
    assert "dbt docs generate" in capsys.readouterr().err
    pagina.write_text("<html>modelos</html>", encoding="utf-8")
    assert documentacion.main(["--destino", str(destino)]) == 0
    assert str(destino) in capsys.readouterr().out
    assert destino.read_text(encoding="utf-8") == "<html>modelos</html>"


def test_cada_modelo_y_columna_de_la_estrella_tiene_descripcion(documentada):
    """Y ninguna descripción habla de una columna que ya no está."""
    artefactos, _ = documentada
    manifiesto = json.loads((artefactos / "manifest.json").read_text(encoding="utf-8"))
    catalogo = json.loads((artefactos / "catalog.json").read_text(encoding="utf-8"))
    marts = {
        nodo: modelo
        for nodo, modelo in manifiesto["nodes"].items()
        if modelo["resource_type"] == "model" and modelo["path"].startswith("marts/")
    }
    assert {modelo["name"] for modelo in marts.values()} >= {"fct_contratos", "dim_proveedor"}
    for nodo, modelo in marts.items():
        assert modelo["description"], modelo["name"]
        descritas = {c for c, datos in modelo["columns"].items() if datos["description"]}
        assert descritas == set(catalogo["nodes"][nodo]["columns"]), modelo["name"]
