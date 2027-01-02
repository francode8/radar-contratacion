"""Lee el proyecto de Power BI sin Power BI, para poder probarlo.

El modelo son archivos TMDL: cada objeto va en una línea, con su tipo y su nombre, y lo suyo va
debajo, con un tabulador más. Aquí se lee solo lo que miran las pruebas. Si un archivo está bien
escrito lo dice el lector de Microsoft (``make tablero``).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

_NOMBRE = r"'(?:[^']|'')+'|[^\s=.'\"]+"
# «dataType: string», «isHidden», «column fecha», «measure 'Valor' = …» y «source =».
_LINEA = re.compile(
    rf"(?P<tipo>\w+)"
    rf"(?:: (?P<dato>.*)|(?: (?P<nombre>{_NOMBRE}))?(?P<igual> =(?: (?P<formula>.+))?)?)"
)
_COLUMNA = re.compile(rf"(?P<tabla>{_NOMBRE})\.(?P<columna>{_NOMBRE})")


@dataclass(frozen=True)
class Columna:
    nombre: str
    tipo: str
    origen: str  # Cómo se llama donde se lee; vacío si es calculada.
    expresion: str
    formato: str
    resumir: str
    ordenada_por: str
    oculta: bool
    unica: bool
    descripcion: str


@dataclass(frozen=True)
class Medida:
    nombre: str
    expresion: str
    formato: str
    carpeta: str
    oculta: bool
    descripcion: str


@dataclass(frozen=True)
class Tabla:
    nombre: str
    columnas: dict[str, Columna]
    medidas: dict[str, Medida]
    origen: str  # La consulta de Power Query o, si es calculada, la fórmula.
    calculada: bool
    de_fechas: bool
    oculta: bool
    descripcion: str


@dataclass(frozen=True)
class Relacion:
    desde: str  # «tabla[columna]», como en la guía.
    hacia: str
    activa: bool
    varios_a_uno: bool
    en_una_direccion: bool


@dataclass(frozen=True)
class Modelo:
    tablas: dict[str, Tabla]
    relaciones: list[Relacion]
    expresiones: dict[str, str]


@dataclass
class _Objeto:
    """Una línea del archivo con lo que va dentro: un objeto o una de sus propiedades."""

    tipo: str
    nombre: str = ""
    valor: str = ""
    descripcion: str = ""
    dentro: list[_Objeto] = field(default_factory=list)

    def dato(self, tipo: str) -> str:
        return next((objeto.valor for objeto in self.dentro if objeto.tipo == tipo), "")

    def dice(self, tipo: str) -> bool:
        """Las que no llevan valor, como ``isHidden``, quieren decir que sí."""
        return any(o.tipo == tipo and o.valor in ("", "true") for o in self.dentro)

    def los(self, tipo: str) -> list[_Objeto]:
        return [objeto for objeto in self.dentro if objeto.tipo == tipo]


def leer_modelo(carpeta: Path) -> Modelo:
    """El modelo de ``<carpeta>/definition``."""
    archivos = sorted((carpeta / "definition").rglob("*.tmdl"))
    todo = _Objeto("modelo", dentro=[objeto for archivo in archivos for objeto in _leer(archivo)])
    return Modelo(
        tablas=_por_nombre(map(_tabla, todo.los("table"))),
        relaciones=[_relacion(objeto) for objeto in todo.los("relationship")],
        expresiones={objeto.nombre: objeto.valor for objeto in todo.los("expression")},
    )


def filas_escritas(origen: str) -> list[list[str | int | bool | None]]:
    """Las de una tabla escrita a mano con ``#table``. Son como en JSON, pero con llaves."""
    filas = origen[origen.index("{") : origen.rindex("}") + 1]
    return json.loads(filas.replace("{", "[").replace("}", "]"))


