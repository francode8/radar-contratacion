"""Los flujos de GitHub Actions: qué puede escribir, qué secretos ve y qué deja salir cada paso."""

from __future__ import annotations

import math
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from muestra_sintetica import MUESTRA, SAL_INVENTADA, escribir_raw

RAIZ = Path(__file__).resolve().parents[1]
FLUJOS = sorted((RAIZ / ".github" / "workflows").glob("*.yml"))
SEMANAL = RAIZ / ".github" / "workflows" / "actualizacion_semanal.yml"
PAGINA = RAIZ / ".github" / "workflows" / "docs.yml"

SAL = "${{ secrets.SAL_SEUDONIMOS }}"
TOKEN_SOCRATA = "${{ secrets.SOCRATA_APP_TOKEN }}"
TOKEN_GITHUB = "${{ github.token }}"

PUBLICAR = 'uv run --locked python -m radar.publicacion publicar | tee -a "$GITHUB_STEP_SUMMARY"'
BORRADOR = PUBLICAR.replace("publicar |", "publicar --borrador |")

en_cada_flujo = pytest.mark.parametrize("ruta", FLUJOS, ids=lambda ruta: ruta.stem)


def _flujo(ruta: Path) -> dict:
    flujo = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    flujo["on"] = flujo.pop(True)  # para YAML, «on» sin comillas es «verdadero»
    return flujo


def _pasos(ruta: Path) -> list[tuple[str, dict]]:
    """Cada paso, con el nombre de su job."""
    jobs = _flujo(ruta)["jobs"]
    return [(nombre, paso) for nombre, job in jobs.items() for paso in job["steps"]]


# --- En todos los flujos ---


@en_cada_flujo
def test_las_acciones_van_fijadas_por_sha(ruta):
    """Una etiqueta como ``v7`` puede cambiar de código sin avisar. El SHA completo, no."""
    usos = re.findall(r"uses: (.+)", ruta.read_text(encoding="utf-8"))
    assert len(usos) == len([paso for _, paso in _pasos(ruta) if "uses" in paso])
    fijada = re.compile(r"[\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+")
    assert [uso for uso in usos if not fijada.fullmatch(uso)] == []


@en_cada_flujo
def test_ningun_job_escribe_ni_se_eterniza_sin_decirlo(ruta):
    flujo = _flujo(ruta)
    assert flujo["permissions"] in ({}, {"contents": "read"})
    assert [nombre for nombre, job in flujo["jobs"].items() if "timeout-minutes" not in job] == []


@en_cada_flujo
def test_la_sesion_de_git_no_queda_guardada(ruta):
    """``checkout`` deja el token en la carpeta, al alcance de los pasos que siguen."""
    descargas = [paso for _, paso in _pasos(ruta) if "checkout@" in paso.get("uses", "")]
    assert descargas
    assert [paso["with"]["persist-credentials"] for paso in descargas] == [False] * len(descargas)


@en_cada_flujo
def test_un_comando_no_lleva_expresiones(ruta):
    """``${{ }}`` se reemplaza antes de que bash lea el comando, y podría traer otro comando."""
    assert [paso["run"] for _, paso in _pasos(ruta) if "${{" in paso.get("run", "")] == []


@en_cada_flujo
def test_el_flujo_con_secretos_no_corre_en_pr(ruta):
    """El código de un PR puede ser de cualquiera."""
    if "secrets." in ruta.read_text(encoding="utf-8"):
        assert _flujo(ruta)["on"].keys() <= {"schedule", "workflow_dispatch"}


# --- La actualización semanal ---


def test_cada_secreto_llega_solo_a_sus_pasos():
    variables = {
        (job, paso.get("run")): paso["env"] for job, paso in _pasos(SEMANAL) if "env" in paso
    }
    con_sal = {"SAL_SEUDONIMOS": SAL}
    con_github = {"GITHUB_TOKEN": TOKEN_GITHUB}
    assert variables == {
        ("decidir", 'uv run --locked python -m radar.publicacion hace-falta >> "$GITHUB_OUTPUT"'): (
            con_github
        ),
        ("construir", "make sal"): con_sal,
        ("construir", "make extract"): {"SOCRATA_APP_TOKEN": TOKEN_SOCRATA},
        ("construir", "make frescura"): con_sal,
        ("construir", "make build"): con_sal,
        ("construir", 'make novedades | tee -a "$GITHUB_STEP_SUMMARY"'): con_github,
        ("publicar", PUBLICAR): con_github,
        ("publicar", BORRADOR): con_github,
    }
    # Ni en el flujo, ni en un job, ni en los datos de una acción.
    en_los_pasos = [valor for variable in variables.values() for valor in variable.values()]
    texto = SEMANAL.read_text(encoding="utf-8")
    assert len(re.findall(r"secrets\.|github\.token", texto)) == len(en_los_pasos)


