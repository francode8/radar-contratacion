"""Generador del seed ``unspsc``: los nombres salen de SECOP I, una consulta por clase."""

import csv
from pathlib import Path

import duckdb
import httpx
import pytest

from conftest import ApiFalsa
from muestra_sintetica import contrato, escribir_raw
from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata
from radar.semillas import unspsc

SERVICIOS = {
    "id_clase": "801116",
    "nombre_clase": "Servicios de personal temporal",
    "id_familia": "8011",
    "nombre_familia": "Servicios de recursos humanos",
    "id_grupo": "F",
    "nombre_grupo": "[F] Servicios",
}
OBRA = {
    "id_clase": "721411",
    "nombre_clase": "Servicios de construcción de autopistas  y carreteras",
    "id_familia": "7214",
    "nombre_familia": "Servicios de construcción pesada",
    "id_grupo": "F",
    "nombre_grupo": "[F] Servicios",
}


@pytest.fixture
def archivo(tmp_path) -> Path:
    return tmp_path / "unspsc.csv"


def _api(filas: list[dict[str, str]]) -> tuple[ClienteSocrata, ApiFalsa]:
    api = ApiFalsa({unspsc.DATASET: filas})
    transporte = httpx.MockTransport(api)
    return ClienteSocrata(transporte=transporte, dormir=api.esperas.append), api


def _leer(archivo: Path) -> list[dict[str, str]]:
    with archivo.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _clases_pedidas(api: ApiFalsa) -> list[str]:
    return [peticion.url.params["$where"] for peticion in api.peticiones]


def test_pide_solo_las_clases_que_faltan(archivo):
    cliente, _ = _api([SERVICIOS, OBRA])
    assert unspsc.completar(cliente, ["801116"], archivo) == 1

    cliente, api = _api([SERVICIOS, OBRA])
    assert unspsc.completar(cliente, ["801116", "721411", "721411"], archivo) == 1
    assert _clases_pedidas(api) == ["(id_clase = '721411') AND (nombre_clase IS NOT NULL)"]
    assert [peticion.url.params["$limit"] for peticion in api.peticiones] == ["1"]
    assert [fila["clase"] for fila in _leer(archivo)] == ["721411", "801116"]


def test_pide_una_fila_con_nombre_antes_de_limitar_a_una(archivo):
    cliente, _ = _api([{**OBRA, "nombre_clase": ""}, OBRA])
    assert unspsc.completar(cliente, ["721411"], archivo) == 1
    assert [fila["clase"] for fila in _leer(archivo)] == ["721411"]


def test_quita_la_letra_del_nombre_del_grupo(archivo):
    cliente, _ = _api([OBRA])
    unspsc.completar(cliente, ["721411"], archivo)
    assert _leer(archivo) == [
        {
            "clase": "721411",
            "nombre_clase": "Servicios de construcción de autopistas y carreteras",
            "familia": "7214",
            "nombre_familia": "Servicios de construcción pesada",
            "grupo": "F",
            "nombre_grupo": "Servicios",
        }
    ]


@pytest.mark.parametrize(
    "filas",
    [[SERVICIOS], [SERVICIOS, {**OBRA, "nombre_clase": " "}]],
    ids=["no aparece en SECOP I", "aparece sin nombre"],
)
def test_una_clase_sin_nombre_no_se_inventa(archivo, filas, caplog):
    cliente, _ = _api(filas)
    assert unspsc.completar(cliente, ["801116", "721411"], archivo) == 1
    assert [fila["clase"] for fila in _leer(archivo)] == ["801116"]
    assert "721411" in caplog.text


