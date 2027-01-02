"""El release semanal: sale completo o no sale (radar.publicacion).

Todo ocurre contra un GitHub inventado, en memoria (github_falso). En cada prueba, ``latest``
empieza en la v0.3.0, con la foto del 21-dic, y la foto nueva es la del 28-dic.
"""

from __future__ import annotations

import re
from datetime import date
from functools import partial

import duckdb
import httpx
import pytest

from conftest import RAIZ
from fotos_inventadas import (
    AHORA,
    ANTES,
    TABLAS,
    contrato,
    escribir_foto,
    exportar_tabla,
    leer,
    modificacion,
)
from github_falso import REPOSITORIO, TOKEN, Falla, GitHubFalso
from radar.publicacion import __main__ as consola
from radar.publicacion.github import ClienteGitHub, ErrorDeGitHub
from radar.publicacion.release import (
    ErrorDePublicacion,
    anterior,
    fecha_de_la_foto,
    hace_falta,
    publicar,
)

ETIQUETA = "datos-2026-12-28"
COMMIT = "abc1234" + "0" * 33
ARCHIVOS = [f"{tabla}.parquet" for tabla in TABLAS]


@pytest.fixture
def github() -> GitHubFalso:
    return GitHubFalso()


@pytest.fixture
def esperas() -> list[float]:
    return []


@pytest.fixture
def cliente(github, esperas) -> ClienteGitHub:
    return ClienteGitHub(
        REPOSITORIO, TOKEN, transporte=httpx.MockTransport(github.atender), dormir=esperas.append
    )


@pytest.fixture
def foto_anterior(github, tmp_path) -> dict[str, bytes]:
    """La v0.3.0, que es latest: diez contratos y cinco modificaciones, sin alertas."""
    carpeta = escribir_foto(
        tmp_path / "anterior",
        ANTES,
        [contrato(n) for n in range(10)],
        [modificacion(n) for n in range(5)],
        con_alertas=False,
    )
    github.agregar("v0.3.0", leer(carpeta), latest=True)
    github.pedidos.clear()
    return leer(carpeta)


def github_archivos(github: GitHubFalso, etiqueta: str) -> dict[str, bytes]:
    (release,) = [r for r in github.releases.values() if r["tag_name"] == etiqueta]
    return {nombre: contenido for nombre, (_, contenido) in release["archivos"].items()}


@pytest.fixture
def foto(foto_anterior, tmp_path):
    """La foto nueva: dos contratos y una modificación más."""
    return escribir_foto(
        tmp_path / "nueva",
        AHORA,
        [contrato(n) for n in range(12)],
        [modificacion(n) for n in range(6)],
    )


# --- Sale completo -----------------------------------------------------------------------------


def test_publica_todos_y_quedan_como_latest(github, cliente, foto):
    dice = publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert ETIQUETA in dice
    assert github.etiqueta_latest == ETIQUETA
    assert github.etiquetas(borrador=False) == ["v0.3.0", ETIQUETA]
    assert github.etiquetas(borrador=True) == []
    release = github.releases[github.latest]
    assert {n: contenido for n, (_, contenido) in release["archivos"].items()} == leer(foto)
    assert sorted(release["archivos"]) == sorted(ARCHIVOS)
    assert len(ARCHIVOS) == 13
    assert release["target_commitish"] == COMMIT


def test_primero_es_un_borrador_y_se_hace_visible_de_una_vez(github, cliente, foto):
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    metodos = [pedido.split()[0] for pedido in github.escrituras]
    assert metodos == ["POST", *["POST"] * len(ARCHIVOS), "PATCH"]


def test_las_notas_dicen_que_cambio_de_donde_sale_y_con_que_licencia(github, cliente, foto):
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    notas = github.releases[github.latest]["body"]
    assert "| Contratos nuevos en la fuente | 2 |" in notas
    assert COMMIT[:7] in notas
    for texto in ("CC BY-SA 4.0", "Colombia Compra Eficiente", "seudónimo", "ADR-005"):
        assert texto in notas
    assert "CO1." not in notas


def test_los_enlaces_de_las_notas_llevan_a_archivos_que_existen(github, cliente, foto):
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    notas = github.releases[github.latest]["body"]
    enlaces = re.findall(rf"{REPOSITORIO}/blob/{COMMIT}/([^)]+)\)", notas)
    assert len(enlaces) >= 3
    assert [enlace for enlace in enlaces if not (RAIZ / enlace).is_file()] == []


