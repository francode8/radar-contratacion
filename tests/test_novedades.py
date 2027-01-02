"""Las novedades entre dos fotos y lo que impide publicar (radar.publicacion.novedades).

Todo sale de Parquet inventados: dos carpetas, la del release anterior y la de la foto nueva.
"""

from __future__ import annotations

import re
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from fotos_inventadas import (
    AHORA,
    ANTES,
    contrato,
    escribir_foto,
    exportar_tabla,
    modificacion,
)
from radar.extract.carga import miles
from radar.publicacion import novedades as modulo
from radar.publicacion.novedades import (
    ErrorDeNovedades,
    Novedades,
    comparar,
    en_markdown,
    impedimentos,
)

SIN_INFORMACION = "-1"
TOPES_DE_HOY = dict(modulo.TOPES)


@pytest.fixture(autouse=True)
def topes_en_uno(monkeypatch):
    """Las pruebas del tope cuentan con el 1 %, así que subir uno no las daña."""
    for control in TOPES_DE_HOY:
        monkeypatch.setitem(modulo.TOPES, control, 1)


@pytest.fixture
def dos_fotos(tmp_path) -> tuple[Path, Path]:
    """Cuatro contratos antes y cinco ahora: cada cifra de las pruebas se puede contar a mano."""
    anterior = escribir_foto(
        tmp_path / "anterior",
        ANTES,
        [
            contrato(1, prioridad="Alta"),
            contrato(2, "b", valor="200"),
            contrato(3, "c", "Cerrado", "300", "Media"),
            contrato(4, "d", "Aprobado", "400", "Alta"),
        ],
        [modificacion(1), modificacion(2), modificacion(3)],
    )
    nueva = escribir_foto(
        tmp_path / "nueva",
        AHORA,
        [
            contrato(1, prioridad="Alta"),
            contrato(2, "b", "Terminado", "250", "Alta"),  # otro estado, y vale 50 más
            contrato(3, "z", "Cerrado", "300", "Solo en cifras"),  # lo cedieron: otra clave
            contrato(5, "e", "Aprobado", "50.60", "Baja"),
            contrato(6, "f", "Aprobado", "1000", "Alta"),
        ],
        [modificacion(2), modificacion(3), modificacion(4), modificacion(5)],
    )
    return anterior, nueva


def test_cuenta_lo_nuevo_lo_que_cambio_y_lo_que_ya_no_esta(dos_fotos):
    assert comparar(*dos_fotos) == Novedades(
        desde=ANTES,
        hasta=AHORA,
        contratos=5,
        nuevos=2,
        comunes=3,
        desaparecidos=1,
        otra_clave=1,
        otro_estado=1,
        valor_nuevos=Decimal("1050.60"),
        cambio_valor=Decimal("50.00"),
        estados=(("En ejecución", "Terminado", 1),),
        modificaciones_antes=3,
        modificaciones_nuevas=2,
        modificaciones_desaparecidas=1,
        altas_antes=2,
        altas_ahora=3,
    )


def test_la_misma_foto_no_trae_novedades(dos_fotos):
    _, nueva = dos_fotos
    novedades = comparar(nueva, nueva)
    assert (novedades.contratos, novedades.comunes, novedades.modificaciones_antes) == (5, 5, 4)
    assert novedades.nuevos == novedades.desaparecidos == 0
    assert novedades.otra_clave == novedades.otro_estado == 0
    assert novedades.valor_nuevos == novedades.cambio_valor == 0
    assert novedades.modificaciones_nuevas == novedades.modificaciones_desaparecidas == 0
    assert novedades.estados == ()
    assert impedimentos(novedades) == []


def test_una_columna_nueva_no_cambia_las_novedades(dos_fotos):
    """La primera foto con pesos constantes se compara con una que no los trae."""
    anterior, nueva = dos_fotos
    esperadas = comparar(anterior, nueva)
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE fct_contratos AS SELECT 1.5 AS valor_contrato_constante, "
            "false AS valor_extremo, * FROM read_parquet(?)",
            [str(nueva / "fct_contratos.parquet")],
        )
        exportar_tabla(con, "fct_contratos", nueva, AHORA)
    assert comparar(anterior, nueva) == esperadas


