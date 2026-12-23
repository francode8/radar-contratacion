"""Contrato de esquema: lo que el radar espera de cada dataset frente a lo que la fuente publica.

El contrato es la lista blanca de ``config/alcance.yml``: el nombre y el tipo de cada columna.
Se comprueba antes de pedir datos, para fallar en segundos y no después de una hora de descarga.

- Falla si una columna falta, cambió de nombre (se ve como una que falta) o cambió de tipo.
- Una columna nueva en la fuente no falla: ``$select`` no la pide, así que no entra al radar.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from radar.alcance import Dataset
from radar.extract.carga import ErrorDeCarga


class ErrorDeEsquema(ErrorDeCarga):
    """La fuente ya no publica las columnas como las espera el radar."""


def comprobar_esquema(dataset: Dataset, fuente: Mapping[str, str]) -> None:
    """Compara la lista blanca con ``fuente`` (``{columna: tipo}``) y junta las diferencias."""
    faltan = [columna for columna in dataset.columnas if columna not in fuente]
    distintas = [
        f"{columna} (era {dataset.tipos[columna]} y ahora {_que_es(fuente[columna])})"
        for columna in dataset.columnas
        if columna in fuente and fuente[columna] != dataset.tipos[columna]
    ]
    diferencias = []
    if faltan:
        diferencias.append(f"ya no están: {', '.join(faltan)}")
    if distintas:
        diferencias.append(f"cambiaron de tipo: {', '.join(distintas)}")
    if diferencias:
        raise ErrorDeEsquema(
            f"La fuente cambió las columnas de {dataset.clave} ({dataset.id}): "
            f"{'; '.join(diferencias)}. No se descargó nada. Revisa la ficha del dataset y "
            "actualiza config/alcance.yml y docs/diccionario_datos.md."
        )


def _que_es(tipo: object) -> str:
    """El tipo, si lo parece. La ficha también trae valores reales, y este error es público."""
    parece = isinstance(tipo, str) and re.fullmatch("[a-z_]+", tipo)
    return f"es {tipo}" if parece else "no se reconoce"
