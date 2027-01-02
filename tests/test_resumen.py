"""La página de la corrida: qué falló y qué hacer, sin mostrar un solo dato (radar.resumen)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import contrato, escribir_raw, proceso
from radar import resumen as modulo
from radar.alcance import cargar_alcance
from radar.resumen import AYUDAS, resumen

SIN_BASE = Path("no-existe.duckdb")


def _resultado(tipo: str, nombre: str, estado: str, filas: int | None = None, mensaje: str = ""):
    """Un nodo, como lo escribe dbt en ``run_results.json``."""
    return {
        "unique_id": f"{tipo}.radar.{nombre}",
        "status": estado,
        "failures": filas,
        "message": mensaje,
    }


def _corrida(target: Path, *resultados: dict, orden: str = "build") -> Path:
    corrida = {"args": {"which": orden}, "results": resultados}
    (target / "run_results.json").write_text(json.dumps(corrida), encoding="utf-8")
    return target


def _filas(texto: str, columna: str) -> dict[str, list[str]]:
    """La tabla cuyo encabezado empieza por ``columna``: primera celda → las demás."""
    _, tabla = texto.split(f"| {columna} |", 1)
    lineas = tabla.split("\n\n", 1)[0].splitlines()[2:]
    celdas = ([celda.strip() for celda in linea.strip("|").split("|")] for linea in lineas)
    return {primera: demas for primera, *demas in celdas}


# --- Qué detuvo la corrida ---------------------------------------------------------------------


def test_dice_que_prueba_detuvo_el_build_y_que_hacer(correr_dbt, tmp_path):
    """Un build de verdad: la fuente trae una modalidad que el proyecto no conoce."""
    escribir_raw(
        tmp_path / "raw",
        {"contratos": [contrato(1), contrato(2, modalidad_de_contratacion="Trueque ficticio")]},
    )
    assert not correr_dbt(tmp_path / "raw", tmp_path / "radar.duckdb").success
    texto = resumen(correr_dbt.artefactos / "target", tmp_path / "radar.duckdb")
    assert "El build se detuvo: no se publica nada" in texto
    detuvo = _filas(texto, "Qué lo detuvo")
    assert list(detuvo) == ["`mart_modalidad_conocida`"]
    filas, que_hacer = detuvo["`mart_modalidad_conocida`"]
    assert filas == "1"
    assert "mapa_modalidades.csv" in que_hacer
    assert "`contratos_modalidad_conocida`" in _filas(texto, "Prueba")  # la que solo avisa
    assert "Trueque" not in texto


def test_una_modalidad_nueva_solo_en_un_proceso_tambien_detiene_y_dice_que_hacer(
    correr_dbt, tmp_path
):
    """El contrato trae una que se conoce, y el mart mensual no lo nota. Sin detenerse, el proceso
    desaparecería de los indicadores con un aviso."""
    escribir_raw(
        tmp_path / "raw",
        {
            "contratos": [contrato(1, modalidad_de_contratacion="Mínima cuantía")],
            "procesos": [proceso(1, modalidad_de_contratacion="Trueque ficticio")],
        },
    )
    assert not correr_dbt(tmp_path / "raw", tmp_path / "radar.duckdb").success
    texto = resumen(correr_dbt.artefactos / "target", tmp_path / "radar.duckdb")
    detuvo = _filas(texto, "Qué lo detuvo")
    assert list(detuvo) == ["`ind_proceso_esta_completo`"]
    filas, que_hacer = detuvo["`ind_proceso_esta_completo`"]
    assert filas == "1"
    assert "mapa_modalidades.csv" in que_hacer
    assert "`procesos_modalidad_conocida`" in _filas(texto, "Prueba")
    assert "Trueque" not in texto


def test_un_error_de_dbt_no_muestra_el_dato(tmp_path):
    """El mensaje es el que da dbt de verdad cuando un valor no convierte."""
    mensaje = (
        "Runtime Error in model stg_secop__contratos (models/staging/stg_secop__contratos.sql)\n"
        "  Conversion Error: Could not convert string 'Persona Ficticia Uno' to INT32 when casting"
        " from source column proveedor_adjudicado"
    )
    target = _corrida(tmp_path, _resultado("model", "stg_secop__contratos", "error", None, mensaje))
    texto = resumen(target, SIN_BASE)
    assert "`stg_secop__contratos` (Conversion Error)" in _filas(texto, "Qué lo detuvo")
    assert "Persona" not in texto and "proveedor_adjudicado" not in texto


@pytest.mark.parametrize("mensaje", ["Persona Ficticia Error: algo", "", None])
def test_solo_nombra_un_error_que_conoce(tmp_path, mensaje):
    target = _corrida(tmp_path, _resultado("model", "dim_fecha", "error", None, mensaje))
    assert "`dim_fecha` (error)" in _filas(resumen(target, SIN_BASE), "Qué lo detuvo")


def test_cada_ayuda_es_de_una_prueba_que_existe(build_sintetico):
    """Si una prueba cambia de nombre, su ayuda dejaría de salir sin que nadie lo note."""
    for comienzo in AYUDAS:
        assert [nombre for nombre in build_sintetico.estados if nombre.startswith(comienzo)]


def test_las_ayudas_nombran_archivos_y_comandos_que_existen():
    raiz = Path(__file__).resolve().parents[1]
    citas = {parte for ayuda in AYUDAS.values() for parte in ayuda.split("`")[1::2]}
    comandos = {cita for cita in citas if cita.startswith("make ")}
    rutas = citas - comandos
    assert len(rutas) >= 4
    assert [ruta for ruta in rutas if not (raiz / ruta).is_file()] == []
    makefile = (raiz / "Makefile").read_text(encoding="utf-8")
    hay = {f"make {nombre}" for nombre in re.findall(r"^([a-z-]+):", makefile, re.MULTILINE)}
    assert comandos and comandos <= hay


def test_una_prueba_sin_ayuda_dice_donde_ver_las_filas(tmp_path):
    target = _corrida(tmp_path, _resultado("test", "foto_de_una_sola_fecha", "fail", 1234))
    detuvo = _filas(resumen(target, SIN_BASE), "Qué lo detuvo")
    filas, que_hacer = detuvo["`foto_de_una_sola_fecha`"]
    assert filas == "1.234"
    assert "make pipeline" in que_hacer


def test_cuenta_lo_que_paso(tmp_path):
    target = _corrida(
        tmp_path,
        _resultado("model", "dim_fecha", "success"),
        _resultado("test", "una", "pass", 0),
        _resultado("test", "dos", "pass", 0),
        _resultado("test", "tres.0a1b2c3d4e", "warn", 7),
        _resultado("test", "cuatro", "fail", 1),
        _resultado("test", "cinco", "error"),
        _resultado("test", "seis", "skipped"),
        _resultado("model", "fct_contratos", "skipped"),
    )
    texto = resumen(target, SIN_BASE)
    assert "2 pasaron, 1 avisó, 2 detuvieron el build y 1 no alcanzó a correr" in texto
    assert _filas(texto, "Prueba") == {"`tres`": ["7"]}


def test_el_aviso_que_pide_hacer_algo_queda_a_la_vista(tmp_path):
    """Plegado entre los demás, nadie vería que falta un mes del IPC."""
    target = _corrida(
        tmp_path,
        _resultado("test", "ipc_al_dia", "warn", 1),
        _resultado("test", "otra", "warn", 2),
    )
    a_la_vista, plegado = resumen(target, SIN_BASE).split("<details>", 1)
    filas, que_hacer = _filas(a_la_vista, "Avisó")["`ipc_al_dia`"]
    assert filas == "1"
    assert "`transform/seeds/ipc.csv`" in que_hacer
    assert _filas(plegado, "Prueba") == {"`otra`": ["2"]}


def test_un_build_bueno_no_dice_que_hacer(tmp_path):
    target = _corrida(tmp_path, _resultado("test", "una", "pass", 0))
    texto = resumen(target, SIN_BASE)
    assert "El build terminó bien" in texto
    assert "detuvo:" not in texto and "Qué hacer" not in texto


def test_si_fallo_despues_del_build_no_dice_que_todo_salio_bien(tmp_path):
    """Exportar y comparar también detienen la corrida, y dbt no se entera."""
    target = _corrida(tmp_path, _resultado("test", "una", "pass", 0))
    texto = resumen(target, SIN_BASE, fallo=True)
    assert "la corrida falló después: no se publica nada" in texto
    assert "1 pasó" in texto
    assert "terminó bien" not in texto


def test_si_fallo_el_build_dice_eso_y_no_que_fallo_despues(tmp_path):
    target = _corrida(tmp_path, _resultado("test", "una", "fail", 3))
    texto = resumen(target, SIN_BASE, fallo=True)
    assert "El build se detuvo: no se publica nada" in texto
    assert "falló después" not in texto


@pytest.mark.parametrize("orden", [None, "freshness"])
def test_sin_build_lo_dice(tmp_path, orden):
    """La extracción falló y dbt no llegó a correr, o solo alcanzó a mirar la frescura."""
    if orden:
        _corrida(tmp_path, orden=orden)
    assert "dbt no llegó a correr: no se publica nada" in resumen(tmp_path, SIN_BASE)


# --- La frescura y la calidad ------------------------------------------------------------------


def test_la_frescura_de_cada_fuente(build_sintetico, correr_dbt, tmp_path):
    """Con lo que escribe dbt de verdad."""
    base = shutil.copy2(build_sintetico.warehouse, tmp_path)
    assert correr_dbt(build_sintetico.raw, base, "source", "freshness").success
    fuentes = _filas(resumen(correr_dbt.artefactos / "target", SIN_BASE), "Fuente")
    assert set(fuentes) == set(cargar_alcance().datasets)
    assert fuentes["contratos"][0] == "2026-12-20"


def _fuente(tabla: str, dias: int, estado: str) -> dict:
    """Una fuente, como la escribe dbt en ``sources.json``."""
    return {
        "unique_id": f"source.radar.secop.{tabla}",
        "status": estado,
        "max_loaded_at": "2026-12-10T17:00:21.859000+00:00",
        "max_loaded_at_time_ago_in_s": dias * 86_400 + 5_000.5,
    }


def _con_fuentes(target: Path, *fuentes: dict) -> Path:
    (target / "sources.json").write_text(json.dumps({"results": fuentes}), encoding="utf-8")
    return target


def test_si_las_fuentes_estan_al_dia_solo_sale_la_tabla(tmp_path):
    texto = resumen(_con_fuentes(tmp_path, _fuente("contratos", 1, "pass")), SIN_BASE)
    assert "Sin datos nuevos" not in texto
    assert _filas(texto, "Fuente") == {"contratos": ["2026-12-10", "1"]}


def test_una_fuente_atrasada_se_ve_sin_abrir_nada(tmp_path):
    sin_leer = {
        "unique_id": "source.radar.secop.procesos",
        "status": "runtime error",
        "error": "Conversion Error: Could not convert string 'Persona Ficticia Uno'",
    }
    fuentes = _fuente("contratos", 1, "pass"), _fuente("adiciones", 12, "warn"), sin_leer
    texto = resumen(_con_fuentes(tmp_path, *fuentes), SIN_BASE)
    antes, plegado = texto.split("<details>", 1)
    assert (
        "Sin datos nuevos en más de diez días, o sin poder mirarlos: adiciones, procesos" in antes
    )
    assert _filas(plegado, "Fuente") == {
        "contratos": ["2026-12-10", "1"],
        "adiciones": ["2026-12-10", "12"],
        "procesos": ["—", "—"],
    }
    assert "Persona" not in texto


def test_trae_la_tabla_de_calidad_plegada(build_sintetico, tmp_path):
    texto = resumen(tmp_path, build_sintetico.warehouse)
    _, plegado = texto.split("<details>", 1)
    assert _filas(plegado, "Regla")["Q01"][-1] == "1 %"


def test_una_regla_a_medias_no_tapa_la_prueba_que_fallo(tmp_path):
    """Si falta en el seed, su fila queda sin textos y dbt detiene el build. Hay que poder verlo."""
    base = tmp_path / "radar.duckdb"
    with duckdb.connect(str(base)) as con:
        con.execute(
            "CREATE TABLE dq_resultados (regla VARCHAR, tabla VARCHAR, problema VARCHAR, "
            "tratamiento VARCHAR, registros BIGINT, total BIGINT, porcentaje DECIMAL(5, 2), "
            "tope_porcentaje DECIMAL(5, 2), fecha_extraccion DATE)"
        )
        con.execute(
            "INSERT INTO dq_resultados VALUES "
            "('N17', 'fct_contratos', 'a', 'b', NULL, NULL, 0, 1.5, '2026-12-28'), "
            "('N18', NULL, NULL, NULL, 7, 1000, 0.7, NULL, '2026-12-28')"
        )
    fallo = _resultado("test", "not_null_dq_resultados_tabla.0a1b2c3d4e", "fail", 1)
    texto = resumen(_corrida(tmp_path, fallo), base)
    assert list(_filas(texto, "Qué lo detuvo")) == ["`not_null_dq_resultados_tabla`"]
    assert _filas(texto, "Regla") == {
        "N17": ["fct_contratos", "a", "b", "—", "—", "0,00", "1,5 %"],
        "N18": ["—", "—", "—", "7", "1.000", "0,70", "—"],
    }


def test_imprime_el_resumen_y_termina_bien(monkeypatch, tmp_path, capsys):
    """Aunque el build haya fallado: el paso que falla es el build, no este."""
    monkeypatch.setattr(modulo, "TARGET", tmp_path)
    monkeypatch.setenv("RADAR_WAREHOUSE", str(SIN_BASE))
    assert modulo.main() == 0
    assert "dbt no llegó a correr" in capsys.readouterr().out


@pytest.mark.parametrize(("estado", "dice"), [("failure", True), ("success", False), (None, False)])
def test_el_flujo_le_dice_si_algo_fallo(estado, dice, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(modulo, "TARGET", _corrida(tmp_path, _resultado("test", "una", "pass", 0)))
    monkeypatch.setenv("RADAR_WAREHOUSE", str(SIN_BASE))
    if estado is None:
        monkeypatch.delenv("ESTADO_DEL_JOB", raising=False)
    else:
        monkeypatch.setenv("ESTADO_DEL_JOB", estado)
    assert modulo.main() == 0
    assert ("falló después" in capsys.readouterr().out) is dice
