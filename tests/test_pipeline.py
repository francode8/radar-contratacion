"""El corte vertical completo: extracción → dbt → exportación, y los objetivos de make y del CI."""

import itertools
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml

from muestra_sintetica import (
    MUESTRA,
    SAL_INVENTADA,
    adicion,
    contrato,
    escribir_raw,
    modificacion,
    proceso,
    proveedor,
)
from radar.export import parquet
from radar.export.parquet import exportar
from radar.extract import foto, manifiesto
from radar.extract.cliente import ClienteSocrata
from radar.extract.foto import extraer_foto

RAIZ = Path(__file__).resolve().parents[1]
DIA = date(2026, 12, 21)
PASOS = (
    "python -m radar.extract",
    "dbt source freshness",
    "dbt build",
    "python -m radar.export.parquet",
)
necesita_make = pytest.mark.skipif(shutil.which("make") is None, reason="make no está disponible")


def test_corte_vertical_sin_internet(alcance, crear_api, correr_dbt, tmp_path):
    carpeta = tmp_path / "carpeta con tildes ó"
    raw, warehouse = carpeta / "raw", carpeta / "warehouse" / "radar.duckdb"
    cliente, _ = crear_api()
    extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA)
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success
    resumen, *_ = exportar(warehouse, carpeta / "export")
    assert (resumen.tabla, resumen.filas) == ("mart_contratos_mensual", 3)
    with duckdb.connect() as con:
        filas = con.execute(
            "SELECT * FROM read_parquet(?) ORDER BY mes", [str(resumen.archivo)]
        ).fetchall()
        metadatos = dict(
            con.execute(
                "SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)",
                [str(resumen.archivo)],
            ).fetchall()
        )
    assert filas == [
        (date(2025, 3, 1), "Atlántico", "Contratación directa", 1, Decimal("15000000.00"), DIA),
        (date(2025, 6, 1), "Atlántico", "Mínima cuantía", 1, Decimal("0.00"), DIA),
        (
            date(2025, 12, 1),
            "Atlántico",
            "Licitación pública Obra Publica",
            1,
            Decimal("850000000.00"),
            DIA,
        ),
    ]
    assert metadatos["licencia"] == "CC BY-SA 4.0"
    assert metadatos["fecha_extraccion"] == "2026-12-21"


@pytest.mark.parametrize("firmados", [0, 1], ids=["sin contratos", "con uno"])
def test_la_foto_de_la_primera_semana_de_enero(
    firmados, alcance, crear_api, filas_sinteticas, correr_dbt, tmp_path
):
    """El 4 de enero la foto ya pide el año nuevo, que puede no tener contratos todavía."""
    nuevo = filas_sinteticas["contratos"][0] | {
        "id_contrato": "CO1.PCCNTR.1000009",
        "fecha_de_firma": "2027-01-02T10:15:00.000",
        "fecha_de_inicio_del_contrato": "2027-01-04T00:00:00.000",
        "fecha_de_fin_del_contrato": "2027-06-30T00:00:00.000",
        "ultima_actualizacion": "2027-01-03T08:00:00.000",
    }
    contratos = [*filas_sinteticas["contratos"], *[nuevo] * firmados]
    raw, warehouse, dia = tmp_path / "raw", tmp_path / "radar.duckdb", date(2027, 1, 4)
    cliente, _ = crear_api(filas={"contratos": contratos})
    extraer_foto(cliente, alcance, raw, fecha_extraccion=dia)
    por_anio = manifiesto.leer(foto.particion(raw, "contratos", dia))["resultado"]["unidades"]
    assert por_anio["Atlántico 2027"] == firmados
    assert correr_dbt(raw, warehouse).success
    mensual, *_ = exportar(warehouse, tmp_path / "export")
    with duckdb.connect() as con:
        enero = con.execute(
            "SELECT contratos, fecha_extraccion FROM read_parquet(?) WHERE mes = '2027-01-01'",
            [str(mensual.archivo)],
        ).fetchall()
    assert enero == [(1, dia)] * firmados


