"""El manifiesto de una descarga: qué se bajó, de qué versión de la fuente y con qué código.

Queda junto a cada Parquet, en ``_manifiesto.json``. El bloque ``resultado`` es lo que debe
repetirse al correr dos veces con los mismos datos; ``corrida`` es lo que cambia en cada una.
No lleva filas, IDs, rutas locales ni el token.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from radar import __version__

ARCHIVO = "_manifiesto.json"
_RAIZ = Path(__file__).resolve().parents[3]


def sha256(ruta: Path) -> str:
    """La huella del archivo: cambia si cambia un solo byte."""
    with ruta.open("rb") as archivo:
        return hashlib.file_digest(archivo, "sha256").hexdigest()


def escribir(carpeta: Path, datos: dict) -> None:
    texto = json.dumps(datos, ensure_ascii=False, indent=2) + "\n"
    (carpeta / ARCHIVO).write_text(texto, encoding="utf-8")


def leer(carpeta: Path) -> dict | None:
    """El manifiesto de una partición, o ``None`` si no lo tiene."""
    ruta = carpeta / ARCHIVO
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.is_file() else None


def version_del_codigo(raiz: Path = _RAIZ) -> dict[str, str | bool | None]:
    """La versión del radar, el commit y si había cambios sin guardar.

    Sin git, o fuera de un repositorio, no se sabe el commit: queda ``None``.
    """
    commit = _git(raiz, "rev-parse", "HEAD")
    cambios = _git(raiz, "status", "--porcelain")
    sin_commit = None if commit is None or cambios is None else bool(cambios)
    return {"radar": __version__, "commit": commit, "cambios_sin_commit": sin_commit}


def _git(raiz: Path, *argumentos: str) -> str | None:
    try:
        orden = ["git", "-C", str(raiz), *argumentos]
        return subprocess.run(orden, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
