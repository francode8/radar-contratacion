"""Cuándo repetir una petición que falló y cuánto esperar antes.

Se repite solo lo pasajero: un límite de peticiones (429), una consulta que Socrata aún procesa
(202), una falla del servidor, un error de red o una respuesta cortada. Lo demás, como una consulta
mal escrita, daría el mismo error.
La espera se duplica en cada intento para no insistirle a un servidor que ya está cargado.
"""

from __future__ import annotations

# Segundos antes de cada reintento: siete intentos y unos dos minutos en total.
ESPERAS = (2.0, 4.0, 8.0, 16.0, 32.0, 60.0)
ESPERA_MAXIMA = 120.0
ESTADOS_PASAJEROS = frozenset({202, 429, 500, 502, 503, 504})


def segundos_de_espera(fallidos: int, retry_after: str | None = None) -> float | None:
    """La espera después de ``fallidos`` intentos, o ``None`` si ya no quedan.

    ``retry_after`` es lo que pide la API en ``Retry-After``. Solo se atiende si viene en
    segundos, y solo alarga la espera, hasta ``ESPERA_MAXIMA``.
    """
    if fallidos > len(ESPERAS):
        return None
    espera = ESPERAS[fallidos - 1]
    if retry_after is not None and retry_after.isdecimal():
        espera = max(espera, float(retry_after))
    return min(espera, ESPERA_MAXIMA)
