"""Los avisos y los errores de los comandos que corren en GitHub Actions.

Allí, una línea que empieza por ``::error::`` o ``::warning::`` sale también en la página de la
corrida. Sin eso, la página solo dice «Process completed with exit code 2», y el motivo queda dentro
del registro del paso. Las dos cosas las ve cualquiera con cuenta: aquí tampoco van datos.
"""

from __future__ import annotations

import os
import sys


def avisar(texto: str) -> None:
    """Algo que conviene mirar, pero que no detiene el comando."""
    _escribir("warning", "Aviso", texto)


def mostrar_error(texto: str) -> None:
    """Por qué se detuvo el comando."""
    _escribir("error", "Error", texto)


def _escribir(en_github: str, en_la_terminal: str, texto: str) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # GitHub corta el mensaje en el salto de línea y usa el % para los caracteres escapados.
        escapado = texto.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        linea = f"::{en_github}::{escapado}"
    else:
        linea = f"{en_la_terminal}: {texto}"
    print(linea, file=sys.stderr)
