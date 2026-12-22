"""Cuánto se espera antes de repetir una petición que falló."""

import pytest

from radar.extract.reintentos import segundos_de_espera


def test_la_espera_crece_y_al_septimo_intento_se_acaba():
    assert [segundos_de_espera(n) for n in range(1, 8)] == [2, 4, 8, 16, 32, 60, None]


@pytest.mark.parametrize(
    ("fallidos", "retry_after", "espera"),
    [
        (1, "30", 30),  # la API pide más de lo que tocaba
        (5, "3", 32),  # pide menos: se mantiene la espera propia
        (1, "9999", 120),  # pide demasiado: hay un tope
    ],
)
def test_retry_after_alarga_la_espera_hasta_un_tope(fallidos, retry_after, espera):
    assert segundos_de_espera(fallidos, retry_after) == espera


@pytest.mark.parametrize("ilegible", ["Mon, 21 Dec 2026 08:41:11 GMT", "-5", "", "1.5"])
def test_retry_after_que_no_son_segundos_se_ignora(ilegible):
    assert segundos_de_espera(1, ilegible) == 2


def test_retry_after_no_agrega_intentos():
    assert segundos_de_espera(7, "30") is None