def _leer(archivo: Path) -> list[_Objeto]:
    lineas = archivo.read_text(encoding="utf-8").splitlines()
    abiertos = [_Objeto("archivo")]  # El que está abierto en cada nivel.
    descripcion: list[str] = []
    numero = 0
    while numero < len(lineas):
        texto = lineas[numero].strip()
        nivel = len(lineas[numero]) - len(lineas[numero].lstrip("\t"))
        numero += 1
        if not texto or texto.startswith("ref "):
            continue
        if texto.startswith("///"):
            descripcion.append(texto.removeprefix("///").strip())
            continue
        partes = _LINEA.fullmatch(texto)
        if partes is None or nivel >= len(abiertos):
            raise ValueError(f"{archivo.name}, línea {numero}: no se entiende «{texto}»")
        objeto = _Objeto(
            partes["tipo"],
            _sin_comillas(partes["nombre"] or ""),
            partes["dato"] or partes["formula"] or "",
            " ".join(descripcion),
        )
        if partes["igual"] and not partes["formula"]:
            # Una fórmula de varias líneas va dos niveles más adentro que quien la lleva.
            sangria, desde = "\t" * (nivel + 2), numero
            while numero < len(lineas) and (
                lineas[numero].startswith(sangria) or not lineas[numero].strip()
            ):
                numero += 1
            formula = (linea.removeprefix(sangria) for linea in lineas[desde:numero])
            objeto.valor = "\n".join(formula).strip()
        abiertos[nivel].dentro.append(objeto)
        abiertos[nivel + 1 :] = [objeto]
        descripcion = []
    return abiertos[0].dentro


def _tabla(objeto: _Objeto) -> Tabla:
    (particion,) = objeto.los("partition")
    return Tabla(
        nombre=objeto.nombre,
        columnas=_por_nombre(map(_columna, objeto.los("column"))),
        medidas=_por_nombre(map(_medida, objeto.los("measure"))),
        origen=particion.dato("source"),
        calculada=particion.valor == "calculated",
        de_fechas=objeto.dato("dataCategory") == "Time",
        oculta=objeto.dice("isHidden"),
        descripcion=objeto.descripcion,
    )


def _columna(objeto: _Objeto) -> Columna:
    return Columna(
        nombre=objeto.nombre,
        tipo=objeto.dato("dataType"),
        origen=objeto.dato("sourceColumn"),
        expresion=objeto.valor,
        formato=objeto.dato("formatString"),
        resumir=objeto.dato("summarizeBy"),
        ordenada_por=_sin_comillas(objeto.dato("sortByColumn")),
        oculta=objeto.dice("isHidden"),
        unica=objeto.dice("isKey"),
        descripcion=objeto.descripcion,
    )


def _medida(objeto: _Objeto) -> Medida:
    return Medida(
        nombre=objeto.nombre,
        expresion=objeto.valor,
        formato=objeto.dato("formatString"),
        carpeta=objeto.dato("displayFolder"),
        oculta=objeto.dice("isHidden"),
        descripcion=objeto.descripcion,
    )


def _relacion(objeto: _Objeto) -> Relacion:
    """Lo que no se escribe es lo normal: activa, de varios a uno y en una dirección."""
    lados = (objeto.dato("fromCardinality"), objeto.dato("toCardinality"))
    return Relacion(
        desde=_como_en_la_guia(objeto.dato("fromColumn")),
        hacia=_como_en_la_guia(objeto.dato("toColumn")),
        activa=objeto.dato("isActive") != "false",
        varios_a_uno=lados in (("", ""), ("many", "one")),
        en_una_direccion=objeto.dato("crossFilteringBehavior") in ("", "oneDirection"),
    )


def _como_en_la_guia(columna: str) -> str:
    partes = _COLUMNA.fullmatch(columna)
    return f"{_sin_comillas(partes['tabla'])}[{_sin_comillas(partes['columna'])}]"


def _sin_comillas(nombre: str) -> str:
    return nombre[1:-1].replace("''", "'") if nombre.startswith("'") else nombre


def _por_nombre[T: (Tabla, Columna, Medida)](objetos: Iterable[T]) -> dict[str, T]:
    """Power BI no distingue mayúsculas: dos nombres que solo cambian en eso son el mismo."""
    encontrados: dict[str, T] = {}
    for objeto in objetos:
        if objeto.nombre.casefold() in {nombre.casefold() for nombre in encontrados}:
            raise ValueError(f"«{objeto.nombre}» está dos veces")
        encontrados[objeto.nombre] = objeto
    return encontrados
