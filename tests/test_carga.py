"""La descarga por unidades: cada consulta se concilia y se comprueba por separado."""

import logging
import re

import duckdb
import pytest

from radar.extract import carga
from radar.extract.carga import ErrorDeCarga, descargar_contratos, descargar_dependiente

CONTRATOS, ADICIONES = "jbjy-vk9h", "cb9c-h8sn"
TODO_EL_DEPARTAMENTO = "departamento in('Atlántico')"


@pytest.fixture
def con():
    with duckdb.connect() as conexion:
        yield conexion


@pytest.fixture
def bajar_contratos(alcance, con, tmp_path):
    def _bajar(cliente, *, desde=2025, hasta=2025, completa=False):
        return descargar_contratos(
            con, cliente, alcance, tmp_path, desde=desde, hasta=hasta, completa=completa
        )

    return _bajar


def _filtros(api) -> list[str]:
    return [peticion.url.params["$where"] for peticion in api.peticiones]


def test_la_foto_completa_suma_todas_las_particiones(
    crear_api, filas_sinteticas, bajar_contratos, con
):
    contratos = filas_sinteticas["contratos"]
    contratos[0]["fecha_de_firma"] = ""
    contratos[1]["fecha_de_firma"] = "2016-01-01T00:00:00.000"
    cliente, api = crear_api()
    resumen = bajar_contratos(cliente, desde=2015, hasta=2026, completa=True)
    # 2015, 2016… 2026 y, al final, los que no tienen fecha de firma en ese rango.
    assert resumen.por_unidad == (0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 1)
    assert (resumen.filas, resumen.paginas, resumen.reintentos) == (3, 13, 0)
    assert resumen.peticiones == len(api.peticiones) == 27  # 13 × (conteo + página) + el total
    assert con.execute("SELECT count(*) FROM contratos_raw").fetchone()[0] == 3


def test_fila_de_otro_anio_falla(crear_api, bajar_contratos):
    """El conteo cuadra, pero una fila no es de la partición que se pidió."""
    cliente, api = crear_api()
    api.alterar_csv[CONTRATOS] = lambda texto: texto.replace("2025-03-04T", "2024-03-04T")
    with pytest.raises(ErrorDeCarga, match="contratos, Atlántico 2025"):
        bajar_contratos(cliente)


@pytest.mark.parametrize("cuenta", [2, 4])
def test_filas_de_menos_o_de_mas_fallan(crear_api, bajar_contratos, cuenta):
    cliente, _ = crear_api(conteos={CONTRATOS: cuenta})
    mensaje = f"contratos, Atlántico 2025: la API cuenta {cuenta} filas, pero se descargaron 3"
    with pytest.raises(ErrorDeCarga, match=mensaje):
        bajar_contratos(cliente)


def test_la_suma_debe_cuadrar_con_el_departamento(crear_api, bajar_contratos):
    cliente, _ = crear_api(conteos={(CONTRATOS, TODO_EL_DEPARTAMENTO): 99})
    with pytest.raises(ErrorDeCarga, match=r"contratos.*suman 3 filas.*99"):
        bajar_contratos(cliente, completa=True)


def test_un_solo_anio_no_se_compara_con_el_departamento(crear_api, bajar_contratos):
    cliente, api = crear_api(conteos={(CONTRATOS, TODO_EL_DEPARTAMENTO): 99})
    assert bajar_contratos(cliente).filas == 3
    assert TODO_EL_DEPARTAMENTO not in _filtros(api)


def test_ids_que_solo_difieren_en_espacios_son_repetidos(
    crear_api, filas_sinteticas, bajar_contratos
):
    """dbt recorta los espacios: para él, esas dos filas son el mismo contrato."""
    contratos = filas_sinteticas["contratos"]
    contratos[2]["id_contrato"] = contratos[0]["id_contrato"] + " "
    cliente, _ = crear_api()
    with pytest.raises(ErrorDeCarga, match="id_contrato"):
        bajar_contratos(cliente)