def test_una_foto_sin_modificaciones_se_compara_igual(tmp_path):
    """Los contratos de un solo año pueden no tener ninguna."""
    anterior = escribir_foto(tmp_path / "anterior", ANTES, [contrato(1)])
    nueva = escribir_foto(tmp_path / "nueva", AHORA, [contrato(1)], [modificacion(1)])
    novedades = comparar(anterior, nueva)
    assert (novedades.modificaciones_antes, novedades.modificaciones_nuevas) == (0, 1)
    assert impedimentos(novedades) == []


def test_pasar_de_sin_informacion_a_un_proveedor_no_es_otra_clave(tmp_path):
    """Un contrato que gana o pierde su proveedor no dice nada de la sal."""
    anterior = escribir_foto(
        tmp_path / "anterior", ANTES, [contrato(1, SIN_INFORMACION), contrato(2, "b")]
    )
    nueva = escribir_foto(
        tmp_path / "nueva", AHORA, [contrato(1, "a"), contrato(2, SIN_INFORMACION)]
    )
    assert comparar(anterior, nueva).otra_clave == 0


def test_los_cambios_de_estado_van_del_mas_frecuente_al_menos(tmp_path):
    antes = ["Aprobado", "Aprobado", "Cerrado", "Terminado", "Aprobado"]
    ahora = ["Cedido", "Cedido", "Modificado", "Cerrado", "Aprobado"]
    anterior = escribir_foto(
        tmp_path / "anterior", ANTES, [contrato(n, estado=e) for n, e in enumerate(antes)]
    )
    nueva = escribir_foto(
        tmp_path / "nueva", AHORA, [contrato(n, estado=e) for n, e in enumerate(ahora)]
    )
    novedades = comparar(anterior, nueva)
    assert novedades.estados == (
        ("Aprobado", "Cedido", 2),
        ("Cerrado", "Modificado", 1),
        ("Terminado", "Cerrado", 1),
    )
    assert novedades.otro_estado == 4


def test_un_estado_vacio_tambien_cuenta(tmp_path):
    anterior = escribir_foto(tmp_path / "anterior", ANTES, [contrato(1, estado=None)])
    nueva = escribir_foto(tmp_path / "nueva", AHORA, [contrato(1)])
    novedades = comparar(anterior, nueva)
    assert novedades.estados == (("Sin información", "En ejecución", 1),)
    assert novedades.otro_estado == 1


def _fotos_con_claves_cambiadas(carpeta: Path, cambian: int) -> tuple[Path, Path]:
    """Diez mil contratos en las dos fotos, y ``cambian`` con otra clave. En SQL, por rapidez."""
    fotos = []
    for nombre, dia, desde in (("anterior", ANTES, 10_000), ("nueva", AHORA, 10_000 - cambian)):
        foto = escribir_foto(carpeta / nombre, dia, [])
        with duckdb.connect() as con:
            con.execute(
                f"""
                COPY (
                    SELECT
                        'CO1.PCCNTR.' || n AS id_contrato,
                        CASE WHEN n < {desde} THEN 'k' ELSE 'otra' END || n AS proveedor_key,
                        'En ejecución' AS estado_contrato,
                        100::DECIMAL(18,2) AS valor_contrato,
                        DATE '{dia}' AS fecha_extraccion
                    FROM range(10_000) AS t(n)
                ) TO '{foto / "fct_contratos.parquet"}' (FORMAT parquet)
                """
            )
        fotos.append(foto)
    return fotos[0], fotos[1]


def test_otra_sal_impide_publicar(tmp_path):
    """Con otra sal cambian todas las claves, también las de las empresas (ADR-005)."""
    novedades = comparar(*_fotos_con_claves_cambiadas(tmp_path, cambian=10_000))
    (motivo,) = impedimentos(novedades)
    assert "10.000 de 10.000" in motivo
    assert "SAL_SEUDONIMOS" in motivo


def test_unas_cesiones_no_impiden_publicar(tmp_path):
    """Una cesión cambia el proveedor. En la peor semana de siete años tocaron 28 contratos."""
    novedades = comparar(*_fotos_con_claves_cambiadas(tmp_path, cambian=29))
    assert novedades.otra_clave == 29
    assert impedimentos(novedades) == []


SIN_CAMBIOS = Novedades(
    desde=ANTES,
    hasta=AHORA,
    contratos=10_000,
    nuevos=0,
    comunes=10_000,
    desaparecidos=0,
    otra_clave=0,
    otro_estado=0,
    valor_nuevos=Decimal(0),
    cambio_valor=Decimal(0),
    estados=(),
    modificaciones_antes=10_000,
    modificaciones_nuevas=0,
    modificaciones_desaparecidas=0,
    altas_antes=1_000,
    altas_ahora=1_000,
)


