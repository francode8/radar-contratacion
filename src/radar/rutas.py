"""Las carpetas de datos que se pueden cambiar desde el entorno.

``RADAR_RAW``, ``RADAR_WAREHOUSE`` y ``RADAR_EXPORT`` valen para los tres pasos de
``make pipeline``. Con ``ANIO``, el Makefile las usa para trabajar aparte, en ``data/prueba/``.
"""

from __future__ import annotations

import os
from pathlib import Path


def desde_entorno(variable: str, por_defecto: Path) -> Path:
    """La ruta que dice la variable. Vacía cuenta como ausente: ``Path("")`` sería la actual."""
    valor = os.environ.get(variable, "").strip()
    return Path(valor) if valor else por_defecto