def test_solo_publicar_puede_escribir():
    flujo = _flujo(SEMANAL)
    assert flujo["permissions"] == {}
    assert {nombre: job["permissions"] for nombre, job in flujo["jobs"].items()} == {
        "decidir": {"contents": "read"},
        "construir": {"contents": "read"},
        "publicar": {"contents": "write"},
    }


@pytest.mark.parametrize("job", ["decidir", "construir", "publicar"])
def test_el_tiempo_se_le_acaba_a_un_paso_y_no_al_job(job):
    """Si se le acaba al job, GitHub da la corrida por cancelada: no escribe el resumen, y lo que
    avisa por correo son los fallos. Si se le acaba a un paso, la corrida falla."""
    trabajo = _flujo(SEMANAL)["jobs"][job]
    limites = [paso.get("timeout-minutes", math.inf) for paso in trabajo["steps"] if "run" in paso]
    assert sum(limites) < trabajo["timeout-minutes"]


def test_entre_jobs_solo_pasan_los_ocho_parquet():
    """La foto, la base y ``transform/target/`` traen nombres y documentos: no salen de su job."""
    acciones = [paso for _, paso in _pasos(SEMANAL) if "uses" in paso]
    (subida,) = (paso for paso in acciones if "upload" in paso["uses"])
    (bajada,) = (paso for paso in acciones if "download" in paso["uses"])
    assert subida["with"] == {
        "name": "datos",
        "path": "data/export/*.parquet",
        "if-no-files-found": "error",
        "retention-days": 1,
    }
    assert bajada["with"] == {"name": "datos", "path": "data/export"}
    # La caché es otra salida.
    assert not [paso for paso in acciones if "cache" in paso["uses"]]
    instaladores = [paso["with"] for paso in acciones if "setup-uv@" in paso["uses"]]
    assert [opciones["enable-cache"] for opciones in instaladores] == [False] * 3


def _se_cumple(condicion: str | None, contexto: dict[str, str | None]) -> bool:
    """El ``if`` de un job o de un paso. Aquí solo hay comparaciones unidas con ``||``."""
    if condicion is None:
        return True
    for nombre, valor in contexto.items():
        condicion = condicion.replace(nombre, repr(valor))
    return bool(eval(condicion.replace("||", " or "), {"__builtins__": {}}))


@pytest.mark.parametrize(
    ("evento", "hasta", "hace_falta", "salen"),
    [
        ("schedule", None, "true", ["los Parquet", PUBLICAR]),
        ("schedule", None, "false", []),
        ("workflow_dispatch", "comparar", "true", []),
        ("workflow_dispatch", "borrador", "true", ["los Parquet", BORRADOR]),
        ("workflow_dispatch", "publicar", "true", ["los Parquet", PUBLICAR]),
    ],
)
def test_que_sale_segun_como_se_lanza(evento, hasta, hace_falta, salen):
    contexto = {
        "github.event_name": evento,
        "inputs.hasta": hasta,
        "needs.decidir.outputs.hace_falta": hace_falta,
    }
    corrieron, salieron = set(), []
    for nombre, job in _flujo(SEMANAL)["jobs"].items():
        necesita = {job["needs"]} if "needs" in job else set()
        if not (necesita <= corrieron and _se_cumple(job.get("if"), contexto)):
            continue
        corrieron.add(nombre)
        for paso in job["steps"]:
            if "cancelled" in paso.get("if", "") or not _se_cumple(paso.get("if"), contexto):
                continue
            if "upload-artifact" in paso.get("uses", ""):
                salieron.append("los Parquet")
            elif " publicar" in paso.get("run", ""):
                salieron.append(paso["run"])
    assert salieron == salen


def test_a_mano_y_sin_elegir_nada_solo_compara():
    hasta = _flujo(SEMANAL)["on"]["workflow_dispatch"]["inputs"]["hasta"]
    assert (hasta["default"], hasta["options"]) == (
        "comparar",
        ["comparar", "borrador", "publicar"],
    )


def test_la_decision_llega_al_job_que_la_espera():
    decidir = _flujo(SEMANAL)["jobs"]["decidir"]
    (paso,) = (paso for paso in decidir["steps"] if "id" in paso)
    assert "hace-falta" in paso["run"]
    assert decidir["outputs"] == {"hace_falta": f"${{{{ steps.{paso['id']}.outputs.hace_falta }}}}"}


