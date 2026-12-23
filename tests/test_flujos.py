"""Los flujos de GitHub Actions: qué puede escribir, qué secretos ve y qué deja salir cada paso."""

from __future__ import annotations

import math
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[1]
FLUJOS = sorted((RAIZ / ".github" / "workflows").glob("*.yml"))
SEMANAL = RAIZ / ".github" / "workflows" / "actualizacion_semanal.yml"
PAGINA = RAIZ / ".github" / "workflows" / "docs.yml"

SAL = "${{ secrets.SAL_SEUDONIMOS }}"
TOKEN_SOCRATA = "${{ secrets.SOCRATA_APP_TOKEN }}"
TOKEN_GITHUB = "${{ github.token }}"

A_LA_PAGINA = ' | tee -a "$GITHUB_STEP_SUMMARY"'
HACE_FALTA = 'uv run --locked python -m radar.publicacion hace-falta >> "$GITHUB_OUTPUT"'
PUBLICAR = f"uv run --locked python -m radar.publicacion publicar{A_LA_PAGINA}"
BORRADOR = f"uv run --locked python -m radar.publicacion publicar --borrador{A_LA_PAGINA}"

# Lo que corre cada job, en orden, y con qué condición.
PREPARAR = [("actions/checkout", None), ("astral-sh/setup-uv", None), ("uv sync --locked", None)]
SI_VA_A_SALIR = "github.event_name == 'schedule' || inputs.hasta != 'comparar'"
PASOS = {
    "decidir": [*PREPARAR, (HACE_FALTA, None)],
    "construir": [
        *PREPARAR,
        ("make sal", None),
        ("make extract", None),
        ("make frescura", None),
        ("make build", None),
        ("make export", None),
        (f"make novedades{A_LA_PAGINA}", None),
        # También si algo falló: es el que lo explica.
        (f"make resumen{A_LA_PAGINA}", "${{ !cancelled() }}"),
        ("actions/upload-artifact", SI_VA_A_SALIR),
    ],
    "publicar": [
        *PREPARAR,
        ("actions/download-artifact", None),
        (PUBLICAR, "inputs.hasta != 'borrador'"),
        (BORRADOR, "inputs.hasta == 'borrador'"),
    ],
}

en_cada_flujo = pytest.mark.parametrize("ruta", FLUJOS, ids=lambda ruta: ruta.stem)


def _flujo(ruta: Path) -> dict:
    flujo = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    flujo["on"] = flujo.pop(True)  # para YAML, «on» sin comillas es «verdadero»
    return flujo


def _pasos(ruta: Path) -> list[tuple[str, dict]]:
    """Cada paso, con el nombre de su job."""
    jobs = _flujo(ruta)["jobs"]
    return [(nombre, paso) for nombre, job in jobs.items() for paso in job["steps"]]


def _que_corre(paso: dict) -> str:
    """El comando, o la acción sin su versión."""
    return paso["run"] if "run" in paso else paso["uses"].split("@")[0]


def _que_leen_secretos(ruta: Path) -> list[str]:
    """Las expresiones que dan un secreto o el token de GitHub, estén donde estén. Hay más de una
    forma de escribirlas: ``secrets.SAL``, ``secrets['SAL']``, ``toJSON(secrets)``."""
    expresiones = re.findall(r"\$\{\{.*?\}\}", ruta.read_text(encoding="utf-8"), re.DOTALL)
    return [e for e in expresiones if re.search("secrets|token|tojson", e, re.IGNORECASE)]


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
    if _que_leen_secretos(ruta):
        assert _flujo(ruta)["on"].keys() <= {"schedule", "workflow_dispatch"}


# --- La actualización semanal ---


def test_corre_el_lunes_dos_veces_y_el_martes_una():
    """En UTC: 06:17 y 12:17 del lunes, y 06:17 del martes en Bogotá. Con otro número pasaría a otro
    día, sin avisar. Son tres porque GitHub atrasa o pierde algunas."""
    assert _flujo(SEMANAL)["on"]["schedule"] == [
        {"cron": "17 11 * * 1"},
        {"cron": "17 17 * * 1"},
        {"cron": "17 11 * * 2"},
    ]