@pytest.mark.parametrize(
    "clave", [" ab", "ab ", "a b", "a\tb", "\u00a0", "a\u00a0b", "a\u2003b", "a\u0085b"]
)
def test_id_contrato_con_espacios_falla_aunque_sea_unico(
    crear_api, filas_sinteticas, bajar_contratos, clave
):
    filas_sinteticas["contratos"][0]["id_contrato"] = clave
    cliente, _ = crear_api()
    with pytest.raises(ErrorDeCarga) as error:
        bajar_contratos(cliente)
    assert (
        str(error.value)
        == "La tabla contratos tiene id_contrato nulo, vacío, con espacios o repetido."
    )


def test_dependiente_toma_los_ids_de_los_contratos(
    alcance, crear_api, bajar_contratos, con, tmp_path
):
    cliente, api = crear_api()
    bajar_contratos(cliente)
    api.peticiones.clear()
    resumen = descargar_dependiente(con, cliente, alcance, "adiciones", tmp_path, tam_lote=1)
    # Tres contratos, un lote cada uno; solo el segundo tiene adiciones.
    assert (resumen.por_unidad, resumen.filas, resumen.paginas) == ((0, 2, 0), 2, 3)
    assert resumen.peticiones == len(api.peticiones) == 6


def test_el_resumen_cuenta_los_reintentos(crear_api, bajar_contratos):
    cliente, api = crear_api()
    api.fallas[CONTRATOS] = [503, 502]
    resumen = bajar_contratos(cliente)
    assert (resumen.filas, resumen.peticiones, resumen.reintentos) == (3, 4, 2)


def test_cada_descarga_fija_la_version_de_la_fuente(crear_api, bajar_contratos, con):
    """La fuente puede cambiar entre dos descargas, pero no a mitad de una."""
    cliente, api = crear_api()
    api.versiones[CONTRATOS] = ["v1", "v1", "v2"]
    bajar_contratos(cliente)
    con.execute("DROP TABLE contratos_raw")
    assert bajar_contratos(cliente).filas == 3
    assert cliente.version(CONTRATOS) == "v2"


def test_el_avance_dice_paginas_filas_y_segundos(
    alcance, crear_api, bajar_contratos, con, tmp_path, caplog
):
    cliente, _ = crear_api()
    caplog.set_level(logging.INFO, logger="radar")
    bajar_contratos(cliente)
    descargar_dependiente(con, cliente, alcance, "adiciones", tmp_path, tam_lote=1)
    avance = [registro.getMessage() for registro in caplog.records]
    assert [re.sub(r"\d+,\d s$", "N s", mensaje) for mensaje in avance] == [
        "contratos: 1 partición",
        "contratos: 3 filas en 1 página, 2 peticiones, N s",
        "adiciones: 3 lotes de hasta 1 IDs",
        "adiciones: 2 filas en 3 páginas, 6 peticiones, N s",
    ]


def test_una_tabla_lenta_avisa_cada_medio_minuto(crear_api, bajar_contratos, monkeypatch, caplog):
    """Las particiones de contratos son pocas y grandes: en silencio, parecería colgada."""
    reloj = [0.0]

    def _tardar(texto: str) -> str:
        reloj[0] += 20
        return texto

    monkeypatch.setattr(carga.time, "perf_counter", lambda: reloj[0])
    cliente, api = crear_api()
    api.alterar_csv[CONTRATOS] = _tardar
    caplog.set_level(logging.INFO, logger="radar")
    bajar_contratos(cliente, desde=2016, hasta=2026, completa=True)
    avance = [registro.getMessage() for registro in caplog.records][1:-1]
    assert [mensaje.split(" particiones")[0] for mensaje in avance] == [
        f"contratos: {numero} de 12" for numero in (2, 4, 6, 8, 10)
    ]
    assert avance[-1] == "contratos: 10 de 12 particiones, 3 filas, 200,0 s"
