"""La documentación de dbt: completa, y sin la sal, rutas de este equipo ni datos personales."""

import csv
import json
import re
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


# --- Las alertas: sus fichas y su lenguaje -------------------------------------------------------

ALERTAS = RAIZ / "docs" / "alertas.md"


def _numero(texto: str) -> float | None:
    """«40 % o más» → 0,4; «Más de 1.000 salarios mínimos» → 1000. Sin un número, nada."""
    encontrado = re.search(r"\d[\d.,]*", texto)
    if not encontrado:
        return None
    numero = float(encontrado.group().replace(".", "").replace(",", "."))
    return numero / 100 if "%" in texto else numero


def _vigentes() -> list[dict[str, str]]:
    seed = RAIZ / "transform" / "seeds" / "reglas_alerta.csv"
    with seed.open(encoding="utf-8", newline="") as archivo:
        return [regla for regla in csv.DictReader(archivo) if regla["vigente"] == "true"]


def test_cada_regla_tiene_su_ficha():
    """La documentación dice de cada regla lo mismo que el seed con el que se calcula, y enlaza su
    norma."""
    texto = ALERTAS.read_text(encoding="utf-8")
    en_la_tabla = {
        regla: (nombre, familia, int(peso), _numero(umbral), _numero(ademas), int(version))
        for regla, nombre, familia, peso, umbral, ademas, version in re.findall(
            r"^\| (R\d\d) · (.+?) \| (.+?) \| (\d) \| (.+?) \| (.*?)\| (\d+) \|", texto, flags=re.M
        )
    }
    assert en_la_tabla == {
        regla["regla"]: (
            regla["nombre"],
            regla["familia"],
            int(regla["peso"]),
            float(regla["umbral"]) if regla["umbral"] else None,
            float(regla["segundo_umbral"]) if regla["segundo_umbral"] else None,
            int(regla["version"]),
        )
        for regla in _vigentes()
    }
    fichas = re.findall(r"^### (R\d\d) · (.+?)\n(.+?)(?=^##|\Z)", texto, flags=re.M | re.S)
    assert [(regla, nombre) for regla, nombre, _ in fichas] == [
        (regla["regla"], regla["nombre"]) for regla in _vigentes()
    ]
    for (_, _, ficha), regla in zip(fichas, _vigentes(), strict=True):
        assert regla["fuente_url"] in ficha, regla["regla"]


def test_cada_regla_tiene_su_modelo():
    modelos = (RAIZ / "transform" / "models" / "marts" / "alertas").glob("alerta_r*.sql")
    assert sorted(modelo.name[7:10].upper() for modelo in modelos) == [
        regla["regla"] for regla in _vigentes()
    ]


def test_la_ficha_de_r04_trae_los_plazos_de_la_norma():
    seed = RAIZ / "transform" / "seeds" / "plazos_minimos.csv"
    with seed.open(encoding="utf-8", newline="") as archivo:
        plazos = list(csv.DictReader(archivo))
    ficha = re.search(r"^### R04 · .+?(?=^###)", ALERTAS.read_text(encoding="utf-8"), re.M | re.S)
    en_la_ficha = re.findall(r"^\| .+? \| (\d+) \| .+ \|$", ficha.group(), flags=re.M)
    assert sorted(map(int, en_la_ficha)) == sorted({int(plazo["dias_habiles"]) for plazo in plazos})
    assert {plazo["fuente_url"] for plazo in plazos} <= set(
        re.findall(r"\((http.+?)\)", ficha.group())
    )


def test_la_documentacion_dice_los_cortes_del_puntaje():
    proyecto = (RAIZ / "transform" / "dbt_project.yml").read_text(encoding="utf-8")
    corte = {
        prioridad: int(re.search(rf"^  puntaje_{prioridad}: (\d+)$", proyecto, re.M).group(1))
        for prioridad in ("alta", "media")
    }
    texto = ALERTAS.read_text(encoding="utf-8")
    assert f"| Alta | {corte['alta']} o más |" in texto
    assert re.search(rf"^\| Media \| {corte['media']} \|", texto, re.M)
    assert corte["alta"] == corte["media"] + 1, "Media ya no es un solo puntaje"