@pytest.mark.parametrize(
    ("original", "cambio"),
    [
        ('"721411"', '"721412"'),
        ('"7214"', '"7215"'),
        (OBRA["nombre_familia"], " "),
        ('"F"', '""'),
        (OBRA["nombre_grupo"], "[F]"),
        (',"[F] Servicios"', ""),
    ],
)
def test_vuelve_a_pedir_la_clase_si_la_respuesta_no_sirve(archivo, caplog, original, cambio):
    cliente, api = _api([OBRA])
    # La respuesta puede traer otra clase aunque la consulta pida la correcta.
    api.alterar_csv[unspsc.DATASET] = lambda texto: texto.replace(original, cambio)
    assert unspsc.completar(cliente, ["721411"], archivo) == 0
    assert not archivo.exists()
    assert "721411" in caplog.text

    cliente, _ = _api([OBRA])
    assert unspsc.completar(cliente, ["721411"], archivo) == 1
    assert [fila["clase"] for fila in _leer(archivo)] == ["721411"]


def test_si_la_api_falla_guarda_lo_que_ya_trajo(archivo):
    """Son unas mil consultas: al repetir, pide solo las que faltan."""
    cliente, api = _api([SERVICIOS, OBRA])
    cliente_que_falla = _FallaDesde(cliente, "801116")
    with pytest.raises(ErrorDeSocrata):
        unspsc.completar(cliente_que_falla, ["721411", "801116"], archivo)
    assert [fila["clase"] for fila in _leer(archivo)] == ["721411"]
    assert unspsc.completar(cliente, ["721411", "801116"], archivo) == 1
    assert _clases_pedidas(api) == [
        "(id_clase = '721411') AND (nombre_clase IS NOT NULL)",
        "(id_clase = '801116') AND (nombre_clase IS NOT NULL)",
    ]


def test_sin_nada_nuevo_no_escribe(archivo):
    cliente, _ = _api([SERVICIOS])
    with pytest.raises(ErrorDeSocrata):
        unspsc.completar(_FallaDesde(cliente, "801116"), ["801116"], archivo)
    assert list(archivo.parent.iterdir()) == []


def test_las_clases_son_las_mismas_del_staging(build_sintetico, tmp_path):
    with duckdb.connect(str(build_sintetico.warehouse), read_only=True) as con:
        filas = con.execute(
            "SELECT DISTINCT clase_unspsc FROM main.stg_secop__contratos "
            "WHERE clase_unspsc IS NOT NULL ORDER BY clase_unspsc"
        ).fetchall()
    esperadas = ["721411", "801116", "999999"]
    assert [clase for (clase,) in filas] == esperadas
    assert unspsc.clases_de_los_contratos(build_sintetico.raw) == esperadas

    # Por separado, porque el código largo acabaría en la misma clase que el válido.
    for codigo, clases in [
        ("V1.980111600", []),
        ("V1.80111600\xa0", ["801116"]),
        ("72141100", []),
        ("V1X72141100", []),
    ]:
        fila = contrato(1, codigo_de_categoria_principal=codigo)
        escribir_raw(tmp_path, {"contratos": [fila]})
        assert unspsc.clases_de_los_contratos(tmp_path) == clases


def test_las_clases_salen_de_la_foto_mas_reciente(tmp_path):
    viejo = contrato(1, codigo_de_categoria_principal="V1.10101500")
    nuevos = [contrato(1), contrato(2), contrato(3, codigo_de_categoria_principal="UNSPECIFIED")]
    escribir_raw(tmp_path, {"contratos": [viejo]}, "2026-12-14")
    escribir_raw(tmp_path, {"contratos": nuevos}, "2026-12-21")
    assert unspsc.clases_de_los_contratos(tmp_path) == ["801116"]


def test_sin_foto_dice_que_hacer(tmp_path, capsys):
    assert unspsc.main(["--raw", str(tmp_path), "--archivo", str(tmp_path / "unspsc.csv")]) == 1
    assert "make extract" in capsys.readouterr().err


class _FallaDesde:
    """El mismo cliente, pero la API deja de responder al llegar a una clase."""

    def __init__(self, cliente: ClienteSocrata, clase: str) -> None:
        self._cliente = cliente
        self._clase = clase

    def csv(self, dataset_id: str, parametros: dict[str, str]) -> str:
        if self._clase in parametros["$where"]:
            raise ErrorDeSocrata("la API no respondió")
        return self._cliente.csv(dataset_id, parametros)
