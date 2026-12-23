"""Los avisos y los errores: en el registro y, en GitHub, en la página de la corrida."""

from __future__ import annotations

import pytest

from radar import avisos, sal
from radar.export import parquet
from radar.extract import foto
from radar.publicacion import __main__ as publicacion


@pytest.mark.parametrize(
    ("mostrar", "en_github", "comienzo"),
    [
        (avisos.avisar, "true", "::warning::"),
        (avisos.avisar, "false", "Aviso: "),
        (avisos.avisar, None, "Aviso: "),
        (avisos.mostrar_error, "true", "::error::"),
        (avisos.mostrar_error, "false", "Error: "),
        (avisos.mostrar_error, None, "Error: "),
    ],
)
def test_en_github_sale_en_la_pagina_de_la_corrida(
    mostrar, en_github, comienzo, monkeypatch, capsys
):
    if en_github is not None:
        monkeypatch.setenv("GITHUB_ACTIONS", en_github)
    mostrar("falta un archivo")
    salida = capsys.readouterr()
    assert salida.err == f"{comienzo}falta un archivo\n"
    assert salida.out == ""  # lo que sale por ahí es la página misma, o lo lee otro paso


def test_github_corta_en_el_salto_de_linea_y_usa_el_porcentaje(monkeypatch, capsys):
    """Sin escaparlos se perdería el resto del mensaje."""
    texto = "cambió el 1,01 %\r\ny el tope es el 1 %"
    avisos.mostrar_error(texto)
    assert capsys.readouterr().err == f"Error: {texto}\n"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    avisos.mostrar_error(texto)
    assert capsys.readouterr().err == "::error::cambió el 1,01 %25%0D%0Ay el tope es el 1 %25\n"


@pytest.mark.parametrize(
    "comando",
    [
        pytest.param(lambda carpeta: sal.main(), id="sal"),
        pytest.param(
            lambda carpeta: foto.main(["--anio", "1999", "--raw", str(carpeta)]), id="extract"
        ),
        pytest.param(
            lambda carpeta: parquet.main(
                ["--base", str(carpeta / "no-existe.duckdb"), "--salida", str(carpeta)]
            ),
            id="export",
        ),
        pytest.param(
            lambda carpeta: publicacion.main(["--carpeta", str(carpeta), "publicar"]),
            id="publicacion",
        ),
    ],
)
def test_cada_comando_dice_en_la_pagina_por_que_fallo(comando, monkeypatch, tmp_path, capsys):
    """Si no, la página solo dice «Process completed with exit code 2»."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    for variable in ("SAL_SEUDONIMOS", "GITHUB_REF"):
        monkeypatch.delenv(variable, raising=False)
    assert comando(tmp_path) != 0
    assert capsys.readouterr().err.startswith("::error::")
