"""Pruebas del alcance del radar (config/alcance.yml)."""

import os
import re
import unicodedata
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from radar.alcance import PATRONES_SENSIBLES, ErrorDeAlcance, cargar_alcance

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
                "columnas": {
                    "id_contrato": "text",
                    "departamento": "text",
                    "valor_del_contrato": "number",
                },
            },
            "procesos": {
                "id": "p6dx-8zbt",
                "nombre": "SECOP II - Procesos de Contratación",
                "filtro_departamento": "departamento_entidad",
                "columnas": {"id_del_proceso": "text", "id_del_portafolio": "text"},
            },
            "adiciones": {
                "id": "cb9c-h8sn",
                "nombre": "SECOP II - Adiciones",
                "columnas": {"identificador": "text", "id_contrato": "text"},
            },
            "modificaciones": {
                "id": "u8cx-r425",
                "nombre": "SECOP II - Modificaciones a contratos",
                "columnas": {"identificador": "text", "id_contrato": "text"},
            },
            "proveedores": {
                "id": "qmzu-gj57",
                "nombre": "SECOP II - Proveedores Registrados",
                "columnas": {"codigo": "text"},
            },
        },
    }


@pytest.fixture
def escribir_alcance(tmp_path: Path) -> Callable[[dict], Path]:
    """Vuelca un diccionario como YAML en un archivo temporal y devuelve su ruta."""

    def _escribir(datos: dict) -> Path:
        ruta = tmp_path / "alcance.yml"
        # sort_keys=False: el orden de las columnas es el del $select y el del Parquet.
        contenido = yaml.safe_dump(datos, allow_unicode=True, sort_keys=False)
        ruta.write_text(contenido, encoding="utf-8")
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
    assert "id_contrato" in a.datasets["contratos"].columnas
    todas = [c for d in a.datasets.values() for c in d.columnas]
    assert not [c for c in todas if any(p in c for p in PATRONES_SENSIBLES)]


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


def test_id_de_dataset_repetido_falla(escribir_alcance):
    datos = alcance_valido()
    id_repetido = datos["datasets"]["contratos"]["id"]
    datos["datasets"]["procesos"]["id"] = id_repetido
    with pytest.raises(ErrorDeAlcance) as error:
        cargar_alcance(escribir_alcance(datos))
    assert all(texto in str(error.value) for texto in (id_repetido, "contratos", "procesos"))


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


def _escribir_yaml_literal(tmp_path: Path, original: str, reemplazo: str) -> Path:
    """Sustituye un fragmento del alcance válido sin que PyYAML entrecomille el reemplazo."""
    contenido = yaml.safe_dump(alcance_valido(), allow_unicode=True)
    assert contenido.count(original) == 1
    ruta = tmp_path / "alcance.yml"
    ruta.write_text(contenido.replace(original, reemplazo), encoding="utf-8")
    return ruta


@pytest.mark.parametrize("escrito", ["Atlantico", "ATLÁNTICO", "atlántico"])
def test_region_caribe_fuera_del_catalogo_falla(escribir_alcance, escrito):
    datos = alcance_valido()
    datos["departamentos"] = [escrito]
    datos["region_caribe"] = [escrito]
    with pytest.raises(ErrorDeAlcance, match=re.escape(escrito)) as error:
        cargar_alcance(escribir_alcance(datos))
    assert all(nombre in str(error.value) for nombre in REGION_CARIBE)


@pytest.mark.parametrize("fecha", ["2021-02-30", "2021-02-03"])
def test_fecha_en_lugar_de_anio_falla(tmp_path, fecha):
    ruta = _escribir_yaml_literal(tmp_path, "anio_desde: 2015", f"anio_desde: {fecha}")
    with pytest.raises(ErrorDeAlcance, match="anio_desde") as error:
        cargar_alcance(ruta)
    assert repr(fecha) in str(error.value)


@pytest.mark.parametrize(
    ("etiqueta", "causa"),
    [("!!bool 2", KeyError), ("!!int texto", ValueError), ("!!timestamp hola", AttributeError)],
)
def test_etiqueta_yaml_invalida_falla(tmp_path, etiqueta, causa):
    ruta = _escribir_yaml_literal(tmp_path, "anio_desde: 2015", f"anio_desde: {etiqueta}")
    with pytest.raises(ErrorDeAlcance, match=r"alcance\.yml no es un YAML válido") as error:
        cargar_alcance(ruta)
    assert isinstance(error.value.__cause__, causa)


