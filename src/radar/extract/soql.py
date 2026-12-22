"""Constructor de consultas SoQL para la API Socrata de datos.gov.co.

SoQL es el SQL de Socrata. Cada consulta viaja en la URL como parámetros: ``$select``,
``$where``, ``$group``, ``$order``, ``$limit`` y ``$offset``. Estas funciones arman esos
textos de forma segura: validan los nombres de columna y escapan los valores, para que un
apóstrofo dentro de un dato no rompa ni altere la consulta.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

# Columnas de la API (minúsculas, dígitos y guiones bajos) o del sistema, como ":id".
_PATRON_COLUMNA = re.compile(r"^:?[a-z_][a-z0-9_]*$")


def columna(nombre: str) -> str:
    """Devuelve el nombre si es una columna válida de la API o del sistema (``:id``)."""
    if not isinstance(nombre, str) or not _PATRON_COLUMNA.fullmatch(nombre):
        raise ValueError(f"Nombre de columna inválido para SoQL: {nombre!r}")
    return nombre


def seleccion(columnas: Sequence[str]) -> str:
    """Valor de ``$select``: las columnas separadas por comas."""
    if not columnas:
        raise ValueError("$select necesita al menos una columna")
    return ",".join(columna(nombre) for nombre in columnas)


def literal(valor: str | int) -> str:
    """Escribe un valor como literal SoQL; dentro del texto, la comilla simple se duplica."""
    if isinstance(valor, bool) or not isinstance(valor, str | int):
        raise TypeError(f"SoQL solo admite aquí textos y enteros, no {valor!r}")
    if isinstance(valor, int):
        return str(valor)
    return "'" + valor.replace("'", "''") + "'"


def igual(nombre: str, valor: str | int) -> str:
    """Condición ``columna = valor``."""
    return f"{columna(nombre)} = {literal(valor)}"


def en_lista(nombre: str, valores: Iterable[str]) -> str:
    """Condición ``columna in('a','b')``. Una lista vacía es un error, no «ninguna fila»."""
    literales = [literal(valor) for valor in valores]
    if not literales:
        raise ValueError(f"La lista de valores para {nombre!r} está vacía")
    return f"{columna(nombre)} in({','.join(literales)})"


def en_anio(nombre: str, anio: int) -> str:
    """Fechas de un año como intervalo semiabierto: [1 de enero, 1 de enero del siguiente).

    Así entra una firma del 31 de diciembre a las 23:59:59.900, que un ``between`` hasta
    las 23:59:59 dejaría fuera.
    """
    c = columna(nombre)
    return f"{c} >= {_primero_de_enero(anio)} AND {c} < {_primero_de_enero(anio, mas=1)}"


def fuera_de_anios(nombre: str, desde: int, hasta: int) -> str:
    """Lo que ``en_anio`` no trae para ningún año entre ``desde`` y ``hasta``: sin fecha,
    antes o después.

    Lleva ``OR``: al unirla con otras condiciones hay que pasarla por ``todas``.
    """
    c = columna(nombre)
    antes, despues = _primero_de_enero(desde), _primero_de_enero(hasta, mas=1)
    if desde > hasta:
        raise ValueError(f"El rango de años está al revés: de {desde} a {hasta}")
    return f"{c} IS NULL OR {c} < {antes} OR {c} >= {despues}"


def _primero_de_enero(anio: int, mas: int = 0) -> str:
    if isinstance(anio, bool) or not isinstance(anio, int):
        raise TypeError(f"El año debe ser un entero, no {anio!r}")
    return f"'{anio + mas:04d}-01-01T00:00:00'"


def todas(*condiciones: str) -> str:
    """Une condiciones con AND; cada una va entre paréntesis para no mezclar precedencias."""
    if not condiciones:
        raise ValueError("todas() necesita al menos una condición")
    return " AND ".join(f"({condicion})" for condicion in condiciones)


def lotes(valores: Iterable[str | None], tamano: int) -> list[tuple[str, ...]]:
    """Parte valores en lotes para consultas ``in(...)``: sin vacíos ni duplicados, ordenados.

    Ordenar hace que los lotes sean los mismos en cada corrida con los mismos datos.
    """
    if isinstance(tamano, bool) or not isinstance(tamano, int) or tamano < 1:
        raise ValueError(f"El tamaño del lote debe ser un entero positivo, no {tamano!r}")
    unicos = sorted({valor for valor in valores if valor is not None and valor.strip()})
    return [tuple(unicos[inicio : inicio + tamano]) for inicio in range(0, len(unicos), tamano)]