@pytest.mark.parametrize("job", list(PASOS))
def test_cada_job_corre_estos_pasos_y_ninguno_mas(job):
    """A un paso con una condición de más, GitHub lo salta y da la corrida por buena. Y cada comando
    es uno solo: lo que se le agregue con ``&&`` corre con los mismos datos y permisos."""
    pasos = _flujo(SEMANAL)["jobs"][job]["steps"]
    assert [(_que_corre(paso), paso.get("if")) for paso in pasos] == PASOS[job]


def test_ninguna_parte_del_flujo_trae_opciones_de_mas():
    """``defaults`` o ``shell`` cambian cómo falla un comando; ``continue-on-error`` lo tapa; un
    ``env`` del flujo le llega a todos."""
    flujo = _flujo(SEMANAL)
    assert flujo.keys() == {"name", "on", "permissions", "concurrency", "defaults", "jobs"}
    assert flujo["defaults"] == {"run": {"shell": "bash"}}
    assert flujo["jobs"].keys() == PASOS.keys()
    basicas = {"name", "runs-on", "timeout-minutes", "permissions", "steps"}
    assert {nombre: job.keys() - basicas for nombre, job in flujo["jobs"].items()} == {
        "decidir": {"outputs"},
        "construir": {"needs", "if", "env"},
        "publicar": {"needs", "if"},
    }
    conocidas = {"name", "id", "if", "env", "run", "uses", "with", "timeout-minutes"}
    assert [paso["name"] for _, paso in _pasos(SEMANAL) if paso.keys() - conocidas] == []


def test_cada_secreto_llega_solo_a_sus_pasos():
    variables = {
        (job, paso.get("run")): paso["env"] for job, paso in _pasos(SEMANAL) if "env" in paso
    }
    con_sal = {"SAL_SEUDONIMOS": SAL}
    con_github = {"GITHUB_TOKEN": TOKEN_GITHUB}
    # Este no es un secreto: solo dice si algo falló antes.
    estado = {"ESTADO_DEL_JOB": "${{ job.status }}"}
    assert variables.pop(("construir", f"make resumen{A_LA_PAGINA}")) == estado
    assert variables == {
        ("decidir", HACE_FALTA): con_github,
        ("construir", "make sal"): con_sal,
        ("construir", "make extract"): {"SOCRATA_APP_TOKEN": TOKEN_SOCRATA},
        ("construir", "make frescura"): con_sal,
        ("construir", "make build"): con_sal,
        ("construir", f"make novedades{A_LA_PAGINA}"): con_github,
        ("publicar", PUBLICAR): con_github,
        ("publicar", BORRADOR): con_github,
    }
    # Ni en el flujo, ni en un job, ni en los datos de una acción.
    en_los_pasos = [valor for variable in variables.values() for valor in variable.values()]
    assert sorted(_que_leen_secretos(SEMANAL)) == sorted(en_los_pasos)
    assert _flujo(SEMANAL)["jobs"]["construir"]["env"] == {"DBT_LOG_LEVEL": "none"}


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


def test_una_corrida_no_corta_a_otra_ni_le_quita_el_turno():
    """Cancelarla a mitad de camino dejaría un borrador, y dos a la vez se borrarían el suyo. Sin
    ``queue: max`` solo espera una: otra que llegue cancela a esa, y podría ser el respaldo."""
    assert _flujo(SEMANAL)["concurrency"] == {
        "group": "actualizacion-semanal",
        "cancel-in-progress": False,
        "queue": "max",
    }


# --- La página de dbt ---


def test_la_pagina_sale_de_la_muestra_inventada():
    """Es pública: al servidor que la arma no llegan ni los secretos ni los datos reales."""
    assert _que_leen_secretos(PAGINA) == []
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
    # A mano se puede lanzar desde otra rama: ahí solo se arma, para probarla.
    assert flujo["jobs"]["publicar"]["if"] == "github.ref == 'refs/heads/main'"