def test_las_notas_traen_el_aviso_de_las_alertas(github, cliente, foto):
    """El mismo de cada página del tablero (docs/diseno_tecnico.md, §11), y dónde se explican."""
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    notas = github.releases[github.latest]["body"]
    diseno = (RAIZ / "docs" / "diseno_tecnico.md").read_text(encoding="utf-8")
    (aviso,) = re.findall(r"^> (Las alertas son señales .+)$", diseno, flags=re.M)
    assert aviso in notas
    assert f"/blob/{COMMIT}/docs/alertas.md)" in notas


# Lo que agregó cada fase a la publicación.
DE_LA_F7 = {"ind_proceso.parquet", "ind_entidad_anual.parquet"}
DE_LA_F8 = {"dim_regla.parquet", "fct_alertas.parquet"}
DE_LA_F9 = {"dq_resultados.parquet"}


def _sin(tablas: set[str], archivos: dict) -> dict:
    assert archivos.keys() > tablas
    return {nombre: a for nombre, a in archivos.items() if nombre not in tablas}


@pytest.mark.parametrize(
    ("le_faltan", "traia"),
    [(DE_LA_F7 | DE_LA_F8 | DE_LA_F9, 8), (DE_LA_F8 | DE_LA_F9, 10), (DE_LA_F9, 12)],
    ids=["de antes de la F7", "de antes de la F8", "de antes de la F9"],
)
def test_despues_de_un_release_con_menos_archivos_salen_los_trece(
    le_faltan, traia, github, cliente, foto
):
    """Para comparar bastan los contratos y las modificaciones, que están en todos."""
    anterior_ = github.releases[github.latest]
    anterior_["archivos"] = _sin(le_faltan, anterior_["archivos"])
    assert len(anterior_["archivos"]) == traia
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == ETIQUETA
    publicado = github.releases[github.latest]
    assert set(publicado["archivos"]) - set(anterior_["archivos"]) == le_faltan
    assert "| Contratos en prioridad Alta | 0 | la foto anterior no la traía |" in publicado["body"]


