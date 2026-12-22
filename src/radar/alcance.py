"""Alcance del radar: qué departamentos, años y datasets se procesan.

Para cambiar el alcance, edita ``config/alcance.yml`` sin tocar el código.
Todo error del archivo se informa de inmediato como ``ErrorDeAlcance`` con un
mensaje claro. Así, escribir «Atlantico» sin tilde falla al cargar el archivo
y evita una descarga vacía.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

import yaml

RUTA_ALCANCE_POR_DEFECTO = Path(__file__).resolve().parents[2] / "config" / "alcance.yml"

# Los nombres de SECOP II se verificaron contra la API de datos.gov.co el 2026-12-21.
DEPARTAMENTOS_CARIBE_SECOP: tuple[str, ...] = (
    "Atlántico",
    "Bolívar",
    "Cesar",
    "Córdoba",
    "La Guajira",
    "Magdalena",
    "Sucre",
    "San Andrés, Providencia y Santa Catalina",
)

CLAVES_OBLIGATORIAS = (
    "departamentos",
    "region_caribe",
    "anio_desde",
    "anio_tendencias_desde",
    "datasets",
)
DATASETS_OBLIGATORIOS = ("contratos", "procesos", "adiciones", "modificaciones", "proveedores")
ANIO_MINIMO = 2015  # SECOP II opera desde 2015
# Tipos con que datos.gov.co publica las columnas que usa el radar (dataTypeName).
TIPOS_DE_COLUMNA = ("text", "number", "calendar_date", "url")

# Fragmentos de nombres de columna que nunca se descargan (diseño técnico §11): datos bancarios,
# de contacto o de personas de la entidad (representante legal, supervisor, ordenadores,
# adjudicador). "direcci" cubre "direccion" y "direcci_n", la forma en que la API escribe la ó.
PATRONES_SENSIBLES: tuple[str, ...] = (
    "representante_legal",
    "supervisor",
    "ordenador",
    "banco",
    "cuenta",
    "telefono",
    "fax",
    "correo",
    "direcci",
    "domicilio",
    "sitio_web",
    "adjudicador",
)
_CLAVES_DATASET = ("id", "nombre", "columnas", "filtro_departamento")
_PATRON_CLAVE_DATASET = re.compile(r"^[a-z][a-z0-9_]*$")
_PATRON_COLUMNA = re.compile(r"^[a-z_][a-z0-9_]*$")
_PATRON_ID_SOCRATA = re.compile(r"^[a-z0-9]{4}-[a-z0-9]{4}$")


class ErrorDeAlcance(ValueError):
    """El archivo de alcance no existe, no se puede leer o no es válido."""


class _CargadorEstricto(yaml.SafeLoader):
    """Carga mapas sin claves duplicadas y conserva las fechas implícitas como texto."""

    yaml_implicit_resolvers: ClassVar[dict] = {
        inicial: [regla for regla in reglas if regla[0] != "tag:yaml.org,2002:timestamp"]
        for inicial, reglas in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }

    def __init__(self, stream: str) -> None:
        super().__init__(stream)
        self._mapas_aplanados: set[yaml.MappingNode] = set()

    def flatten_mapping(self, node: yaml.MappingNode) -> None:
        """Rechaza duplicados locales y permite sobrescribir claves heredadas."""
        # Un alias puede volver a visitar un mapa que PyYAML ya modificó al fusionarlo.
        if node in self._mapas_aplanados:
            return

        vistas = set()
        fusion_vista = False
        for nodo_clave, _ in node.value:
            if nodo_clave.tag == "tag:yaml.org,2002:merge":
                if fusion_vista:
                    mensaje = "Clave duplicada '<<'. Agrupa los mapas en una sola lista."
                    raise yaml.constructor.ConstructorError(
                        None, None, mensaje, nodo_clave.start_mark
                    )
                fusion_vista = True
                continue
            clave = self.construct_object(nodo_clave)
            if clave in vistas:
                mensaje = f"Clave duplicada {clave!r}. Deja una sola definición."
                raise yaml.constructor.ConstructorError(None, None, mensaje, nodo_clave.start_mark)
            vistas.add(clave)
        super().flatten_mapping(node)
        self._mapas_aplanados.add(node)


@dataclass(frozen=True)
class Dataset:
    """Un dataset de datos.gov.co que el radar descarga."""

    clave: str
    id: str
    nombre: str
    columnas: tuple[str, ...]  # lista blanca: lo único que se pide a la API con $select
    tipos: dict[str, str]  # tipo de cada columna en la fuente (ver radar.extract.esquema)
    filtro_departamento: str | None = None


@dataclass(frozen=True)
class Alcance:
    """Alcance validado del radar."""

    departamentos: tuple[str, ...]
    region_caribe: tuple[str, ...]
    anio_desde: int
    anio_tendencias_desde: int
    datasets: dict[str, Dataset]


def cargar_alcance(ruta: Path | None = None) -> Alcance:
    """Lee y valida el archivo de alcance. Sin ruta, usa ``config/alcance.yml`` del repo."""
    ruta = RUTA_ALCANCE_POR_DEFECTO if ruta is None else ruta
    datos = _leer_yaml(ruta)

    _validar_claves(datos, CLAVES_OBLIGATORIAS)
    faltantes = [clave for clave in CLAVES_OBLIGATORIAS if clave not in datos]
    if faltantes:
        raise ErrorDeAlcance(f"Faltan claves obligatorias en {ruta.name}: {', '.join(faltantes)}")

    region = _region_caribe(datos["region_caribe"])
    departamentos = _lista_de_textos(datos["departamentos"], "departamentos")
    fuera_de_region = [d for d in departamentos if d not in region]
    if fuera_de_region:
        raise ErrorDeAlcance(
            f"Departamentos fuera de la región o mal escritos: {fuera_de_region}. "
            f"Deben ser idénticos a SECOP II (con tildes): {list(region)}"
        )

    anio_desde = _anio(datos["anio_desde"], "anio_desde")
    anio_tendencias = _anio(datos["anio_tendencias_desde"], "anio_tendencias_desde")
    if anio_desde > anio_tendencias:
        raise ErrorDeAlcance(
            f"anio_desde ({anio_desde}) no puede ser mayor que "
            f"anio_tendencias_desde ({anio_tendencias})"
        )

    return Alcance(
        departamentos=departamentos,
        region_caribe=region,
        anio_desde=anio_desde,
        anio_tendencias_desde=anio_tendencias,
        datasets=_datasets(datos["datasets"]),
    )


def _leer_texto(ruta: Path) -> str:
    """Lee el archivo en UTF-8 y conserva la causa de cualquier error de lectura."""
    try:
        return ruta.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ErrorDeAlcance(f"El archivo de alcance no existe: {ruta}") from error
    except UnicodeDecodeError as error:
        raise ErrorDeAlcance(f"El archivo {ruta} debe estar guardado en UTF-8.") from error
    except OSError as error:
        raise ErrorDeAlcance(
            f"No se pudo leer {ruta}. Comprueba la ruta y los permisos de lectura."
        ) from error


def _leer_yaml(ruta: Path) -> dict[str, Any]:
    """Carga el YAML y comprueba que la raíz sea un mapa."""
    contenido = _leer_texto(ruta)
    try:
        datos = yaml.load(contenido, Loader=_CargadorEstricto)
    except (yaml.YAMLError, ValueError, TypeError, KeyError, AttributeError) as error:
        raise ErrorDeAlcance(f"{ruta.name} no es un YAML válido: {error}") from error
    if datos is None:
        raise ErrorDeAlcance(f"El archivo de alcance está vacío: {ruta}")
    if not isinstance(datos, dict):
        raise ErrorDeAlcance(f"{ruta.name} debe ser un mapa de claves, no {type(datos).__name__}")
    return datos


def _validar_claves(datos: dict, permitidas: tuple[str, ...], contexto: str = "") -> None:
    """Rechaza campos desconocidos en la raíz o en la configuración de un dataset."""
    for clave in datos:
        if not isinstance(clave, str) or clave not in permitidas:
            campo = f"{contexto}.{clave}" if contexto else repr(clave)
            raise ErrorDeAlcance(
                f"Clave desconocida {campo}. Claves permitidas: {', '.join(permitidas)}."
            )


def _texto(valor: Any, contexto: str) -> str:
    """Texto recortado y en Unicode NFC, para comparar igual que lo escribe SECOP II."""
    if not isinstance(valor, str):
        raise ErrorDeAlcance(f"{contexto} debe ser texto, no {valor!r}")
    texto = unicodedata.normalize("NFC", valor).strip()
    if not texto:
        raise ErrorDeAlcance(f"{contexto} no puede estar vacío")
    return texto


def _lista_de_textos(valor: Any, clave: str) -> tuple[str, ...]:
    """Normaliza una lista de textos y comprueba que no tenga duplicados."""
    if not isinstance(valor, list) or not valor:
        raise ErrorDeAlcance(f"{clave} debe ser una lista con al menos un elemento")
    textos = [_texto(elemento, clave) for elemento in valor]
    vistos: set[str] = set()
    for texto in textos:
        if texto in vistos:
            raise ErrorDeAlcance(f"Valor duplicado en {clave}: {texto!r}")
        vistos.add(texto)
    return tuple(textos)


def _region_caribe(valor: Any) -> tuple[str, ...]:
    """Valida los nombres de la región contra el catálogo de SECOP II."""
    region = _lista_de_textos(valor, "region_caribe")
    for departamento in region:
        if departamento not in DEPARTAMENTOS_CARIBE_SECOP:
            raise ErrorDeAlcance(
                f"Departamento inválido en region_caribe: {departamento!r}. "
                f"Usa uno de los nombres de SECOP II: {list(DEPARTAMENTOS_CARIBE_SECOP)}"
            )
    return region


def _anio(valor: Any, clave: str) -> int:
    """Comprueba que el año sea un entero desde el inicio de SECOP II."""
    if not isinstance(valor, int) or isinstance(valor, bool):
        raise ErrorDeAlcance(f"{clave} debe ser un año entero, no {valor!r}")
    if valor < ANIO_MINIMO:
        raise ErrorDeAlcance(
            f"{clave} ({valor}) es anterior a {ANIO_MINIMO}, cuando inicia SECOP II"
        )
    return valor


def _datasets(valor: Any) -> dict[str, Dataset]:
    """Exige los datasets obligatorios y valida las claves y la unicidad de los ID."""
    if not isinstance(valor, dict):
        raise ErrorDeAlcance("datasets debe ser un mapa de clave -> configuración")
    for clave in valor:
        if not isinstance(clave, str) or not _PATRON_CLAVE_DATASET.fullmatch(clave):
            raise ErrorDeAlcance(
                f"Clave de dataset inválida: {clave!r}. Empieza por una minúscula (a-z) "
                "y continúa solo con minúsculas (a-z), dígitos (0-9) o guiones bajos."
            )
    faltantes = [clave for clave in DATASETS_OBLIGATORIOS if clave not in valor]
    if faltantes:
        raise ErrorDeAlcance(f"Faltan datasets obligatorios: {', '.join(faltantes)}")
    datasets = {clave: _dataset(clave, config) for clave, config in valor.items()}
    claves_por_id: dict[str, list[str]] = {}
    for dataset in datasets.values():
        claves_por_id.setdefault(dataset.id, []).append(dataset.clave)
    for id_dataset, claves in claves_por_id.items():
        if len(claves) > 1:
            raise ErrorDeAlcance(f"ID de dataset repetido {id_dataset!r} en {', '.join(claves)}.")
    return datasets


def _dataset(clave: str, config: Any) -> Dataset:
    """Valida los campos de un dataset y su filtro opcional."""
    if not isinstance(config, dict):
        raise ErrorDeAlcance(f"El dataset '{clave}' debe tener id y nombre")
    _validar_claves(config, _CLAVES_DATASET, f"datasets.{clave}")
    id_dataset = _texto(config.get("id"), f"datasets.{clave}.id")
    if not _PATRON_ID_SOCRATA.fullmatch(id_dataset):
        raise ErrorDeAlcance(
            f"ID de dataset inválido en '{clave}': {id_dataset!r} (formato esperado: xxxx-xxxx)"
        )
    filtro = config.get("filtro_departamento")
    tipos = _columnas(config, clave)
    return Dataset(
        clave=clave,
        id=id_dataset,
        nombre=_texto(config.get("nombre"), f"datasets.{clave}.nombre"),
        columnas=tuple(tipos),
        tipos=tipos,
        filtro_departamento=(
            None if filtro is None else _texto(filtro, f"datasets.{clave}.filtro_departamento")
        ),
    )


def _columnas(config: dict, clave: str) -> dict[str, str]:
    """Valida la lista blanca: nombres de la API, ninguno sensible y cada uno con su tipo."""
    contexto = f"datasets.{clave}.columnas"
    if "columnas" not in config:
        raise ErrorDeAlcance(f"Falta {contexto}: la lista blanca de columnas que se descargan.")
    valor = config["columnas"]
    if not isinstance(valor, dict) or not valor:
        raise ErrorDeAlcance(f"{contexto} debe ser un mapa `columna: tipo`, con una o más columnas")
    tipos: dict[str, str] = {}
    for nombre, tipo in valor.items():
        columna = _nombre_de_columna(nombre, contexto)
        if columna in tipos:
            raise ErrorDeAlcance(f"Valor duplicado en {contexto}: {columna!r}")
        tipos[columna] = _tipo_de_columna(tipo, f"{contexto}.{columna}")
    return tipos


def _nombre_de_columna(valor: Any, contexto: str) -> str:
    """Un nombre como los de la API que no sea de una columna sensible."""
    columna = _texto(valor, contexto)
    if not _PATRON_COLUMNA.fullmatch(columna):
        raise ErrorDeAlcance(
            f"Nombre de columna inválido en {contexto}: {columna!r}. Escríbelo como la API: "
            "minúsculas (a-z), dígitos (0-9) y guiones bajos, sin empezar por un dígito."
        )
    sensible = next((patron for patron in PATRONES_SENSIBLES if patron in columna), None)
    if sensible is not None:
        raise ErrorDeAlcance(
            f"Columna sensible en {contexto}: {columna!r} (contiene {sensible!r}). "
            "Esos datos no se descargan nunca (diseño técnico §11)."
        )
    return columna


def _tipo_de_columna(valor: Any, contexto: str) -> str:
    """El tipo con que la fuente publica la columna."""
    tipo = valor.strip() if isinstance(valor, str) else valor
    if tipo not in TIPOS_DE_COLUMNA:
        raise ErrorDeAlcance(
            f"Tipo inválido en {contexto}: {valor!r}. Usa el de la fuente: "
            f"{', '.join(TIPOS_DE_COLUMNA)}."
        )
    return tipo