def _aviso() -> str:
    """El del diseño técnico, §11."""
    diseno = (RAIZ / "docs" / "diseno_tecnico.md").read_text(encoding="utf-8")
    return re.search(r"^> (Las alertas son señales .+)$", diseno, flags=re.M).group(1)


@pytest.mark.parametrize(
    "documento", ["README.md", "docs/alertas.md", "docs/hallazgos_preliminares.md"]
)
def test_el_aviso_va_completo(documento):
    assert _aviso() in (RAIZ / documento).read_text(encoding="utf-8")


# Las palabras del glosario que se evitan, con sus familias.
EVITADAS = re.compile(
    r"corrup\w*|fraud\w*|irregular\w*|sospech\w*|culpab\w*|ranking de los peores", re.I
)
# Donde se dice qué no es una alerta o qué no se dice, y el nombre de un oficio.
SE_PERMITEN = (
    "No constituyen prueba ni indicio de irregularidad",
    "No son prueba ni indicio de irregularidad",
    "no prueba ninguna irregularidad",
    "ni prueban una irregularidad",
    "no es confirmar una irregularidad",
    "nunca de corrupción",
    'nunca "corrupción"',
    "¿Encontraste corrupción?",
    "No señala culpables",
    "Detectar o afirmar corrupción, fraude o irregularidades",
    "prevención de fraude",
    'corrupción, fraude, irregular, sospechoso, culpable, "ranking de los peores"',
)


def _textos_publicos() -> dict[str, str]:
    """Todo lo que alguien puede leer, en una línea y sin las marcas de comentario. No están la
    bitácora ni los planes: cuentan el trabajo, y pueden hablar de esas palabras."""
    carpetas = ("docs", "transform", "src", "powerbi", ".github")
    rutas = [ruta for carpeta in carpetas for ruta in (RAIZ / carpeta).rglob("*")]
    fuera = ("docs/planes/", "docs/bitacora.md", "transform/target/", "transform/logs/")
    textos = {}
    for ruta in [RAIZ / "README.md", *rutas]:
        nombre = ruta.relative_to(RAIZ).as_posix()
        if ruta.suffix in {".md", ".sql", ".yml", ".csv", ".py"} and not nombre.startswith(fuera):
            sin_marcas = re.sub(r"^\s*(#|--|>)\s?", "", ruta.read_text("utf-8"), flags=re.M)
            textos[nombre] = " ".join(sin_marcas.split())
    return textos


def test_el_lenguaje_sigue_el_glosario():
    """Se habla de alertas para revisión. Las palabras que se evitan solo salen donde se explica que
    una alerta no es eso."""
    glosario = (RAIZ / "docs" / "diseno_tecnico.md").read_text(encoding="utf-8")
    evitar = re.search(r"^\| Usar \| Evitar \|\n.+\n\| .+? \| (.+) \|$", glosario, flags=re.M)
    palabras = [palabra.strip(' "') for palabra in evitar.group(1).split(",")]
    assert len(palabras) == 6
    assert [palabra for palabra in palabras if not EVITADAS.fullmatch(palabra)] == []

    textos = _textos_publicos()
    assert {"README.md", "docs/alertas.md", "transform/seeds/reglas_alerta.csv"} <= textos.keys()
    sin_usar = [frase for frase in SE_PERMITEN if not any(frase in t for t in textos.values())]
    assert sin_usar == []
    halladas = {}
    for nombre, texto in textos.items():
        for frase in SE_PERMITEN:
            texto = texto.replace(frase, "")
        if EVITADAS.search(texto):
            halladas[nombre] = EVITADAS.findall(texto)
    assert halladas == {}