def test_el_respaldo_de_esa_semana_trae_las_tablas_nuevas(github, cliente, foto, tmp_path):
    """Si la F8 entra a main entre la corrida del lunes y su respaldo del martes, al release de la
    semana le faltan las alertas: el respaldo corre y publica la foto del martes."""
    martes = date(2026, 12, 29)
    github.agregar(ETIQUETA, _sin(DE_LA_F8, leer(foto)), latest=True)
    assert hace_falta(cliente, "schedule", martes)
    del_martes = escribir_foto(
        tmp_path / "martes",
        martes,
        [contrato(n) for n in range(12)],
        [modificacion(n) for n in range(6)],
    )
    publicar(cliente, del_martes, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == "datos-2026-12-29"
    assert sorted(github.releases[github.latest]["archivos"]) == sorted(ARCHIVOS)
    assert not hace_falta(cliente, "schedule", martes)


# --- O no sale ---------------------------------------------------------------------------------

CORTES = {
    "al crear": ("crear", "caída"),
    **{f"al subir {archivo}": (f"subir {archivo}", "caída") for archivo in ARCHIVOS},
    "al publicar": ("publicar", "caída"),
    **{f"{a} con otro contenido": (f"subir {a}", "otro contenido") for a in ARCHIVOS},
    **{f"{a} a medias": (f"subir {a}", "a medias") for a in ARCHIVOS},
}


@pytest.mark.parametrize(("donde", "modo"), CORTES.values(), ids=CORTES)
def test_si_se_corta_latest_no_cambia(donde, modo, github, cliente, foto, foto_anterior):
    github.fallas[donde] = Falla(modo)
    with pytest.raises(ErrorDeGitHub):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == "v0.3.0"
    assert github.etiquetas(borrador=False) == ["v0.3.0"]
    archivos = github.releases[github.latest]["archivos"]
    assert {n: contenido for n, (_, contenido) in archivos.items()} == foto_anterior


@pytest.mark.parametrize(("donde", "modo"), CORTES.values(), ids=CORTES)
def test_un_corte_pasajero_se_repite_y_sale_uno_solo(donde, modo, github, cliente, foto, esperas):
    github.fallas[donde] = Falla(modo, veces=1)
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == ETIQUETA
    assert github.etiquetas(borrador=False) == ["v0.3.0", ETIQUETA]
    assert github.etiquetas(borrador=True) == []
    assert len(esperas) == 1  # le da un respiro a GitHub antes de repetir


def test_la_corrida_siguiente_borra_el_borrador_que_quedo(github, cliente, foto):
    """Solo los borradores de datos: uno de una persona se queda, y uno publicado también."""
    github.agregar("datos-2026-12-21", {"dim_fecha.parquet": b"publicado"})
    github.agregar("datos-2026-12-28", {"dim_fecha.parquet": b"a medias"}, borrador=True)
    github.agregar("datos-2026-12-14", borrador=True)
    de_una_persona = ["v0.4.0", "datos-prueba", "datos-2026-13-01", "datos-2026-12-28-prueba"]
    for etiqueta in de_una_persona:
        github.agregar(etiqueta, borrador=True)
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiquetas(borrador=True) == de_una_persona
    assert github.etiquetas(borrador=False) == ["v0.3.0", "datos-2026-12-21", ETIQUETA]
    assert github.etiqueta_latest == ETIQUETA


@pytest.mark.parametrize("donde", ["borrar", "crear", f"subir {ARCHIVOS[0]}", "publicar"])
def test_si_se_pierde_la_respuesta_repetir_no_dana_nada(donde, github, cliente, foto):
    """GitHub lo hizo, pero no alcanzó a decirlo."""
    github.agregar(ETIQUETA, borrador=True)
    github.fallas[donde] = Falla("se pierde", veces=1)
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiquetas(borrador=False) == ["v0.3.0", ETIQUETA]
    assert github.etiquetas(borrador=True) == []
    assert github.etiqueta_latest == ETIQUETA


def test_si_se_pierden_todas_las_respuestas_al_publicar_mira_si_quedo(github, cliente, foto):
    """GitHub publicó y nunca lo confirmó. Decir que no salió nada sería falso."""
    github.fallas["publicar"] = Falla("se pierde")
    assert ETIQUETA in publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == ETIQUETA


def test_si_tampoco_se_puede_mirar_dice_que_no_se_sabe(github, cliente, foto):
    github.fallas["publicar"] = Falla("se cae")
    with pytest.raises(ErrorDePublicacion, match=f"no se sabe si {ETIQUETA} quedó") as error:
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert TOKEN not in str(error.value) and error.value.__cause__ is None


def test_repetir_la_corrida_del_mismo_dia_no_cambia_nada(github, cliente, foto):
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    github.pedidos.clear()
    assert "ya está publicada" in publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.escrituras == []


def test_una_foto_mas_vieja_no_se_publica(github, cliente, foto, tmp_path):
    """Alguien repite hoy un job de la semana pasada: su foto taparía la nueva."""
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    vieja = escribir_foto(tmp_path / "vieja", date(2026, 12, 27), [contrato(n) for n in range(12)])
    github.pedidos.clear()
    with pytest.raises(ErrorDePublicacion, match=r"2026-12-27, más vieja .* 2026-12-28"):
        publicar(cliente, vieja, commit=COMMIT, borrador=False)
    assert github.escrituras == []


def test_un_release_viejo_que_se_volvio_a_publicar_no_es_el_anterior(
    github, cliente, foto, tmp_path
):
    """Manda el día de la foto, no cuándo se publicó: si no, una foto vieja taparía a la nueva."""
    enero = escribir_foto(tmp_path / "enero", date(2027, 1, 4), [contrato(n) for n in range(12)])
    github.agregar("datos-2027-01-04", leer(enero), latest=True)
    github.agregar("datos-2026-12-21", github_archivos(github, "v0.3.0"))
    github.pedidos.clear()
    assert anterior(cliente.releases()).etiqueta == "datos-2027-01-04"
    with pytest.raises(ErrorDePublicacion, match="más vieja que la publicada"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.escrituras == []


@pytest.mark.parametrize(
    "archivos",
    [
        pytest.param(None, id="la etiqueta sola"),
        pytest.param([], id="un release vacío"),
        pytest.param(ARCHIVOS, id="uno marcado como previo"),
    ],
)
def test_una_etiqueta_que_ya_existe_no_se_reutiliza(archivos, github, cliente, foto):
    """GitHub no la movería: los datos quedarían con el código de la corrida que la creó."""
    if archivos is None:
        github.etiquetas_de_git.add(ETIQUETA)
    else:
        github.agregar(ETIQUETA, {a: b"" for a in archivos}, previo=bool(archivos))
    with pytest.raises(ErrorDePublicacion, match=f"Ya existe la etiqueta {ETIQUETA}"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.escrituras == []


def test_si_no_se_puede_buscar_la_etiqueta_no_sigue(github, cliente, foto):
    """Un 404 dice que no existe. Con otro error no se sabe, y seguir sería adivinar."""
    github.fallas["etiqueta"] = Falla("caída")
    with pytest.raises(ErrorDeGitHub, match="buscar la etiqueta"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.escrituras == []


def test_un_impedimento_no_deja_ni_un_borrador(github, cliente, foto_anterior, tmp_path):
    otra_sal = escribir_foto(tmp_path / "otra", AHORA, [contrato(n, "otra") for n in range(10)])
    with pytest.raises(ErrorDePublicacion, match="SAL_SEUDONIMOS"):
        publicar(cliente, otra_sal, commit=COMMIT, borrador=False)
    assert github.escrituras == []


def test_sin_un_release_para_comparar_no_se_publica(github, cliente, tmp_path):
    github.agregar("v0.1.0", {"mart_contratos_mensual.parquet": b"solo uno"}, latest=True)
    foto = escribir_foto(tmp_path / "nueva", AHORA, [contrato(1)])
    with pytest.raises(ErrorDePublicacion, match="con el cual comparar"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.escrituras == []


def test_un_release_sin_datos_no_sirve_para_comparar(github, cliente, foto):
    """Un release de solo código que quedó como latest: se compara con los datos, y se corrige."""
    github.agregar("v0.4.0", latest=True)
    github.agregar("v0.5.0-rc.1", {a: b"de prueba" for a in ARCHIVOS}, previo=True)
    github.agregar("datos-2026-12-25", {a: b"de prueba" for a in ARCHIVOS}, borrador=True)
    assert anterior(cliente.releases()).etiqueta == "v0.3.0"
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == ETIQUETA


# --- Después de publicar -----------------------------------------------------------------------


def test_latest_tarda_en_cambiar(github, cliente, foto, esperas):
    """GitHub puede tardar en mostrar el cambio: se insiste antes de dar la corrida por mala."""
    github.latest_atrasado = 3
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == ETIQUETA
    assert len(esperas) == 3


def test_si_latest_no_cambia_dice_que_el_release_ya_esta_publicado(github, cliente, foto, esperas):
    github.latest_atrasado = 10**6
    with pytest.raises(ErrorDePublicacion, match=f"{ETIQUETA} ya está publicado") as error:
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert f"gh release edit {ETIQUETA} --latest" in str(error.value)
    assert 240 <= sum(esperas) <= 360  # unos cinco minutos


def test_si_no_se_puede_comprobar_dice_que_ya_esta_publicado(github, cliente, foto, esperas):
    """Sin decirlo, parecería que no salió nada."""
    github.fallas["bajar de latest"] = Falla("caída")
    with pytest.raises(ErrorDePublicacion, match=f"{ETIQUETA} ya está publicado"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == ETIQUETA
    assert 240 <= sum(esperas) <= 360  # unos cinco minutos también si GitHub está caído


def test_comprueba_lo_que_baja_cualquiera(github, cliente, foto):
    """Baja todos desde latest y sin sesión, como Power BI."""
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    bajados = [p.rsplit("/", 1)[1] for p in github.pedidos if "/latest/download/" in p]
    assert sorted(bajados) == sorted(ARCHIVOS)


def test_si_latest_lleva_a_otro_release_lo_dice(github, cliente, foto):
    """La foto ya salió, y alguien marcó otro como latest: el tablero no encuentra los datos.

    No se cambia solo: puede que lo hayan hecho a propósito, para devolver esta publicación.
    """
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    github.agregar("v0.4.0", latest=True)
    github.pedidos.clear()
    for intento in (
        lambda: publicar(cliente, foto, commit=COMMIT, borrador=False),
        lambda: hace_falta(cliente, "schedule", LUNES),
    ):
        with pytest.raises(ErrorDePublicacion, match=r"latest lleva a v0\.4\.0") as error:
            intento()
        assert f"gh release edit {ETIQUETA} --latest" in str(error.value)
    assert github.escrituras == []


def test_si_al_release_de_hoy_le_falta_un_archivo_no_dice_que_esta_bien(github, cliente, foto):
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    del github.releases[github.latest]["archivos"]["dim_fecha.parquet"]
    with pytest.raises(ErrorDePublicacion, match=r"le falta dim_fecha\.parquet"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)


# --- Desde dónde y hasta dónde -----------------------------------------------------------------


def test_el_modo_borrador_no_publica(github, cliente, foto):
    dice = publicar(cliente, foto, commit=None, borrador=True)
    assert "borrador" in dice
    assert github.etiquetas(borrador=True) == [ETIQUETA]
    assert github.etiquetas(borrador=False) == ["v0.3.0"]
    assert github.etiqueta_latest == "v0.3.0"
    assert not any(pedido.startswith("PATCH") for pedido in github.pedidos)
    (borrador,) = [r for r in github.releases.values() if r["draft"]]
    assert len(borrador["archivos"]) == len(ARCHIVOS)
    # Sin commit, GitHub usa main. Con el de una rama que cambia un flujo, no deja crearlo.
    assert "target_commitish" not in borrador


@pytest.mark.parametrize("donde", ["crear", "publicar"])
def test_si_main_cambio_un_flujo_lo_dice(donde, github, cliente, foto, esperas):
    """GitHub responde 404 si el commit ya no tiene los mismos flujos que main. No insiste, y
    *Re-run jobs* tampoco sirve: vuelve a usar el mismo commit."""
    github.fallas[donde] = Falla("404")
    with pytest.raises(ErrorDeGitHub, match=r"lanza una corrida nueva.*hasta=publicar"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.etiqueta_latest == "v0.3.0"
    assert esperas == []


# --- ¿Hace falta esta corrida? -----------------------------------------------------------------

LUNES = date(2026, 12, 28)


@pytest.mark.parametrize(
    ("publicadas", "evento", "hoy", "esperado"),
    [
        pytest.param([], "schedule", LUNES, True, id="todavía no hay"),
        pytest.param(["datos-2026-12-21"], "schedule", LUNES, True, id="la semana pasada"),
        pytest.param(["datos-2026-12-27"], "schedule", LUNES, True, id="ayer domingo"),
        pytest.param([ETIQUETA], "schedule", LUNES, False, id="el respaldo del lunes"),
        pytest.param([ETIQUETA], "schedule", date(2026, 12, 29), False, id="llegó el martes"),
        pytest.param(["datos-2026-12-30"], "schedule", date(2027, 1, 3), False, id="el domingo"),
        pytest.param([ETIQUETA, "datos-2026-12-30"], "schedule", date(2027, 1, 3), False, id="dos"),
        pytest.param([ETIQUETA], "schedule", date(2027, 1, 4), True, id="el otro lunes"),
        pytest.param([ETIQUETA], "workflow_dispatch", LUNES, True, id="a mano, siempre"),
        pytest.param(["v2026-12-28", "datos-prueba"], "schedule", LUNES, True, id="otra etiqueta"),
        pytest.param(["datos-2026-12-32"], "schedule", LUNES, True, id="un día que no existe"),
        pytest.param(["datos-2027-12-27"], "schedule", LUNES, True, id="un día que no ha llegado"),
    ],
)
def test_hace_falta(publicadas, evento, hoy, esperado, github, cliente):
    for etiqueta in publicadas:
        github.agregar(etiqueta, {a: b"" for a in ARCHIVOS}, latest=True)
    assert hace_falta(cliente, evento, hoy) is esperado


@pytest.mark.parametrize(
    ("archivos", "previo"),
    [
        pytest.param([], False, id="vacío"),
        pytest.param(ARCHIVOS[1:], False, id="incompleto"),
        pytest.param(ARCHIVOS, True, id="previo"),
    ],
)
def test_un_release_sin_terminar_no_cuenta(archivos, previo, github, cliente):
    """Si contara, las dos corridas del lunes quedarían en verde y sin datos nuevos."""
    github.agregar(ETIQUETA, {a: b"" for a in archivos}, previo=previo)
    assert hace_falta(cliente, "schedule", LUNES)


def test_el_respaldo_no_hace_nada_si_ya_hay_datos_de_la_semana(github, cliente, foto):
    """GitHub puede atrasar el primer horario y correr los dos seguidos: sale un solo release."""
    assert hace_falta(cliente, "schedule", LUNES)
    publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert not hace_falta(cliente, "schedule", LUNES)


def test_un_borrador_no_cuenta_como_los_datos_de_la_semana(github, cliente):
    github.agregar(ETIQUETA, {a: b"" for a in ARCHIVOS}, borrador=True)
    assert hace_falta(cliente, "schedule", LUNES)


def test_un_archivo_que_no_termino_de_subir_no_cuenta(github, cliente):
    """GitHub lo lista igual, con otro estado."""
    release = github.agregar(ETIQUETA, {a: b"" for a in ARCHIVOS})
    release["archivos"][ARCHIVOS[0]] = ("starter", b"")
    assert hace_falta(cliente, "schedule", LUNES)


def test_lee_todos_los_releases(github, cliente):
    """GitHub los da de a cien. Con uno por semana, en dos años pasan de ahí."""
    for numero in range(250):
        github.agregar(f"v{numero}")
    assert len(cliente.releases()) == 250


# --- La foto exportada -------------------------------------------------------------------------


def test_la_fecha_de_la_foto_sale_de_los_archivos(foto):
    assert fecha_de_la_foto(foto) == AHORA


def test_si_falta_un_archivo_no_se_publica(github, cliente, foto):
    (foto / "dim_fecha.parquet").unlink()
    with pytest.raises(ErrorDePublicacion, match=r"dim_fecha\.parquet"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.escrituras == []


def test_cada_archivo_dice_de_que_foto_es(github, cliente, foto):
    """La fecha la escribe make export: sin ella, el archivo salió de otra parte."""
    with duckdb.connect() as con:
        con.execute(f"COPY (SELECT 1 AS uno) TO '{foto / 'dim_fecha.parquet'}' (FORMAT parquet)")
    with pytest.raises(ErrorDePublicacion, match=r"dim_fecha\.parquet no dice"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.escrituras == []


def test_un_archivo_danado_no_se_publica(github, cliente, foto):
    (foto / "dim_fecha.parquet").write_bytes(b"Persona Ficticia Uno")
    with pytest.raises(ErrorDePublicacion, match=r"dim_fecha\.parquet") as error:
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert "Persona" not in str(error.value)
    assert github.escrituras == []


def test_los_archivos_deben_ser_de_la_misma_foto(github, cliente, foto):
    """Las claves de dos corridas no cruzan."""
    escribir_foto(foto, ANTES, [contrato(1)], tablas=["dim_proveedor", "fct_contratos"])
    escribir_foto(foto, AHORA, [contrato(1)], tablas=["fct_contratos"])
    with pytest.raises(ErrorDePublicacion, match="2026-12-21 y 2026-12-28"):
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert github.escrituras == []


# --- El token ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("donde", "modo"),
    [
        (donde, modo)
        for donde in ("listar", "crear", f"subir {ARCHIVOS[0]}", "publicar", "bajar")
        for modo in ("caída", "se pierde", "404")
        # Si se pierde la respuesta al publicar, no hay error: mira y encuentra el release.
        if (donde, modo) != ("publicar", "se pierde")
    ],
)
def test_ningun_error_muestra_el_token(donde, modo, github, cliente, foto):
    """Las descargas, además, van sin sesión: lo comprueba el GitHub inventado."""
    github.fallas[donde] = Falla(modo)
    with pytest.raises((ErrorDeGitHub, ErrorDePublicacion)) as error:
        publicar(cliente, foto, commit=COMMIT, borrador=False)
    assert TOKEN not in str(error.value)
    assert error.value.__cause__ is None


# --- La consola --------------------------------------------------------------------------------


@pytest.fixture
def en_github(monkeypatch, github, foto):
    """El entorno que da GitHub a cada paso, y la carpeta de make export."""
    for variable, valor in {
        "GITHUB_REPOSITORY": REPOSITORIO,
        "GITHUB_TOKEN": TOKEN,
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_SHA": COMMIT,
        "GITHUB_EVENT_NAME": "schedule",
        "RADAR_EXPORT": str(foto),
    }.items():
        monkeypatch.setenv(variable, valor)
    en_memoria = partial(
        ClienteGitHub, transporte=httpx.MockTransport(github.atender), dormir=lambda _: None
    )
    monkeypatch.setattr(consola, "ClienteGitHub", en_memoria)
    monkeypatch.setattr(consola, "hoy_en_colombia", lambda: LUNES)
    return monkeypatch


def test_publicar_desde_main(en_github, github, capsys):
    assert consola.main(["publicar"]) == 0
    assert github.etiqueta_latest == ETIQUETA
    assert github.releases[github.latest]["target_commitish"] == COMMIT
    assert ETIQUETA in capsys.readouterr().out


@pytest.mark.parametrize("ref", ["refs/heads/ci/f6", "refs/tags/v0.4.0", "refs/pull/9/merge", None])
def test_solo_se_publica_desde_main(ref, en_github, github, capsys):
    """Tampoco desde un computador: ahí no hay GITHUB_REF."""
    en_github.delenv("GITHUB_REF") if ref is None else en_github.setenv("GITHUB_REF", ref)
    assert consola.main(["publicar"]) == 1
    assert "solo se publica desde main" in capsys.readouterr().err
    assert github.pedidos == []


def test_un_borrador_si_se_puede_desde_una_rama(en_github, github):
    en_github.setenv("GITHUB_REF", "refs/heads/ci/f6")
    assert consola.main(["publicar", "--borrador"]) == 0
    assert github.etiquetas(borrador=True) == [ETIQUETA]
    assert github.etiqueta_latest == "v0.3.0"
    (borrador,) = [r for r in github.releases.values() if r["draft"]]
    assert "target_commitish" not in borrador


def test_revisar_muestra_las_novedades_y_no_cambia_nada(en_github, github, capsys):
    en_github.delenv("GITHUB_TOKEN")  # en un computador no hace falta
    assert consola.main(["revisar"]) == 0
    assert "| Contratos nuevos en la fuente | 2 |" in capsys.readouterr().out
    assert github.escrituras == []


def test_revisar_dice_si_ya_esta_publicada(en_github, capsys):
    assert consola.main(["publicar"]) == 0
    capsys.readouterr()
    assert consola.main(["revisar"]) == 0
    assert f"ya está publicada, en {ETIQUETA}" in capsys.readouterr().out


def test_si_no_se_pueden_comparar_lo_dice_sin_traza(en_github, foto, capsys):
    with duckdb.connect() as con:
        con.execute("CREATE TABLE fct_contratos AS SELECT 'sin las columnas' AS id_contrato")
        exportar_tabla(con, "fct_contratos", foto, AHORA)
    assert consola.main(["revisar"]) == 1
    dice = capsys.readouterr()
    assert dice.out == ""
    assert dice.err.startswith("Error: no se pudieron comparar")


def test_revisar_dice_por_que_no_se_puede_publicar(en_github, foto, capsys):
    escribir_foto(foto, AHORA, [contrato(n, "otra") for n in range(10)])
    assert consola.main(["revisar"]) == 1
    dice = capsys.readouterr()
    # El motivo va con las novedades: lo que se imprime es la página de la corrida.
    assert "No se puede publicar" in dice.out and "SAL_SEUDONIMOS" in dice.out


def test_hace_falta_se_escribe_como_lo_lee_github(en_github, github, capsys):
    assert consola.main(["hace-falta"]) == 0
    assert capsys.readouterr().out == "hace_falta=true\n"
    github.agregar(ETIQUETA, {a: b"" for a in ARCHIVOS}, latest=True)
    assert consola.main(["hace-falta"]) == 0
    dice = capsys.readouterr()
    assert dice.out == "hace_falta=false\n"
    assert "ya tiene datos publicados" in dice.err


def test_si_github_no_responde_lo_dice_sin_traza(en_github, github, capsys):
    github.fallas["listar"] = Falla("caída")
    for orden in ("hace-falta", "revisar", "publicar"):
        assert consola.main([orden]) == 1
        dice = capsys.readouterr()
        assert dice.out == ""
        assert dice.err.startswith("Error: ") and "respondió 502" in dice.err
        assert TOKEN not in dice.err