def test_archivo_que_no_es_utf8_falla(tmp_path):
    ruta = tmp_path / "alcance.yml"
    ruta.write_bytes(yaml.safe_dump(alcance_valido(), allow_unicode=True).encode("latin-1"))
    with pytest.raises(ErrorDeAlcance, match="UTF-8") as error:
        cargar_alcance(ruta)
    assert isinstance(error.value.__cause__, UnicodeDecodeError)


@pytest.mark.skipif(
    os.name != "posix" or os.geteuid() == 0,
    reason="Los permisos de lectura requieren POSIX y un usuario sin privilegios de root",
)
def test_archivo_sin_permiso_de_lectura_falla(escribir_alcance):
    ruta = escribir_alcance(alcance_valido())
    permisos = ruta.stat().st_mode
    try:
        ruta.chmod(0o000)
        with pytest.raises(ErrorDeAlcance, match=re.escape(str(ruta))) as error:
            cargar_alcance(ruta)
        assert isinstance(error.value.__cause__, PermissionError)
    finally:
        ruta.chmod(permisos)


@pytest.mark.parametrize(
    ("clave", "original", "duplicado"),
    [
        ("anio_desde", "anio_desde: 2015", "anio_desde: 2015\nanio_desde: 2020"),
        ("id", "    id: jbjy-vk9h", "    id: jbjy-vk9h\n    id: abcd-1234"),
        ("<<", "  contratos:", "  contratos:\n    <<: {}\n    <<: []"),
    ],
)
def test_clave_duplicada_falla(tmp_path, clave, original, duplicado):
    ruta = _escribir_yaml_literal(tmp_path, original, duplicado)
    segunda = duplicado.splitlines()[-1]
    linea = ruta.read_text(encoding="utf-8").splitlines().index(segunda) + 1
    columna = segunda.index(clave) + 1
    with pytest.raises(ErrorDeAlcance, match=rf"duplicada.*{clave!r}") as error:
        cargar_alcance(ruta)
    assert f"line {linea}, column {columna}" in str(error.value)


def _yaml_con_fusion() -> str:
    """Deja datasets al final para poder añadir claves que reutilicen las anclas."""
    contenido = yaml.safe_dump(alcance_valido(), allow_unicode=True, sort_keys=False)
    contenido = contenido.replace("  adiciones:", "  adiciones: &base")
    return contenido + "  extra: &extra\n    <<: *base\n    id: zzzz-9999\n"


def test_fusion_yaml_puede_sobrescribir_claves(tmp_path):
    ruta = tmp_path / "alcance.yml"
    ruta.write_text(_yaml_con_fusion(), encoding="utf-8")
    datasets = cargar_alcance(ruta).datasets
    assert datasets["extra"].id == "zzzz-9999"
    assert datasets["extra"].nombre == datasets["adiciones"].nombre


def test_fusion_yaml_puede_reutilizar_un_mapa_fusionado(tmp_path):
    ruta = tmp_path / "alcance.yml"
    contenido = _yaml_con_fusion() + "  otro:\n    <<: *extra\n    id: yyyy-8888\n"
    ruta.write_text(contenido, encoding="utf-8")
    datasets = cargar_alcance(ruta).datasets
    assert datasets["otro"].id == "yyyy-8888"
    assert datasets["otro"].nombre == datasets["adiciones"].nombre


def test_clave_desconocida_en_la_raiz_falla(escribir_alcance):
    datos = alcance_valido()
    datos["municipios"] = ["Soledad"]
    with pytest.raises(ErrorDeAlcance, match="'municipios'") as error:
        cargar_alcance(escribir_alcance(datos))
    assert all(clave in str(error.value) for clave in alcance_valido())


@pytest.mark.parametrize(
    ("literal", "clave"),
    [
        ("null", None),
        ("on", True),
        ("2015", 2015),
        ("Contratos", "Contratos"),
        ('"con espacio"', "con espacio"),
        ('""', ""),
    ],
)
def test_clave_de_dataset_invalida_falla(tmp_path, literal, clave):
    ruta = _escribir_yaml_literal(
        tmp_path, "datasets:", f"datasets:\n  {literal}: {{id: abcd-1234, nombre: Otro}}"
    )
    with pytest.raises(ErrorDeAlcance, match=re.escape(repr(clave))):
        cargar_alcance(ruta)


def test_clave_desconocida_en_dataset_falla(escribir_alcance):
    datos = alcance_valido()
    contratos = datos["datasets"]["contratos"]
    contratos["filtro_departamentos"] = contratos.pop("filtro_departamento")
    with pytest.raises(ErrorDeAlcance, match=r"datasets\.contratos\.filtro_departamentos") as error:
        cargar_alcance(escribir_alcance(datos))
    assert all(clave in str(error.value) for clave in ("id", "nombre", "filtro_departamento"))


