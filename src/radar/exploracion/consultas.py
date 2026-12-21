"""Ejecutor de las consultas de perfilamiento de la F1 (``sql/exploracion/``).

Uso: ``make perfil`` (o ``python -m radar.exploracion.consultas sql/exploracion/*.sql``).

Cada archivo ``.sql`` trae una o más consultas, y cada una empieza con una línea
``-- consulta: <título>``. Los archivos corren en el orden dado y sobre la misma conexión, así que
las vistas tipadas de ``00_tipos.sql`` les sirven a los demás. La muestra se abre en solo lectura
y las vistas son temporales: perfilar nunca modifica la muestra.

Los resultados quedan en ``data/exploracion/resultados/``, un ``.md`` por archivo. Son locales
(no se versionan) porque pueden traer datos de la muestra.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from radar.exploracion.muestra import RUTA_MUESTRA

MARCA = "-- consulta:"
RUTA_RESULTADOS = RUTA_MUESTRA.parent / "resultados"

# Sentencias que no devuelven filas. Ojo: PIVOT es «MULTI» para DuckDB y sí devuelve filas.
_SIN_RESULTADO = {
    duckdb.StatementType.CREATE,
    duckdb.StatementType.DROP,
    duckdb.StatementType.ALTER,
}
_SALTO_DE_LINEA = re.compile(r"\r\n|\r|\n")


class ErrorDeConsulta(RuntimeError):
    """Una consulta falló al correr sobre la muestra."""


@dataclass(frozen=True)
class Consulta:
    titulo: str
    sql: str


@dataclass(frozen=True)
class Resultado:
    titulo: str
    columnas: tuple[str, ...]
    filas: list[tuple]


def leer_consultas(texto: str) -> list[Consulta]:
    """Separa un archivo en consultas por su marca. Lo anterior a la primera marca se ignora."""
    bloques: list[tuple[str, list[str]]] = []
    for linea in texto.splitlines():
        if linea.strip().startswith(MARCA):
            bloques.append((linea.strip().removeprefix(MARCA).strip(), []))
        elif bloques:
            bloques[-1][1].append(linea)
    if not bloques:
        raise ValueError(f"No hay consultas: cada una empieza con una línea «{MARCA} <título>».")
    consultas = []
    for titulo, lineas in bloques:
        if not titulo:
            raise ValueError(f"Falta el título después de «{MARCA}».")
        if not any(linea.strip() and not linea.strip().startswith("--") for linea in lineas):
            raise ValueError(f"La consulta «{titulo}» está vacía: no trae SQL después de su marca.")
        consultas.append(Consulta(titulo, "\n".join(lineas).strip()))
    return consultas


def ejecutar(con: duckdb.DuckDBPyConnection, consultas: Sequence[Consulta]) -> list[Resultado]:
    """Corre las consultas en orden. Las que crean o cambian objetos no devuelven filas."""
    resultados = []
    for consulta in consultas:
        try:
            ultima = con.extract_statements(consulta.sql)[-1]
            con.execute(consulta.sql)
            if ultima.type in _SIN_RESULTADO:
                resultados.append(Resultado(consulta.titulo, (), []))
            else:
                columnas = tuple(descripcion[0] for descripcion in con.description)
                resultados.append(Resultado(consulta.titulo, columnas, con.fetchall()))
        except duckdb.Error as error:
            raise ErrorDeConsulta(f"falló la consulta «{consulta.titulo}»: {error}") from error
    return resultados


def a_markdown(resultado: Resultado, max_filas: int = 200) -> str:
    """El resultado como sección Markdown: título ``###`` y una tabla de hasta ``max_filas``."""
    lineas = [f"### {resultado.titulo}", ""]
    if not resultado.columnas:
        lineas.append("_Sentencia sin resultado: crea o cambia objetos._")
        return "\n".join(lineas)
    lineas.append(_fila(resultado.columnas))
    lineas.append(_fila(["---"] * len(resultado.columnas)))
    lineas.extend(_fila(fila) for fila in resultado.filas[:max_filas])
    if not resultado.filas:
        lineas += ["", "_Sin filas._"]
    restantes = len(resultado.filas) - max_filas
    if restantes > 0:
        lineas += ["", f"… {restantes} {'fila' if restantes == 1 else 'filas'} más"]
    return "\n".join(lineas)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.exploracion.consultas",
        description="Corre consultas de perfilamiento sobre la muestra y guarda los resultados.",
    )
    parser.add_argument("archivos", nargs="+", type=Path, help="archivos .sql, en orden")
    parser.add_argument("--base", type=Path, default=RUTA_MUESTRA, help="muestra en DuckDB")
    parser.add_argument("--salida", type=Path, default=RUTA_RESULTADOS, help="carpeta de los .md")
    args = parser.parse_args(argv)

    if not args.base.exists():
        print(
            f"Error: no existe la muestra {args.base}. Descárgala primero con `make muestra`.",
            file=sys.stderr,
        )
        return 1
    documentos: dict[Path, str] = {}
    with duckdb.connect(str(args.base), read_only=True) as con:
        for archivo in args.archivos:
            try:
                resultados = ejecutar(con, leer_consultas(archivo.read_text(encoding="utf-8")))
            except (OSError, ValueError, ErrorDeConsulta) as error:
                print(f"Error en {archivo}: {error}", file=sys.stderr)
                return 1
            documentos[args.salida / f"{archivo.stem}.md"] = _documento(
                archivo, args.base, resultados
            )
    # Todo o nada: solo se escribe si todos los archivos corrieron.
    args.salida.mkdir(parents=True, exist_ok=True)
    for destino, texto in documentos.items():
        destino.write_text(texto, encoding="utf-8")
    print(f"{len(documentos)} archivos de resultados en {args.salida}")
    return 0


def _documento(archivo: Path, base: Path, resultados: Iterable[Resultado]) -> str:
    fecha = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    encabezado = (
        f"# Resultados de {archivo.name}\n\n"
        f"Generado el {fecha} con `make perfil` sobre `{base.name}`. Es un archivo local: "
        "puede traer datos de la muestra, así que no se versiona."
    )
    return "\n\n".join([encabezado, *(a_markdown(r) for r in resultados)]) + "\n"


def _fila(valores: Iterable[object]) -> str:
    return "| " + " | ".join(_celda(valor) for valor in valores) + " |"


def _celda(valor: object) -> str:
    if valor is None:
        return ""
    return _SALTO_DE_LINEA.sub(" ", str(valor)).replace("|", "\\|")


if __name__ == "__main__":
    raise SystemExit(main())