def _plan_de_make(objetivo: str, *argumentos: str, carpeta: Path = RAIZ) -> list[str]:
    """Las líneas que correría ``make <objetivo>``, sin correrlo (``make -n``).

    Sin las variables de la terminal ni las de un ``make`` que esté corriendo las pruebas.
    """
    ajenas = {"ANIO", "MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "MAKELEVEL"}
    entorno = {
        nombre: valor
        for nombre, valor in os.environ.items()
        if nombre not in ajenas and not nombre.startswith("RADAR_")
    }
    resultado = subprocess.run(
        ["make", "-n", objetivo, *argumentos],
        cwd=carpeta,
        env=entorno,
        capture_output=True,
        text=True,
        check=True,
    )
    return resultado.stdout.splitlines()


def _comandos(plan: list[str]) -> list[str]:
    """La línea de cada paso, en el orden en que corren."""
    return [linea for linea in plan if any(paso in linea for paso in PASOS)]


def _variables(comando: str) -> dict[str, str]:
    """Las que la receta le pone delante al comando: ``RADAR_RAW="data/raw" uv run …``."""
    antes = itertools.takewhile(lambda palabra: palabra != "uv", shlex.split(comando))
    return dict(palabra.split("=", 1) for palabra in antes)


def _carpetas(datos: str) -> dict[str, str]:
    return {
        "RADAR_RAW": f"{datos}/raw",
        "RADAR_WAREHOUSE": f"{datos}/warehouse/radar.duckdb",
        "RADAR_EXPORT": f"{datos}/export",
    }


@necesita_make
def test_make_pipeline_corre_los_pasos_en_orden():
    plan = _plan_de_make("pipeline")
    comandos = _comandos(plan)
    assert len(comandos) == 4
    assert all(paso in comando for paso, comando in zip(PASOS, comandos, strict=True))
    assert not [linea for linea in plan if "--anio" in linea]
    # Se dicen siempre: si .env trajera otra base, dbt la usaría y la exportación no.
    assert [_variables(comando) for comando in comandos] == [_carpetas("data")] * 4


@necesita_make
def test_make_pipeline_mira_la_sal_antes_de_bajar_la_foto():
    """La descarga tarda unos 40 minutos: que falte la sal se sabe antes, no después."""
    plan = _plan_de_make("pipeline")
    (sal,) = (i for i, linea in enumerate(plan) if "python -m radar.sal" in linea)
    (extraer,) = (i for i, linea in enumerate(plan) if PASOS[0] in linea)
    assert sal < extraer


@necesita_make
@pytest.mark.parametrize("objetivo", ["sal", "frescura", "build"])
def test_make_build_y_frescura_leen_env(tmp_path, objetivo):
    """dbt no abre la base sin la sal, y la sal está en ``.env``."""
    shutil.copy2(RAIZ / "Makefile", tmp_path)

    def linea() -> str:
        (con_uv,) = (x for x in _plan_de_make(objetivo, carpeta=tmp_path) if "uv run" in x)
        return con_uv

    assert "--env-file" not in linea()
    (tmp_path / ".env").touch()
    assert "uv run --locked --env-file .env " in linea()


@necesita_make
def test_build_sintetico_no_lee_env(tmp_path):
    """Como en el CI: la muestra es inventada, y su sal también."""
    shutil.copy2(RAIZ / "Makefile", tmp_path)
    (tmp_path / ".env").touch()
    plan = _plan_de_make("build-sintetico", carpeta=tmp_path)
    assert not [linea for linea in plan if "--env-file" in linea]
    (construir,) = (linea for linea in plan if "dbt build" in linea)
    variables = _variables(construir)
    assert variables["SAL_SEUDONIMOS"] == SAL_INVENTADA
    # dbt busca un .env por su cuenta: se mira qué queda en el entorno cuando arranca.
    (tmp_path / ".env").write_text("VARIABLE_DE_CONTROL=leída\n", encoding="utf-8")
    programa = "import dbt.cli.main, os; print(os.environ.get('VARIABLE_DE_CONTROL'))"
    entorno = {k: v for k, v in os.environ.items() if k != "PYTHON_DOTENV_DISABLED"}
    resultado = subprocess.run(
        [sys.executable, "-c", programa],
        cwd=tmp_path,
        env={**entorno, **variables},
        capture_output=True,
        text=True,
        check=True,
    )
    assert resultado.stdout.strip() == "None"


@necesita_make
def test_make_docs_arma_la_pagina_y_la_revisa(tmp_path):
    """Los dos pasos leen la sal de ``.env``: uno para abrir la base y el otro para buscarla."""
    shutil.copy2(RAIZ / "Makefile", tmp_path)
    (tmp_path / ".env").touch()
    # El repositorio tiene una carpeta docs/: make no debe creer que ya está hecho.
    (tmp_path / "docs").mkdir()
    plan = _plan_de_make("docs", "ANIO=2024", carpeta=tmp_path)
    armar, revisar = (linea for linea in plan if "uv run --locked --env-file .env " in linea)
    assert _variables(armar) == _carpetas("data/prueba")
    assert "dbt docs generate --static --project-dir transform " in armar
    assert "python -m radar.documentacion" in revisar
    assert revisar.endswith("--destino data/prueba/docs/index.html")


@pytest.fixture
def con_uv_de_mentira(tmp_path) -> tuple[Callable, Path]:
    """Una copia del Makefile con un ``uv`` que solo anota las carpetas y los argumentos.

    Devuelve la función que corre un objetivo y el archivo donde quedan las llamadas.
    """
    shutil.copy2(RAIZ / "Makefile", tmp_path)
    uv = tmp_path / "uv"
    uv.write_text(
        "#!/bin/sh\n"
        'echo "$RADAR_RAW|$RADAR_WAREHOUSE|$RADAR_EXPORT|$*" >> llamadas\n'
        'exit "$CODIGO"\n',
        encoding="utf-8",
    )
    uv.chmod(0o755)
    llamadas = tmp_path / "llamadas"
    llamadas.touch()

    def correr(objetivo: str, codigo: int = 0, **variables: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["make", objetivo],
            cwd=tmp_path,
            env={
                "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
                "CODIGO": str(codigo),
                **variables,
            },
            capture_output=True,
            text=True,
        )

    return correr, llamadas


@necesita_make
@pytest.mark.parametrize(
    ("objetivo", "modulo"),
    [("novedades", "radar.publicacion revisar"), ("resumen", "radar.resumen")],
)
def test_lo_que_va_a_la_pagina_de_la_corrida_sale_solo(con_uv_de_mentira, objetivo, modulo):
    """make no puede agregar el comando a lo que imprime, ni callar que falló."""
    correr, llamadas = con_uv_de_mentira
    resultado = correr(objetivo)
    assert (resultado.returncode, resultado.stdout) == (0, "")
    (llamada,) = llamadas.read_text(encoding="utf-8").splitlines()
    assert llamada == f"{'|'.join(_carpetas('data').values())}|run --locked python -m {modulo}"
    assert correr(objetivo, codigo=1).returncode != 0


@necesita_make
def test_la_aprobacion_es_de_una_base_y_no_de_otra(con_uv_de_mentira):
    """Si no, un build que terminó bien dejaría exportar cualquier otra."""
    correr, llamadas = con_uv_de_mentira
    una, otra = "una carpeta/radar.duckdb", "otra/radar.duckdb"
    assert correr("build", RADAR_WAREHOUSE=una).returncode == 0
    for distinta in ({"RADAR_WAREHOUSE": otra}, {}):
        antes = llamadas.read_bytes()
        assert correr("export", **distinta).returncode != 0
        assert llamadas.read_bytes() == antes
    assert correr("export", RADAR_WAREHOUSE=una).returncode == 0
    ultima = llamadas.read_text(encoding="utf-8").splitlines()[-1]
    assert f"|{una}|" in ultima
    assert ultima.endswith("radar.export.parquet")


@necesita_make
def test_los_pasos_usan_las_carpetas_del_entorno(con_uv_de_mentira):
    """Salvo con ANIO: una prueba nunca toca la foto completa."""
    correr, llamadas = con_uv_de_mentira
    propias = {
        "RADAR_RAW": "una carpeta/raw",
        "RADAR_WAREHOUSE": "una carpeta/radar.duckdb",
        "RADAR_EXPORT": "una carpeta/export",
    }
    for anio, esperadas in (({}, propias), ({"ANIO": "2024"}, _carpetas("data/prueba"))):
        assert correr("build", **propias, **anio).returncode == 0
        ultima = llamadas.read_text(encoding="utf-8").splitlines()[-1]
        assert ultima.startswith("|".join(esperadas.values()) + "|run ")


@necesita_make
@pytest.mark.parametrize("rechazado", [False, True], ids=["sin build", "último build fallido"])
@pytest.mark.parametrize(
    ("publica", "publicado"),
    [("export", "export/mart_contratos_mensual.parquet"), ("docs", "docs/index.html")],
    ids=["export", "docs"],
)
def test_no_se_publica_sin_el_ultimo_build_aprobado(
    tmp_path, con_uv_de_mentira, publica, publicado, rechazado
):
    correr, llamadas = con_uv_de_mentira
    if rechazado:
        assert correr("pipeline").returncode == 0
        comandos = _comandos(llamadas.read_text(encoding="utf-8").splitlines())
        assert len(comandos) == len(PASOS)
        assert all(paso in comando for paso, comando in zip(PASOS, comandos, strict=True))
        assert correr("build", codigo=1).returncode != 0
        assert "dbt build" in llamadas.read_text(encoding="utf-8").splitlines()[-1]

    anterior = tmp_path / "data" / publicado
    anterior.parent.mkdir(parents=True, exist_ok=True)
    anterior.write_bytes(b"anterior")
    antes = llamadas.read_bytes()
    resultado = correr(publica)
    assert resultado.returncode != 0
    assert "el último make build no terminó bien o no se ha corrido" in resultado.stderr.lower()
    assert llamadas.read_bytes() == antes
    assert anterior.read_bytes() == b"anterior"


@necesita_make
def test_la_hoja_de_validacion_sale_de_un_build_aprobado(tmp_path, con_uv_de_mentira):
    """Llenarla toma horas: no puede salir de una base que las pruebas rechazaron. Ya escrita, solo
    se lee, y contar no necesita la base.
    """
    correr, llamadas = con_uv_de_mentira
    resultado = correr("validacion")
    assert resultado.returncode != 0
    assert "el último make build no terminó bien" in resultado.stderr
    assert llamadas.read_bytes() == b""

    assert correr("build").returncode == 0
    escrita = correr("validacion")
    assert (escrita.returncode, escrita.stdout) == (0, "")
    carpetas = "|".join(_carpetas("data").values())
    esperada = f"{carpetas}|run --locked python -m radar.validacion --carpeta data/validacion"
    assert llamadas.read_text(encoding="utf-8").splitlines()[-1] == esperada

    (tmp_path / "data" / "validacion").mkdir(parents=True)
    (tmp_path / "data" / "validacion" / "hoja.csv").touch()
    assert correr("build", codigo=1).returncode != 0
    assert correr("validacion").returncode == 0
    assert llamadas.read_text(encoding="utf-8").splitlines()[-1] == esperada


@necesita_make
def test_con_un_anio_no_mira_la_frescura():
    """Los contratos firmados en 2024 son viejos a propósito: avisaría siempre."""
    comandos = _comandos(_plan_de_make("pipeline", "ANIO=2024"))
    assert len(comandos) == 3
    assert not [comando for comando in comandos if "freshness" in comando]


@necesita_make
@pytest.mark.parametrize(("argumentos", "datos"), [((), "data"), (("ANIO=2024",), "data/prueba")])
def test_make_pipeline_crea_la_carpeta_antes_de_abrir_la_base(argumentos, datos):
    plan = _plan_de_make("pipeline", *argumentos)
    primero = next(linea for linea in plan if "dbt " in linea)
    crear = f'mkdir -p "$(dirname "{datos}/warehouse/radar.duckdb")"'
    assert crear in plan[: plan.index(primero)]


@necesita_make
def test_make_con_un_anio_trabaja_en_data_prueba():
    plan = _plan_de_make("pipeline", "ANIO=2024")
    comandos = _comandos(plan)
    assert comandos[0].endswith("--anio 2024")
    assert [_variables(comando) for comando in comandos] == [_carpetas("data/prueba")] * 3


@necesita_make
def test_un_anio_posterior_no_cambia_lo_que_lee_make_build(
    alcance, crear_api, correr_dbt, filas_sinteticas, tmp_path, monkeypatch
):
    """dbt lee la fecha más reciente: en la misma carpeta, el mart quedaría con un solo año."""
    contratos = filas_sinteticas["contratos"]
    contratos[1]["fecha_de_firma"] = "2024-05-02T09:00:00.000"
    monkeypatch.chdir(tmp_path)
    datos = tmp_path / "data"
    raw, warehouse = datos / "raw", datos / "warehouse" / "radar.duckdb"
    monkeypatch.setattr(foto, "RUTA_RAW", raw)
    monkeypatch.setattr(foto, "RUTA_PRUEBA", datos / "prueba" / "raw")
    monkeypatch.setattr(parquet, "RUTA_WAREHOUSE", warehouse)
    monkeypatch.setattr(parquet, "RUTA_EXPORT", datos / "export")

    def _archivos_de_produccion():
        return {
            ruta.relative_to(datos): manifiesto.sha256(ruta)
            for carpeta in (raw, warehouse.parent, datos / "export")
            for ruta in carpeta.rglob("*")
            if ruta.is_file()
        }

    def _anios_del_mart() -> list[tuple[int, int]]:
        assert correr_dbt(raw, warehouse).success
        with duckdb.connect(str(warehouse), read_only=True) as con:
            return con.execute(
                "SELECT year(mes), sum(contratos) FROM main.mart_contratos_mensual "
                "GROUP BY ALL ORDER BY ALL"
            ).fetchall()

    extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    antes = _anios_del_mart()
    assert antes == [(2024, 1), (2025, 2)]
    exportados = exportar(warehouse, datos / "export")
    originales = _archivos_de_produccion()

    # Las opciones de cada comando pueden cambiar la carpeta que indica el entorno.
    extraer, construir, publicar = _comandos(_plan_de_make("pipeline", "ANIO=2025"))
    despues = DIA + timedelta(days=2)
    monkeypatch.setattr(foto, "hoy_en_colombia", lambda: despues)
    monkeypatch.setattr(ClienteSocrata, "desde_entorno", classmethod(lambda cls: crear_api()[0]))
    monkeypatch.setenv("RADAR_RAW", _variables(extraer)["RADAR_RAW"])
    assert foto.main(shlex.split(extraer.split(PASOS[0])[1])) == 0
    prueba = manifiesto.leer(foto.particion(foto.RUTA_PRUEBA, "contratos", despues))
    assert prueba["resultado"]["filas"] == 2

    rutas = _variables(construir)
    assert correr_dbt(rutas["RADAR_RAW"], rutas["RADAR_WAREHOUSE"]).success
    for nombre, valor in _variables(publicar).items():
        monkeypatch.setenv(nombre, valor)
    assert parquet.main(shlex.split(publicar.split(PASOS[-1])[1])) == 0
    assert _archivos_de_produccion() == originales
    for tabla in exportados:
        assert (datos / "prueba" / "export" / tabla.archivo.name).is_file()
    assert _anios_del_mart() == antes


def test_la_frescura_avisa_y_no_detiene(correr_dbt, tmp_path):
    """Avisa a los diez días sin datos nuevos. Una fecha del futuro es un error y no lo tapa."""

    def hace(dias: int) -> str:
        return (datetime.now() - timedelta(days=dias)).isoformat()

    raw = tmp_path / "raw"
    escribir_raw(
        raw,
        {
            "contratos": [
                contrato(1, ultima_actualizacion=hace(9)),
                contrato(2, ultima_actualizacion=hace(300)),
            ],
            "procesos": [
                proceso(1, fecha_de_ultima_publicaci=hace(11)),
                proceso(2, fecha_de_ultima_publicaci=hace(-300)),
            ],
            "adiciones": [adicion(1, 1, fecharegistro=hace(9))],
            "modificaciones": [modificacion(1, 1, fecha_version=hace(11))],
            "proveedores": [proveedor(1, fecha_creacion=hace(9))],
        },
    )
    resultado = correr_dbt(raw, tmp_path / "radar.duckdb", "source", "freshness")
    assert resultado.success
    assert {r.node.name: str(r.status) for r in resultado.result} == {
        "contratos": "pass",
        "procesos": "warn",
        "adiciones": "pass",
        "modificaciones": "warn",
        "proveedores": "pass",
    }


@necesita_make
def test_la_pagina_publica_sale_de_la_misma_base_inventada():
    """Primero el build: sin él, dbt armaría la página con una base vacía."""
    *construir, armar, revisar = _plan_de_make("docs-sintetico")
    assert construir == _plan_de_make("build-sintetico")
    assert "dbt docs generate --static " in armar
    assert revisar.endswith("python -m radar.documentacion --destino data/ci/docs/index.html")
    for comando in (construir[-1], armar, revisar):
        assert "--env-file" not in comando
        assert _variables(comando) == {
            "PYTHON_DOTENV_DISABLED": "1",
            "RADAR_RAW": "data/ci/raw",
            "RADAR_WAREHOUSE": "data/ci/warehouse/radar.duckdb",
            "SAL_SEUDONIMOS": SAL_INVENTADA,
        }


def _trabajo(flujo: str, job: str) -> dict:
    ruta = RAIZ / ".github" / "workflows" / flujo
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))["jobs"][job]


