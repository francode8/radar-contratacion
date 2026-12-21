"""Alcance del radar: qué departamentos, años y datasets se procesan.

El alcance vive en ``config/alcance.yml``: cambiarlo es cambiar ese archivo, no el código.
Aquí se carga y se valida, para que un error de digitación (por ejemplo "Atlantico" sin
tilde) falle de inmediato con un mensaje claro en lugar de producir una descarga vacía.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

RUTA_ALCANCE_POR_DEFECTO = Path(__file__).resolve().parents[2] / "config" / "alcance.yml"

CLAVES_OBLIGATORIAS = (
    "departamentos",
    "region_caribe",
    "anio_desde",
    "anio_tendencias_desde",
    "datasets",
)
DATASETS_OBLIGATORIOS = ("contratos", "procesos", "adiciones", "modificaciones", "proveedores")
ANIO_MINIMO = 2015  # SECOP II opera desde 2015
_PATRON_ID_SOCRATA = re.compile(r"^[a-z0-9]{4}-[a-z0-9]{4}$")


class ErrorDeAlcance(ValueError):
    """El archivo de alcance no existe, no se puede leer o no es válido."""


@dataclass(frozen=True)
class Dataset:
    """Un dataset de datos.gov.co que el radar descarga."""

    clave: str
    id: str
    nombre: str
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

    faltantes = [clave for clave in CLAVES_OBLIGATORIAS if clave not in datos]
    if faltantes:
        raise ErrorDeAlcance(f"Faltan claves obligatorias en {ruta.name}: {', '.join(faltantes)}")

    region = _lista_de_textos(datos["region_caribe"], "region_caribe")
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


def _leer_yaml(ruta: Path) -> dict[str, Any]:
    if not ruta.is_file():
        raise ErrorDeAlcance(f"El archivo de alcance no existe: {ruta}")
    try:
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ErrorDeAlcance(f"{ruta.name} no es un YAML válido: {error}") from error
    if datos is None:
        raise ErrorDeAlcance(f"El archivo de alcance está vacío: {ruta}")
    if not isinstance(datos, dict):
        raise ErrorDeAlcance(f"{ruta.name} debe ser un mapa de claves, no {type(datos).__name__}")
    return datos


def _texto(valor: Any, contexto: str) -> str:
    """Texto recortado y en Unicode NFC, para comparar igual que lo escribe SECOP II."""
    if not isinstance(valor, str):
        raise ErrorDeAlcance(f"{contexto} debe ser texto, no {valor!r}")
    texto = unicodedata.normalize("NFC", valor).strip()
    if not texto:
        raise ErrorDeAlcance(f"{contexto} no puede estar vacío")
    return texto


def _lista_de_textos(valor: Any, clave: str) -> tuple[str, ...]:
    if not isinstance(valor, list) or not valor:
        raise ErrorDeAlcance(f"{clave} debe ser una lista con al menos un elemento")
    textos = [_texto(elemento, clave) for elemento in valor]
    vistos: set[str] = set()
    for texto in textos:
        if texto in vistos:
            raise ErrorDeAlcance(f"Valor duplicado en {clave}: {texto!r}")
        vistos.add(texto)
    return tuple(textos)


def _anio(valor: Any, clave: str) -> int:
    if not isinstance(valor, int) or isinstance(valor, bool):
        raise ErrorDeAlcance(f"{clave} debe ser un año entero, no {valor!r}")
    if valor < ANIO_MINIMO:
        raise ErrorDeAlcance(
            f"{clave} ({valor}) es anterior a {ANIO_MINIMO}, cuando inicia SECOP II"
        )
    return valor


def _datasets(valor: Any) -> dict[str, Dataset]:
    if not isinstance(valor, dict):
        raise ErrorDeAlcance("datasets debe ser un mapa de clave -> configuración")
    faltantes = [clave for clave in DATASETS_OBLIGATORIOS if clave not in valor]
    if faltantes:
        raise ErrorDeAlcance(f"Faltan datasets obligatorios: {', '.join(faltantes)}")

    datasets: dict[str, Dataset] = {}
    for clave, config in valor.items():
        if not isinstance(config, dict):
            raise ErrorDeAlcance(f"El dataset '{clave}' debe tener id y nombre")
        id_dataset = _texto(config.get("id"), f"datasets.{clave}.id")
        if not _PATRON_ID_SOCRATA.fullmatch(id_dataset):
            raise ErrorDeAlcance(
                f"ID de dataset inválido en '{clave}': {id_dataset!r} (formato esperado: xxxx-xxxx)"
            )
        filtro = config.get("filtro_departamento")
        datasets[clave] = Dataset(
            clave=clave,
            id=id_dataset,
            nombre=_texto(config.get("nombre"), f"datasets.{clave}.nombre"),
            filtro_departamento=(
                None if filtro is None else _texto(filtro, f"datasets.{clave}.filtro_departamento")
            ),
        )
    return datasets