def test_los_topes_de_hoy():
    """Subir uno es una decisión, y se cambia también aquí. docs/operacion.md dice cuándo."""
    assert TOPES_DE_HOY == {"claves": 1, "contratos": 1, "modificaciones": 1}


@pytest.mark.parametrize(
    ("cambios", "palabra"),
    [
        pytest.param(lambda n: {"otra_clave": n}, "clave", id="claves"),
        # De los 10.000 que había, n ya no están: los que siguen son los demás.
        pytest.param(
            lambda n: {"desaparecidos": n, "comunes": 10_000 - n}, "contratos", id="contratos"
        ),
        pytest.param(
            lambda n: {"modificaciones_desaparecidas": n}, "modificaciones", id="modificaciones"
        ),
    ],
)
def test_el_tope_es_exacto(cambios, palabra):
    """El 1 % justo pasa; uno más, no."""
    assert impedimentos(replace(SIN_CAMBIOS, **cambios(100))) == []
    (motivo,) = impedimentos(replace(SIN_CAMBIOS, **cambios(101)))
    assert "101 de 10.000" in motivo
    assert "1,01 %" in motivo
    assert palabra in motivo


@pytest.mark.parametrize(
    "cambios",
    [
        pytest.param({"otra_clave": 101}, id="claves"),
        pytest.param({"desaparecidos": 101, "comunes": 9_899}, id="contratos"),
        pytest.param({"modificaciones_desaparecidas": 101}, id="modificaciones"),
    ],
)
def test_lo_que_llega_nuevo_no_tapa_lo_que_falta(cambios):
    """El 1 % es de lo que ya estaba. Contra la foto nueva, que creció al doble, sería la mitad."""
    crecio = {"contratos": 20_000, "nuevos": 10_000, "modificaciones_nuevas": 10_000}
    (motivo,) = impedimentos(replace(SIN_CAMBIOS, **crecio, **cambios))
    assert "101 de 10.000" in motivo


TODO_CAMBIO = replace(
    SIN_CAMBIOS,
    comunes=9_800,
    desaparecidos=200,
    otra_clave=200,
    modificaciones_desaparecidas=200,
)


def test_si_hay_varios_motivos_los_dice_todos():
    assert len(impedimentos(TODO_CAMBIO)) == 3


@pytest.mark.parametrize(
    ("control", "palabra"),
    [
        ("claves", "SAL_SEUDONIMOS"),
        ("contratos", "contratos de la foto anterior"),
        ("modificaciones", "modificaciones de la foto anterior"),
    ],
)
def test_aceptar_un_caso_no_afloja_los_otros(control, palabra, monkeypatch):
    """Si la fuente retira contratos de verdad, solo ese tope sube: la sal se sigue mirando."""
    assert [palabra in motivo for motivo in impedimentos(TODO_CAMBIO)].count(True) == 1
    monkeypatch.setitem(modulo.TOPES, control, 5)
    quedan = impedimentos(TODO_CAMBIO)
    assert len(quedan) == 2
    assert not [motivo for motivo in quedan if palabra in motivo]


def test_el_texto_solo_trae_conteos(dos_fotos):
    """Va en un release público y en la página de la corrida: ni contratos ni proveedores."""
    texto = en_markdown(comparar(*dos_fotos))
    assert "CO1." not in texto
    assert not re.search(r"[0-9a-f]{32}", texto)
    for cifra in ("2026-12-21", "2026-12-28", "$1.051", "$50"):
        assert cifra in texto
    assert "En ejecución" in texto and "Terminado" in texto


def test_si_los_contratos_valen_menos_el_texto_lo_dice():
    assert "-$1.234" in en_markdown(replace(SIN_CAMBIOS, cambio_valor=Decimal("-1234.40")))


def test_el_texto_no_afirma_mas_de_lo_que_dicen_los_archivos():
    """Una clave también cambia si la fuente corrige un documento, y una modificación deja de estar
    publicada si la cancelan: eso no prueba otro proveedor ni que ya no esté en la fuente."""
    texto = en_markdown(replace(SIN_CAMBIOS, otra_clave=7, modificaciones_desaparecidas=8))
    assert "| Contratos con otra clave de proveedor | 7 |" in texto
    assert "| Modificaciones que ya no figuran como publicadas | 8 |" in texto