def _trabajo_del_ci() -> dict:
    return _trabajo("ci.yml", "calidad")


def _objetivos_de_make(trabajo: dict) -> list[str]:
    pasos = [paso.get("run", "") for paso in trabajo["steps"]]
    return [paso.split()[1] for paso in pasos if paso.startswith("make ")]


@necesita_make
def test_make_check_corre_lo_mismo_que_el_ci():
    assert _plan_de_make("check") == [
        linea
        for objetivo in _objetivos_de_make(_trabajo_del_ci())
        for linea in _plan_de_make(objetivo)
    ]


@necesita_make
def test_las_pruebas_corren_en_cuatro_procesos():
    """Una tras otra, en GitHub tardan más de nueve de los quince minutos que tiene el CI."""
    (comando,) = _plan_de_make("test")
    assert "pytest -n 4 " in comando


@necesita_make
def test_la_actualizacion_semanal_corre_los_pasos_de_make_pipeline():
    """Van sueltos para que cada secreto llegue solo al que lo usa. El orden es el mismo."""
    objetivos = _objetivos_de_make(_trabajo("actualizacion_semanal.yml", "construir"))
    assert objetivos[-2:] == ["novedades", "resumen"]
    # make pipeline llama a make por cada paso, y esas llamadas también salen en el plan.
    llamada = re.compile(r"\S*make( \w+|\[\d+\]: .*)")
    todo = [linea for linea in _plan_de_make("pipeline") if not llamada.fullmatch(linea)]
    assert todo == [linea for objetivo in objetivos[:-2] for linea in _plan_de_make(objetivo)]


