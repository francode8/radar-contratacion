"""El manifiesto dice qué se bajó, de qué versión de la fuente y con qué código."""

import hashlib
import json
import re
import subprocess
from datetime import date, datetime

import pytest

from radar import __version__
from radar.extract import manifiesto
from radar.extract.foto import extraer_foto, particion

DIA = date(2026, 12, 22)


@pytest.fixture
def raw(alcance, crear_api, tmp_path):
    """La carpeta con la foto completa de las filas sintéticas."""
    carpeta = tmp_path / "raw"
    extraer_foto(crear_api(token="tok-secreto-xyz")[0], alcance, carpeta, fecha_extraccion=DIA)
    return carpeta


def test_describe_la_descarga(alcance, raw):
    carpeta = particion(raw, "contratos", DIA)
    datos = manifiesto.leer(carpeta)
    archivo = carpeta / "contratos.parquet"
    contratos = alcance.datasets["contratos"]

    assert (datos["dataset"], datos["id"]) == ("contratos", "jbjy-vk9h")
    assert (datos["fecha_extraccion"], datos["foto_completa"]) == ("2026-12-22", True)
    assert datos["alcance"] == {
        "departamentos": ["Atlántico"],
        "anios": [2015, 2026],
        "tam_lote": 300,
    }

    resultado = datos["resultado"]
    unidades = resultado.pop("unidades")
    assert resultado == {
        "archivo": "contratos.parquet",
        "filas": 3,
        "bytes": archivo.stat().st_size,
        "sha256": hashlib.sha256(archivo.read_bytes()).hexdigest(),
        "columnas": contratos.tipos,
    }
    assert len(unidades) == 13
    assert {nombre: filas for nombre, filas in unidades.items() if filas} == {"Atlántico 2025": 3}

    assert datos["fuente"] == {"version": "Mon, 21 Dec 2026 08:41:11 GMT", "columnas": 42}

    corrida = datos["corrida"]
    assert datetime.fromisoformat(corrida["inicio"]) <= datetime.fromisoformat(corrida["fin"])
    assert corrida["segundos"] >= 0
    assert (corrida["peticiones"], corrida["paginas"], corrida["reintentos"]) == (27, 13, 0)
    assert corrida["con_token"] is True
    assert set(corrida["codigo"]) == {"radar", "commit", "cambios_sin_commit"}
    assert set(corrida) == {
        *("inicio", "fin", "segundos", "peticiones", "paginas", "reintentos"),
        *("con_token", "codigo"),
    }


def test_las_tablas_dependientes_dicen_cuantos_lotes(raw):
    datos = {
        clave: manifiesto.leer(particion(raw, clave, DIA))["resultado"]["unidades"]
        for clave in ("procesos", "adiciones", "modificaciones", "proveedores")
    }
    assert datos == {"procesos": 1, "adiciones": 1, "modificaciones": 1, "proveedores": 1}


def test_no_lleva_rutas_ids_documentos_ni_el_token(filas_sinteticas, raw, tmp_path):
    documentos = {f.get("documento_proveedor") for f in filas_sinteticas["contratos"]} - {None}
    assert documentos
    prohibidos = {str(tmp_path), "CO1.", "tok-secreto-xyz", "VALOR-DE-EJEMPLO", *documentos}
    manifiestos = list(raw.rglob(manifiesto.ARCHIVO))
    assert len(manifiestos) == 5
    for ruta in manifiestos:
        texto = ruta.read_text(encoding="utf-8")
        assert not [prohibido for prohibido in prohibidos if prohibido in texto]


def test_leer_una_carpeta_sin_manifiesto(tmp_path):
    assert manifiesto.leer(tmp_path) is None
    assert manifiesto.leer(tmp_path / "no existe") is None


def _git(carpeta, *argumentos):
    identidad = ["-c", "user.name=Prueba", "-c", "user.email=prueba@example.invalid"]
    subprocess.run(
        ["git", *identidad, "-c", "commit.gpgsign=false", *argumentos],
        cwd=carpeta,
        check=True,
        capture_output=True,
    )


def test_version_del_codigo_con_git(tmp_path):
    (tmp_path / "codigo.py").write_text("x = 1\n", encoding="utf-8")
    _git(tmp_path, "init", "--quiet")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "--quiet", "--no-verify", "-m", "prueba")
    limpio = manifiesto.version_del_codigo(tmp_path)
    assert limpio["radar"] == __version__
    assert re.fullmatch(r"[0-9a-f]{40}", limpio["commit"])
    assert limpio["cambios_sin_commit"] is False
    (tmp_path / "codigo.py").write_text("x = 2\n", encoding="utf-8")
    assert manifiesto.version_del_codigo(tmp_path) == {**limpio, "cambios_sin_commit": True}


@pytest.mark.parametrize("caso", ["carpeta sin repositorio", "git no instalado"])
def test_version_del_codigo_sin_git(monkeypatch, tmp_path, caso):
    if caso == "git no instalado":
        monkeypatch.setenv("PATH", str(tmp_path))
    datos = manifiesto.version_del_codigo(tmp_path)
    assert datos == {"radar": __version__, "commit": None, "cambios_sin_commit": None}
    json.dumps(datos)