def test_el_texto_dice_que_es_una_novedad_y_que_no():
    texto = en_markdown(SIN_CAMBIOS)
    assert "no estaba en la foto anterior" in texto
    assert "no es una alerta" in texto


# --- Las alertas -------------------------------------------------------------------------------

CAMBIARON_MUCHO = "más del 30 %"


def test_la_primera_semana_con_alertas_se_compara_con_una_sin_ellas(tmp_path):
    """La foto anterior es de antes de la F8. No hay con qué comparar, y no es que hubiera cero."""
    anterior = escribir_foto(tmp_path / "anterior", ANTES, [contrato(1)], con_alertas=False)
    nueva = escribir_foto(
        tmp_path / "nueva", AHORA, [contrato(1, prioridad="Alta"), contrato(2, prioridad="Alta")]
    )
    novedades = comparar(anterior, nueva)
    assert (novedades.altas_antes, novedades.altas_ahora) == (None, 2)
    assert impedimentos(novedades) == []
    texto = en_markdown(novedades)
    assert "| Contratos en prioridad Alta | 2 | la foto anterior no la traía |" in texto
    assert CAMBIARON_MUCHO not in texto


def test_si_ninguna_foto_trae_alertas_no_se_habla_de_ellas(tmp_path):
    foto = escribir_foto(tmp_path / "foto", ANTES, [contrato(1)], con_alertas=False)
    novedades = comparar(foto, foto)
    assert (novedades.altas_antes, novedades.altas_ahora) == (None, None)
    assert "prioridad Alta" not in en_markdown(novedades)


def test_el_texto_dice_cuantas_altas_habia_y_cuantas_hay():
    texto = en_markdown(replace(SIN_CAMBIOS, altas_ahora=1_020))
    assert "| Contratos en prioridad Alta | 1.020 | eran 1.000 |" in texto
    assert "no que haya algo mal" in texto


@pytest.mark.parametrize(
    ("antes", "ahora", "avisa"),
    [
        (1_000, 1_300, False),
        (1_000, 1_301, True),
        (1_000, 700, False),
        (1_000, 699, True),
        (1_000, 1_000, False),
        (0, 1, True),
        (0, 0, False),
        (1, 0, True),
    ],
)
def test_avisa_si_las_altas_cambian_mas_de_30(antes, ahora, avisa):
    """El 30 % justo no. Es un aviso para quien revisa: nunca impide publicar."""
    novedades = replace(SIN_CAMBIOS, altas_antes=antes, altas_ahora=ahora)
    texto = en_markdown(novedades)
    assert (CAMBIARON_MUCHO in texto) is avisa
    if avisa:
        assert f"de {miles(antes)} a {miles(ahora)}" in texto
        assert "docs/operacion.md" in texto
    assert impedimentos(novedades) == []


def test_un_error_de_duckdb_no_muestra_los_datos(tmp_path):
    """DuckDB escribe en el error el valor que no pudo leer, y el registro es público."""
    anterior = escribir_foto(tmp_path / "anterior", ANTES, [contrato(1)])
    nueva = escribir_foto(tmp_path / "nueva", AHORA, [contrato(1, "Persona Ficticia Uno")])
    # Con la clave como número en una de las dos, DuckDB intenta convertir la otra.
    with duckdb.connect() as con:
        archivo = anterior / "fct_contratos.parquet"
        con.execute(f"CREATE TABLE c AS SELECT * REPLACE (7 AS proveedor_key) FROM '{archivo}'")
        con.execute(f"COPY c TO '{archivo}' (FORMAT parquet)")
        with pytest.raises(duckdb.Error, match="Persona Ficticia Uno"):
            con.execute(
                f"SELECT count(*) FROM '{archivo}' AS a, '{nueva}/fct_contratos.parquet' AS b "
                "WHERE a.proveedor_key <> b.proveedor_key"
            ).fetchone()
    with pytest.raises(ErrorDeNovedades) as error:
        comparar(anterior, nueva)
    assert "ConversionException" in str(error.value)
    assert "Ficticia" not in str(error.value)
    assert error.value.__cause__ is None and error.value.__suppress_context__


def test_si_falta_un_archivo_lo_dice(tmp_path):
    foto = escribir_foto(tmp_path / "foto", ANTES, [contrato(1)])
    (foto / "fct_modificaciones.parquet").unlink()
    with pytest.raises(ErrorDeNovedades, match="IOException"):
        comparar(foto, foto)