def test_dataset_adicional_valido_se_acepta(escribir_alcance):
    datos = alcance_valido()
    datos["datasets"]["entidades"] = {
        "id": "abcd-1234",
        "nombre": "Entidades",
        "columnas": {"codigo_entidad": "number"},
    }
    alcance = cargar_alcance(escribir_alcance(datos))
    assert alcance.datasets["entidades"].clave == "entidades"
    assert alcance.datasets["entidades"].filtro_departamento is None


@pytest.mark.parametrize(
    "columna",
    [
        "nombre_supervisor",
        "n_mero_de_cuenta",
        "nombre_del_banco",
        "nombre_representante_legal",
        "nombre_ordenador_del_gasto",
        "correo",
        "telefono",
        "fax",
        "direccion",
        "direcci_n_de_ejecuci_n_del_contrato",
        "nombre_del_adjudicador",
        "domicilio_representante_legal",
        "sitio_web",
    ],
)
def test_columna_sensible_falla(escribir_alcance, columna):
    datos = alcance_valido()
    datos["datasets"]["contratos"]["columnas"][columna] = "text"
    with pytest.raises(ErrorDeAlcance, match=re.escape(repr(columna))):
        cargar_alcance(escribir_alcance(datos))


def test_faltan_columnas_falla(escribir_alcance):
    datos = alcance_valido()
    del datos["datasets"]["procesos"]["columnas"]
    with pytest.raises(ErrorDeAlcance, match=r"datasets\.procesos\.columnas"):
        cargar_alcance(escribir_alcance(datos))


def test_columnas_vacias_falla(escribir_alcance):
    datos = alcance_valido()
    datos["datasets"]["procesos"]["columnas"] = {}
    with pytest.raises(ErrorDeAlcance, match=r"datasets\.procesos\.columnas"):
        cargar_alcance(escribir_alcance(datos))


def test_columna_duplicada_falla(escribir_alcance):
    datos = alcance_valido()
    # YAML ya rechaza dos claves iguales; estas dos solo coinciden al recortar los espacios.
    datos["datasets"]["procesos"]["columnas"] = {"id_del_proceso": "text", " id_del_proceso": "url"}
    with pytest.raises(ErrorDeAlcance, match=r"duplicado.*'id_del_proceso'"):
        cargar_alcance(escribir_alcance(datos))


@pytest.mark.parametrize("columna", ["Valor Del Contrato", "valor-del-contrato", "1valor", ""])
def test_nombre_de_columna_invalido_falla(escribir_alcance, columna):
    datos = alcance_valido()
    datos["datasets"]["contratos"]["columnas"][columna] = "text"
    with pytest.raises(ErrorDeAlcance, match=r"datasets\.contratos\.columnas"):
        cargar_alcance(escribir_alcance(datos))


def test_columnas_se_recortan(escribir_alcance):
    datos = alcance_valido()
    datos["datasets"]["contratos"]["columnas"] = {" id_contrato ": " text ", "departamento": "text"}
    contratos = cargar_alcance(escribir_alcance(datos)).datasets["contratos"]
    assert contratos.columnas == ("id_contrato", "departamento")
    assert contratos.tipos == {"id_contrato": "text", "departamento": "text"}


def test_cada_columna_trae_su_tipo_en_la_fuente(escribir_alcance):
    contratos = cargar_alcance(escribir_alcance(alcance_valido())).datasets["contratos"]
    assert contratos.columnas == ("id_contrato", "departamento", "valor_del_contrato")
    assert contratos.tipos == {
        "id_contrato": "text",
        "departamento": "text",
        "valor_del_contrato": "number",
    }


def test_columnas_sin_tipo_falla(escribir_alcance):
    datos = alcance_valido()
    datos["datasets"]["procesos"]["columnas"] = ["id_del_proceso", "id_del_portafolio"]
    with pytest.raises(ErrorDeAlcance, match=r"datasets\.procesos\.columnas.*columna: tipo"):
        cargar_alcance(escribir_alcance(datos))


@pytest.mark.parametrize("tipo", ["numero", "Text", "", None, 5])
def test_tipo_de_columna_desconocido_falla(escribir_alcance, tipo):
    datos = alcance_valido()
    datos["datasets"]["contratos"]["columnas"]["valor_del_contrato"] = tipo
    with pytest.raises(ErrorDeAlcance, match=r"datasets\.contratos\.columnas.*valor_del_contrato"):
        cargar_alcance(escribir_alcance(datos))