@necesita_make
def test_un_build_que_falla_no_escribe_nada_en_el_registro(tmp_path):
    """El registro es público, y un error de dbt puede traer el valor que no pudo convertir. Corre
    la línea de ``make build``: una opción suya le gana a la variable que pone el flujo."""
    raw = tmp_path / "raw"
    escribir_raw(raw, {tabla: filas for tabla, filas in MUESTRA.items() if tabla != "proveedores"})
    carpetas = f"RADAR_RAW={raw}", f"RADAR_WAREHOUSE={tmp_path / 'radar.duckdb'}"
    (construir,) = _comandos(_plan_de_make("build", "ENV_FILE=", *carpetas))
    aparte = f"--target-path {tmp_path / 'target'} --log-path {tmp_path / 'logs'}"
    variables = {
        "SAL_SEUDONIMOS": SAL_INVENTADA,
        "PYTHON_DOTENV_DISABLED": "1",
        **_trabajo("actualizacion_semanal.yml", "construir")["env"],
    }
    resultado = subprocess.run(
        f"{construir} --select stg_secop__proveedores {aparte}",
        shell=True,
        cwd=RAIZ,
        env=os.environ | variables,
        capture_output=True,
        text=True,
    )
    assert (resultado.returncode, resultado.stdout + resultado.stderr) == (1, "")


def test_ningun_paso_del_ci_se_salta_ni_falla_en_silencio():
    """Con ``if`` o ``continue-on-error``, el check quedaría en verde sin haber revisado nada."""
    trabajo = _trabajo_del_ci()
    for parte in (trabajo, *trabajo["steps"]):
        assert not {"if", "continue-on-error"} & parte.keys(), parte["name"]


@necesita_make
def test_el_ci_corre_dbt_build():
    """La foto real no se versiona: en el CI, dbt corre sobre la muestra inventada."""
    trabajo = _trabajo_del_ci()
    # Con este nombre lo exige la protección de main: si cambia, ningún PR se puede fusionar.
    assert trabajo["name"] == "Hooks y pruebas"
    assert "make build-sintetico" in [paso.get("run") for paso in trabajo["steps"]]

    escribir, construir = (
        linea
        for linea in _plan_de_make("build-sintetico")
        if "muestra_sintetica.py" in linea or "dbt build" in linea
    )
    assert escribir.endswith("tests/muestra_sintetica.py data/ci/raw")
    variables = _variables(construir)
    assert variables["RADAR_RAW"] == "data/ci/raw"
    assert variables["RADAR_WAREHOUSE"] == "data/ci/warehouse/radar.duckdb"
