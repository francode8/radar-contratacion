"""Pruebas del alcance del radar (config/alcance.yml)."""

import re
import unicodedata
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from radar.alcance import ErrorDeAlcance, cargar_alcance

REGION_CARIBE = [
    "Atlántico",
    "Bolívar",
    "Cesar",
    "Córdoba",
    "La Guajira",
    "Magdalena",
    "Sucre",
    "San Andrés, Providencia y Santa Catalina",
]


def alcance_valido() -> dict:
    """Un alcance mínimo válido que cada prueba modifica para romper una sola cosa."""
    return {
        "departamentos": ["Atlántico"],
        "region_caribe": list(REGION_CARIBE),
        "anio_desde": 2015,
        "anio_tendencias_desde": 2021,
        "datasets": {
            "contratos": {
                "id": "jbjy-vk9h",
                "nombre": "SECOP II - Contratos Electrónicos",
                "filtro_departamento": "departamento",
            },
            "procesos": {
                "id": "p6dx-8zbt",
                "nombre": "SECOP II - Procesos de Contratación",
                "filtro_departamento": "departamento_entidad",
            },
            "adiciones": {"id": "cb9c-h8sn", "nombre": "SECOP II - Adiciones"},
            "modificaciones": {
                "id": "u8cx-r425",
                "nombre": "SECOP II - Modificaciones a contratos",
            },
            "proveedores": {"id": "qmzu-gj57", "nombre": "SECOP II - Proveedores Registrados"},
        },
    }


@pytest.fixture
def escribir_alcance(tmp_path: Path) -> Callable[[dict], Path]:
    """Vuelca un diccionario como YAML en un archivo temporal y devuelve su ruta."""

    def _escribir(datos: dict) -> Path:
        ruta = tmp_path / "alcance.yml"
        ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
        return ruta

    return _escribir


def test_alcance_del_repositorio_es_valido():
    a = cargar_alcance()
    assert a.departamentos == ("Atlántico",)
    assert a.region_caribe == tuple(REGION_CARIBE)
    assert (a.anio_desde, a.anio_tendencias_desde) == (2015, 2021)
    assert {k: d.id for k, d in a.datasets.items()} == {
        "contratos": "jbjy-vk9h",
        "procesos": "p6dx-8zbt",
        "adiciones": "cb9c-h8sn",
        "modificaciones": "u8cx-r425",
        "proveedores": "qmzu-gj57",
    }
    assert a.datasets["contratos"].filtro_departamento == "departamento"
    assert a.datasets["procesos"].filtro_departamento == "departamento_entidad"
    assert a.datasets["adiciones"].filtro_departamento is None


def test_alcance_minimo_valido_carga(escribir_alcance):
    a = cargar_alcance(escribir_alcance(alcance_valido()))
    assert a.departamentos == ("Atlántico",)
    assert a.datasets["procesos"].clave == "procesos"


@pytest.mark.parametrize("escrito", ["Atlantico", "ATLÁNTICO", "atlántico"])
def test_departamento_sin_tilde_falla(escribir_alcance, escrito):
    datos = alcance_valido()
    datos["departamentos"] = [escrito]
    with pytest.raises(ErrorDeAlcance, match=re.escape(escrito)):
        cargar_alcance(escribir_alcance(datos))


def test_departamento_en_nfd_se_normaliza(escribir_alcance):
    datos = alcance_valido()
    datos["departamentos"] = [unicodedata.normalize("NFD", "Atlántico")]
    a = cargar_alcance(escribir_alcance(datos))
    assert a.departamentos == (unicodedata.normalize("NFC", "Atlántico"),)
    assert unicodedata.is_normalized("NFC", a.departamentos[0])


def test_departamento_con_espacios_se_recorta(escribir_alcance):
    datos = alcance_valido()
    datos["departamentos"] = ["  Atlántico "]
    assert cargar_alcance(escribir_alcance(datos)).departamentos == ("Atlántico",)


def test_departamento_duplicado_falla(escribir_alcance):
    datos = alcance_valido()
    datos["departamentos"] = ["Atlántico", "Atlántico"]
    with pytest.raises(ErrorDeAlcance, match=r"duplicado.*Atlántico"):
        cargar_alcance(escribir_alcance(datos))


def test_id_de_dataset_invalido_falla(escribir_alcance):
    datos = alcance_valido()
    datos["datasets"]["contratos"]["id"] = "jbjy-vk9"
    with pytest.raises(ErrorDeAlcance, match="jbjy-vk9"):
        cargar_alcance(escribir_alcance(datos))


def test_falta_dataset_obligatorio_falla(escribir_alcance):
    datos = alcance_valido()
    del datos["datasets"]["procesos"]
    with pytest.raises(ErrorDeAlcance, match="procesos"):
        cargar_alcance(escribir_alcance(datos))


def test_clave_obligatoria_faltante_falla(escribir_alcance):
    datos = alcance_valido()
    del datos["datasets"]
    with pytest.raises(ErrorDeAlcance, match="datasets"):
        cargar_alcance(escribir_alcance(datos))


def test_anios_inconsistentes_falla(escribir_alcance):
    datos = alcance_valido()
    datos["anio_desde"] = 2022
    with pytest.raises(ErrorDeAlcance, match="2022"):
        cargar_alcance(escribir_alcance(datos))


def test_yaml_vacio_falla(tmp_path):
    ruta = tmp_path / "alcance.yml"
    ruta.write_text("", encoding="utf-8")
    with pytest.raises(ErrorDeAlcance, match="vacío"):
        cargar_alcance(ruta)


def test_archivo_inexistente_falla(tmp_path):
    with pytest.raises(ErrorDeAlcance, match="no existe"):
        cargar_alcance(tmp_path / "no_existe.yml")