@pytest.mark.parametrize(
    "comando",
    sorted({paso["run"] for _, paso in _pasos(SEMANAL) if "run" in paso}),
)
def test_ningun_paso_falla_en_silencio(comando, tmp_path):
    """Con bash sin decirlo, ``make … | tee`` queda en verde aunque ``make`` falle."""
    for programa in ("make", "uv"):
        falso = tmp_path / programa
        falso.write_text("#!/bin/sh\nexit 3\n", encoding="utf-8")
        falso.chmod(0o755)
    opciones = {
        "bash": ["--noprofile", "--norc", "-eo", "pipefail"],  # como lo llama GitHub
        None: ["-e"],
    }
    elegido = _flujo(SEMANAL).get("defaults", {}).get("run", {}).get("shell")
    resultado = subprocess.run(
        ["bash", *opciones[elegido], "-c", comando],
        cwd=tmp_path,
        env={
            "PATH": f"{tmp_path}{os.pathsep}/usr/bin{os.pathsep}/bin",
            "GITHUB_OUTPUT": str(tmp_path / "salida"),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "resumen"),
        },
        capture_output=True,
    )
    assert resultado.returncode == 3


def test_ningun_paso_sigue_como_si_nada():
    flujo = _flujo(SEMANAL)
    partes = [*flujo["jobs"].values(), *(paso for _, paso in _pasos(SEMANAL))]
    assert not [parte for parte in partes if "continue-on-error" in parte or "shell" in parte]
    # Solo el resumen corre después de una falla: es el que la explica.
    aunque_falle = [paso for _, paso in _pasos(SEMANAL) if re.search(r"\w\(\)", paso.get("if", ""))]
    assert [paso["run"] for paso in aunque_falle] == [
        'make resumen | tee -a "$GITHUB_STEP_SUMMARY"'
    ]


def test_una_corrida_no_corta_a_otra():
    """Cancelarla a mitad de camino dejaría un borrador, y dos a la vez se borrarían el suyo."""
    turno = _flujo(SEMANAL)["concurrency"]
    assert turno["cancel-in-progress"] is False
    assert "${{" not in turno["group"]


def test_un_build_que_falla_no_escribe_nada_en_el_registro(tmp_path):
    """El registro es público, y un error de dbt puede traer el valor que no pudo convertir."""
    raw = tmp_path / "raw"
    escribir_raw(raw, {tabla: filas for tabla, filas in MUESTRA.items() if tabla != "proveedores"})
    orden = [Path(sys.executable).with_name("dbt"), "build", "--select", "stg_secop__proveedores"]
    carpetas = ["--target-path", tmp_path / "target", "--log-path", tmp_path / "logs"]
    proyecto = ["--project-dir", "transform", "--profiles-dir", "transform"]
    variables = {
        "RADAR_RAW": str(raw),
        "RADAR_WAREHOUSE": str(tmp_path / "radar.duckdb"),
        "SAL_SEUDONIMOS": SAL_INVENTADA,
        "PYTHON_DOTENV_DISABLED": "1",
    }
    resultado = subprocess.run(
        [*orden, *proyecto, *carpetas],
        cwd=RAIZ,
        env={**os.environ, **variables, **_flujo(SEMANAL)["jobs"]["construir"]["env"]},
        capture_output=True,
        text=True,
    )
    assert (resultado.returncode, resultado.stdout + resultado.stderr) == (1, "")


# --- La página de dbt ---


def test_la_pagina_sale_de_la_muestra_inventada():
    """Es pública: al servidor que la arma no llegan ni los secretos ni los datos reales."""
    assert "secrets." not in PAGINA.read_text(encoding="utf-8")
    comandos = [paso["run"] for _, paso in _pasos(PAGINA) if "run" in paso]
    assert comandos == ["uv sync --locked", "make docs-sintetico"]


def test_solo_se_publica_la_pagina():
    """``transform/target/`` trae además el resultado de cada prueba y las rutas del servidor."""
    (entrega,) = (paso for _, paso in _pasos(PAGINA) if "upload" in paso.get("uses", ""))
    assert entrega["with"] == {"path": "data/ci/docs"}


def test_quien_publica_la_pagina_no_puede_tocar_el_codigo():
    flujo = _flujo(PAGINA)
    assert {nombre: job["permissions"] for nombre, job in flujo["jobs"].items()} == {
        "armar": {"contents": "read"},
        "publicar": {"pages": "write", "id-token": "write"},
    }
    assert flujo["on"]["push"] == {"branches": ["main"]}
