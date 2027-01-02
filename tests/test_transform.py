"""Pruebas del proyecto dbt (``transform/``): corren ``dbt build`` de verdad, sin internet.

Los Parquet crudos se escriben en ``tmp_path`` con el extractor y la API falsa, o directo con
DuckDB cuando hace falta algo que el extractor no dejaría pasar (un ``id_contrato`` repetido).
"""

import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml

from conftest import RAIZ
from muestra_sintetica import (
    MUESTRA,
    adicion,
    contrato,
    escribir_raw,
    modificacion,
    proceso,
    proveedor,
)
from radar.extract.foto import extraer_foto

DIA = date(2026, 12, 21)
COLUMNAS_MART = (
    "mes, departamento, modalidad_de_contratacion, contratos, valor_contratos, fecha_extraccion"
)


def _carpetas(tmp_path: Path) -> tuple[Path, Path]:
    base = tmp_path / "carpeta con tildes ó"
    return base / "raw", base / "warehouse" / "radar.duckdb"


def _extraer(alcance, crear_api, raw: Path, anio: int | None = 2025, **opciones) -> None:
    cliente, _ = crear_api(**opciones)
    extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA, anio=anio)


def _escribir_raw(raw: Path, dia: str, filas: list[dict[str, str]], columnas: list[str]) -> None:
    """Un Parquet crudo de solo texto, como los del extractor, en la partición de ``dia``."""
    archivo = raw / "contratos" / f"fecha_extraccion={dia}" / "contratos_2025.parquet"
    archivo.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as con:
        con.execute("CREATE TABLE t (" + ", ".join(f'"{c}" VARCHAR' for c in columnas) + ")")
        marcas = ", ".join("?" for _ in columnas)
        con.executemany(
            f"INSERT INTO t VALUES ({marcas})", [[fila.get(c) for c in columnas] for fila in filas]
        )
        con.execute("COPY t TO ? (FORMAT parquet)", [str(archivo)])


def _mart(warehouse: Path) -> list[tuple]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(
            f"SELECT {COLUMNAS_MART} FROM main.mart_contratos_mensual ORDER BY mes"
        ).fetchall()


def _con_estado(resultado, *estados: str) -> set[str]:
    """Los nodos que terminaron así; si dbt ni siquiera corrió, su excepción."""
    if resultado.result is None:
        return {f"dbt no corrió: {resultado.exception}"}
    return {r.node.name for r in resultado.result.results if str(r.status) in estados}


def _fallidas(resultado) -> set[str]:
    return _con_estado(resultado, "fail", "error")


@pytest.mark.parametrize("variable", ["RADAR_RAW", "RADAR_WAREHOUSE"])
def test_dbt_con_variable_vacia_usa_la_ruta_por_defecto(
    alcance, crear_api, correr_dbt, tmp_path, monkeypatch, variable
):
    monkeypatch.chdir(tmp_path)
    raw = tmp_path / "data" / "raw"
    warehouse = tmp_path / "data" / "warehouse" / "radar.duckdb"
    warehouse.parent.mkdir(parents=True)
    _extraer(alcance, crear_api, raw)
    resultado = correr_dbt(
        "" if variable == "RADAR_RAW" else raw,
        "" if variable == "RADAR_WAREHOUSE" else warehouse,
    )
    assert resultado.success, _fallidas(resultado)
    assert warehouse.is_file()
    assert len(_mart(warehouse)) == 3


def test_el_mart_agrega_por_mes_de_firma(alcance, crear_api, correr_dbt, tmp_path):
    raw, warehouse = _carpetas(tmp_path)
    _extraer(alcance, crear_api, raw)
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)
    # La firma del 31 de diciembre a las 23:59:59.900 cae en diciembre, no en enero.
    assert _mart(warehouse) == [
        (date(2025, 3, 1), "Atlántico", "Contratación directa", 1, Decimal("15000000.00"), DIA),
        (date(2025, 6, 1), "Atlántico", "Mínima cuantía", 1, Decimal("0.00"), DIA),
        (
            date(2025, 12, 1),
            "Atlántico",
            "Licitación pública Obra Publica",
            1,
            Decimal("850000000.00"),
            DIA,
        ),
    ]


def test_el_mart_suma_los_contratos_del_mismo_grupo(
    alcance, crear_api, correr_dbt, filas_sinteticas, tmp_path
):
    # Otro contrato directo en marzo, con centavos y firmado en el último instante del mes.
    otro = {
        "id_contrato": "CO1.PCCNTR.1000004",
        "nit_entidad": "890000001",
        "codigo_entidad": "70000001",
        "departamento": "Atlántico",
        "modalidad_de_contratacion": "Contratación directa",
        "fecha_de_firma": "2025-03-31T23:59:59.999",
        "valor_del_contrato": "1000000.50",
    }
    raw, warehouse = _carpetas(tmp_path)
    _extraer(alcance, crear_api, raw, filas={"contratos": [*filas_sinteticas["contratos"], otro]})
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)
    marzo = _mart(warehouse)[0]
    assert marzo == (
        date(2025, 3, 1),
        "Atlántico",
        "Contratación directa",
        2,
        Decimal("16000000.50"),
        DIA,
    )
    assert len(_mart(warehouse)) == 3


def test_el_mart_usa_solo_la_ultima_extraccion(alcance, crear_api, correr_dbt, tmp_path):
    raw, warehouse = _carpetas(tmp_path)
    # Una extracción vieja, con otro contrato y sin la columna valor_del_contrato.
    viejo = {
        "id_contrato": "CO1.PCCNTR.1999999",
        "departamento": "Atlántico",
        "modalidad_de_contratacion": "Contratación directa",
        "fecha_de_firma": "2025-01-15T00:00:00.000",
    }
    _escribir_raw(raw, "2026-01-01", [viejo], list(viejo))
    _extraer(alcance, crear_api, raw)
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)
    mart = _mart(warehouse)
    assert sum(fila[3] for fila in mart) == 3
    assert {fila[0] for fila in mart} == {date(2025, 3, 1), date(2025, 6, 1), date(2025, 12, 1)}
    assert {fila[5] for fila in mart} == {DIA}


def test_un_contrato_sin_firma_queda_en_staging_y_no_en_el_mart(
    alcance, crear_api, correr_dbt, filas_sinteticas, tmp_path
):
    """La foto completa trae contratos sin fecha de firma, y el mart agrupa por mes de firma."""
    sin_firma = {
        "id_contrato": "CO1.PCCNTR.1000004",
        "departamento": "Atlántico",
        "modalidad_de_contratacion": "Contratación directa",
        "valor_del_contrato": "1000000",
    }
    contratos = [*filas_sinteticas["contratos"], sin_firma]
    raw, warehouse = _carpetas(tmp_path)
    _extraer(alcance, crear_api, raw, anio=None, filas={"contratos": contratos})
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)
    with duckdb.connect(str(warehouse), read_only=True) as con:
        en_staging = con.execute(
            "SELECT count(*), count(fecha_de_firma) FROM main.stg_secop__contratos"
        ).fetchone()
    assert en_staging == (4, 3)
    mart = _mart(warehouse)
    assert sum(fila[3] for fila in mart) == 3
    assert sum(fila[4] for fila in mart) == Decimal("865000000.00")
    assert None not in {fila[0] for fila in mart}


def test_una_fecha_de_firma_que_no_convierte_detiene_el_build(
    correr_dbt, filas_sinteticas, tmp_path
):
    """Sin fecha es un caso conocido; una fecha que no se entiende, no: saldría del mart."""
    contratos = filas_sinteticas["contratos"]
    contratos[2]["fecha_de_firma"] = "marzo 4"
    raw, warehouse = _carpetas(tmp_path)
    escribir_raw(raw, {"contratos": contratos})
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert _fallidas(resultado) == {"source_convierte_secop_contratos_fecha_de_firma__fecha"}


def test_un_valor_escrito_que_no_convierte_detiene_el_build(correr_dbt, tmp_path):
    """Quedaría nulo en el staging, y nadie sabría que la fuente cambió su forma de escribir."""
    filas = {
        "contratos": [
            contrato(
                1,
                es_pyme="Tal vez",
                valor_facturado="5 millones",
                dias_adicionados="30.5",
                nit_entidad="890000001.0",
            ),
            contrato(2, duraci_n_del_contrato="1.5 Mes(es)", nit_entidad="89O000001"),
            contrato(
                3,
                duraci_n_del_contrato="6 Lustro(s)",
                fecha_de_firma="2025-04-01T01:00:00Z",
                nit_entidad="8.90000001E8",
            ),
            contrato(4, duraci_n_del_contrato="1 000 Dia(s)", dias_adicionados="30.0000001"),
            contrato(5, duraci_n_del_contrato="3 Mes(es) 2 Dia(s)", dias_adicionados="1.9999999"),
            contrato(
                6, duraci_n_del_contrato="diez Dia(s)", dias_adicionados="9223372036854775808"
            ),
            contrato(7, duraci_n_del_contrato="Dia(s)"),
        ],
        "procesos": [
            proceso(1, nit_entidad="890000001.0"),
            proceso(2, nit_entidad="s/n"),
            proceso(3, precio_base="caro", nit_entidad="8.90000001E8"),
        ],
        "adiciones": [adicion(1, del_contrato=1, fecharegistro="ayer")],
        "modificaciones": [
            modificacion(
                1,
                del_contrato=1,
                valor_modificacion="el doble",
                fecha_version="2025-05-29T18:13:44-05:00",
            )
        ],
        "proveedores": [proveedor(1, espyme="Tal vez")],
    }
    raw, warehouse = _carpetas(tmp_path)
    escribir_raw(raw, filas)
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert _fallidas(resultado) == {
        f"source_convierte_secop_{columna}"
        for columna in (
            "contratos_es_pyme__si_no",
            "contratos_fecha_de_firma__fecha",
            "contratos_valor_facturado__monto",
            "contratos_dias_adicionados__entero",
            "contratos_duraci_n_del_contrato__duracion",
            "contratos_duraci_n_del_contrato__unidad_de_duracion",
            "contratos_nit_entidad__nit",
            "procesos_nit_entidad__nit",
            "procesos_precio_base__monto",
            "adiciones_fecharegistro__fecha",
            "modificaciones_fecha_version__fecha",
            "modificaciones_valor_modificacion__monto_grande",
            "proveedores_espyme__si_no",
        )
    }
    assert not _con_estado(resultado, "error")
    rechazos = {r.node.name: r.failures for r in resultado.result if str(r.status) == "fail"}
    assert rechazos["source_convierte_secop_contratos_nit_entidad__nit"] == 3
    assert rechazos["source_convierte_secop_procesos_nit_entidad__nit"] == 3
    duracion = "source_convierte_secop_contratos_duraci_n_del_contrato"
    assert rechazos[f"{duracion}__duracion"] == 5
    assert rechazos[f"{duracion}__unidad_de_duracion"] == 5
    assert rechazos["source_convierte_secop_contratos_dias_adicionados__entero"] == 4


def test_una_fecha_mala_de_una_extraccion_vieja_no_detiene_el_build(
    correr_dbt, filas_sinteticas, tmp_path
):
    """La fuente la corrigió: solo cuenta lo que trae la extracción más reciente."""
    primero, *otros = filas_sinteticas["contratos"]
    raw, warehouse = _carpetas(tmp_path)
    ayer = {
        "contratos": [{**primero, "fecha_de_firma": "31/12/2025"}],
        "adiciones": [adicion(1, 1, fecharegistro="ayer")],
    }
    escribir_raw(raw, ayer, "2026-12-20")
    escribir_raw(raw, {"contratos": [{**primero, "fecha_de_firma": None}, *otros]}, "2026-12-21")
    resultado = correr_dbt(raw, warehouse)
    assert resultado.success, _fallidas(resultado)


def test_una_clave_repetida_o_vacia_detiene_el_build(correr_dbt, tmp_path):
    """Una clave repetida duplicaría cada suma que cruce esa tabla. En las cinco tablas."""
    sin_clave = {"id_contrato": "No Definido"}
    filas = {
        "contratos": [contrato(1), contrato(1), contrato(2, **sin_clave)],
        "procesos": [proceso(1), proceso(1), proceso(2, id_del_proceso="")],
        "adiciones": [
            adicion(1, del_contrato=1),
            adicion(1, del_contrato=1),
            adicion(2, del_contrato=1, identificador="", **sin_clave),
        ],
        "modificaciones": [
            modificacion(1, del_contrato=1),
            modificacion(1, del_contrato=1),
            modificacion(2, 1, identificador="", identificador_modificacion="", **sin_clave),
        ],
        # Un proveedor repetido no detiene: el staging deja uno y la regla N03 cuenta el otro.
        "proveedores": [proveedor(1), proveedor(1), proveedor(2, codigo="No Definido")],
    }
    raw, warehouse = _carpetas(tmp_path)
    escribir_raw(raw, filas)
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    unicas = {
        "contratos_id_contrato",
        "procesos_id_del_proceso",
        "adiciones_identificador",
        "modificaciones_identificador",
        "modificaciones_identificador_modificacion",
    }
    escritas = {
        *unicas,
        "adiciones_id_contrato",
        "modificaciones_id_contrato",
        "proveedores_codigo_proveedor",
    }
    assert _fallidas(resultado) == {
        *(f"unique_stg_secop__{columna}" for columna in unicas),
        *(f"not_null_stg_secop__{columna}" for columna in escritas),
    }


def test_una_adicion_sin_contrato_detiene_el_build(correr_dbt, tmp_path):
    """Se bajan a partir de los contratos: si uno falta, la descarga quedó incompleta."""
    raw, warehouse = _carpetas(tmp_path)
    escribir_raw(
        raw,
        {
            "contratos": [contrato(1)],
            "procesos": [proceso(1)],
            "adiciones": [adicion(1, del_contrato=2)],
            "modificaciones": [modificacion(1, del_contrato=2)],
            "proveedores": [proveedor(1)],
        },
    )
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert _fallidas(resultado) == {"adiciones_con_contrato", "modificaciones_con_contrato"}


def test_fotos_de_distinta_fecha_detienen_el_build(correr_dbt, tmp_path):
    """Con contratos de hoy y adiciones de ayer, los cruces no dirían la verdad."""
    raw, warehouse = _carpetas(tmp_path)
    filas = {
        "contratos": [contrato(1)],
        "procesos": [proceso(1)],
        "adiciones": [adicion(1, del_contrato=1)],
        "modificaciones": [modificacion(1, del_contrato=1)],
        "proveedores": [proveedor(1)],
    }
    escribir_raw(raw, filas, "2026-12-20")
    escribir_raw(raw, filas, "2026-12-21")
    shutil.rmtree(raw / "adiciones" / "fecha_extraccion=2026-12-21")
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert _fallidas(resultado) == {"foto_de_una_sola_fecha"}


def test_un_archivo_vacio_mas_nuevo_detiene_el_build(build_sintetico, correr_dbt, tmp_path):
    raw, warehouse = _carpetas(tmp_path)
    # Solo la carpeta que contiene el Parquet da la fecha.
    raw = raw / "copia_fecha_extraccion=2026-12-21"
    escribir_raw(raw, {"contratos": [contrato(1)]})
    nueva = raw / "adiciones" / "fecha_extraccion=2026-12-22"
    shutil.copytree(raw / "adiciones" / "fecha_extraccion=2026-12-21", nueva)
    warehouse.parent.mkdir(parents=True)
    shutil.copy2(build_sintetico.warehouse, warehouse)
    resultado = correr_dbt(raw, warehouse, "test", "--select", "foto_de_una_sola_fecha")
    assert _fallidas(resultado) == {"foto_de_una_sola_fecha"}


def test_una_modalidad_nueva_detiene_la_publicacion(correr_dbt, tmp_path):
    """En el staging solo avisa. En el mart detiene: Power BI la mostraría sin que nadie la vea."""
    contratos = [
        contrato(1, modalidad_de_contratacion="Una modalidad nueva"),
        contrato(2, codigo_entidad="70000002", departamento="Un departamento lejano"),
        contrato(3, modalidad_de_contratacion="No Definido"),
    ]
    raw, warehouse = _carpetas(tmp_path)
    escribir_raw(
        raw,
        {
            "contratos": contratos,
            "procesos": [proceso(numero) for numero in (1, 2, 3)],
            "proveedores": [proveedor(1)],
        },
    )
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert _fallidas(resultado) == {"mart_modalidad_conocida", "mart_departamento_de_la_region"}
    assert _con_estado(resultado, "warn") == {"contratos_modalidad_conocida"}


def test_la_guarda_del_mart_usa_los_departamentos_de_la_region(alcance):
    archivo = RAIZ / "transform" / "models" / "marts" / "_marts__models.yml"
    (mart,) = (
        modelo
        for modelo in yaml.safe_load(archivo.read_text(encoding="utf-8"))["models"]
        if modelo["name"] == "mart_contratos_mensual"
    )
    (departamento,) = (c for c in mart["columns"] if c["name"] == "departamento")
    (valores,) = (
        prueba["accepted_values"]["arguments"]["values"]
        for prueba in departamento["data_tests"]
        if "accepted_values" in prueba
    )
    assert valores == list(alcance.region_caribe)


def test_lo_que_avisa_no_detiene(build_sintetico):
    """La muestra trae un caso de cada aviso, y aun así el build termina bien."""
    avisos = {nodo for nodo, estado in build_sintetico.estados.items() if estado == "warn"}
    assert avisos == {
        "contratos_modalidad_conocida",
        "contratos_causal_conocida",
        "contratos_estado_conocido",
        "contratos_tipo_de_documento_conocido",
        "contratos_clase_con_nombre",
        "contratos_proveedor_registrado",
        "contratos_con_proceso",
        "contratos_valor_positivo",
        "contratos_fechas_en_rango",
        "entidades_sin_cambios",
        "procesos_modalidad_conocida",
        "procesos_fase_conocida",
        "adiciones_tipo_conocido",
        "modificaciones_estado_conocido",
        "proveedores_tipo_conocido",
    }


def test_cada_contrato_encuentra_su_proceso(build_sintetico):
    """El portafolio puede tener varios procesos: el del contrato es el que comparte su aviso."""
    with duckdb.connect(str(build_sintetico.warehouse), read_only=True) as con:
        filas = con.execute(
            "SELECT id_contrato, id_del_proceso, cruce FROM main.int_contratos__proceso "
            "WHERE id_contrato BETWEEN 'CO1.PCCNTR.1000010' AND 'CO1.PCCNTR.1000013' ORDER BY 1"
        ).fetchall()
        contratos, unidos = con.execute(
            "SELECT count(*), count(DISTINCT id_contrato) FROM main.int_contratos__proceso"
        ).fetchone()
    assert filas == [
        ("CO1.PCCNTR.1000010", "CO1.REQ.3000010", "por aviso"),
        ("CO1.PCCNTR.1000011", "CO1.REQ.3000011", "por proceso único"),
        ("CO1.PCCNTR.1000012", None, "ambiguo"),
        ("CO1.PCCNTR.1000013", None, "sin proceso"),
    ]
    assert contratos == unidos == len(MUESTRA["contratos"])


def test_dos_procesos_con_el_mismo_aviso_quedan_ambiguos(correr_dbt, tmp_path):
    """Escoger uno sería adivinar: si dos comparten el aviso del contrato, no se une a ninguno."""
    raw, warehouse = _carpetas(tmp_path)
    warehouse.parent.mkdir(parents=True)
    procesos = [proceso(1), proceso(1, id_del_proceso="CO1.REQ.2999999")]
    escribir_raw(raw, {"contratos": [contrato(1)], "procesos": procesos})
    seleccion = ("--select", "+int_contratos__proceso", "--exclude-resource-type", "test")
    resultado = correr_dbt(raw, warehouse, "build", *seleccion)
    assert resultado.success, _fallidas(resultado)
    with duckdb.connect(str(warehouse), read_only=True) as con:
        filas = con.execute(
            "SELECT id_del_proceso, cruce FROM main.int_contratos__proceso"
        ).fetchall()
    assert filas == [(None, "ambiguo")]


def test_la_muestra_deja_una_alerta(build_sintetico):
    """Sin ninguna, el CI probaría ``fct_alertas`` vacía, y todas sus pruebas pasarían."""
    with duckdb.connect(str(build_sintetico.warehouse), read_only=True) as con:
        alertas = con.execute("SELECT id_contrato, regla_key FROM main.fct_alertas").fetchall()
    assert alertas == [("CO1.PCCNTR.1000002", "R03-1")]


def test_el_mart_separa_modalidades_y_cuenta_valores_iguales(build_sintetico):
    """Dos contratos del mismo valor son dos contratos, y cada modalidad tiene su fila."""
    junio = [fila[1:5] for fila in _mart(build_sintetico.warehouse) if fila[0] == date(2025, 6, 1)]
    assert sorted(junio) == [
        ("Atlántico", "Contratación directa", 2, Decimal("30000000.00")),
        ("Atlántico", "Mínima cuantía", 1, Decimal("15000000.00")),
    ]


@pytest.mark.parametrize(
    ("dano", "fallan"),
    [
        (
            "INSERT INTO main.mart_contratos_mensual FROM main.mart_contratos_mensual LIMIT 1",
            {
                "mart_contratos_mensual_grano_unico",
                "mart_contratos_mensual_concilia_con_staging",
            },
        ),
        (
            "DELETE FROM main.mart_contratos_mensual WHERE mes = DATE '2025-12-01'",
            {"mart_contratos_mensual_concilia_con_staging"},
        ),
        (
            "UPDATE main.mart_contratos_mensual SET valor_contratos = valor_contratos + 1 "
            "WHERE mes = DATE '2025-06-01' AND contratos = 1",
            {"mart_contratos_mensual_concilia_con_staging"},
        ),
        (
            "UPDATE main.mart_contratos_mensual SET valor_contratos = valor_contratos "
            "+ CASE WHEN modalidad_de_contratacion = 'Mínima cuantía' THEN 1 ELSE -1 END "
            "WHERE mes = DATE '2025-06-01'",
            {"mart_contratos_mensual_concilia_con_staging"},
        ),
    ],
    ids=["fila repetida", "falta un mes", "un peso de más", "un peso entre modalidades"],
)
def test_las_pruebas_del_mart_detectan_el_dano(build_sintetico, correr_dbt, tmp_path, dano, fallan):
    warehouse = tmp_path / build_sintetico.warehouse.name
    shutil.copy2(build_sintetico.warehouse, warehouse)
    with duckdb.connect(str(warehouse)) as con:
        con.execute(dano)
    resultado = correr_dbt(
        build_sintetico.raw, warehouse, "test", "--select", "mart_contratos_mensual"
    )
    assert not resultado.success
    assert fallan <= _fallidas(resultado)


def test_un_valor_que_no_convierte_detiene_el_build(
    alcance, crear_api, correr_dbt, filas_sinteticas, tmp_path
):
    contratos = filas_sinteticas["contratos"]
    contratos[2]["valor_del_contrato"] = "No Definido"
    raw, warehouse = _carpetas(tmp_path)
    _extraer(alcance, crear_api, raw, filas={"contratos": contratos})
    resultado = correr_dbt(raw, warehouse)
    assert not resultado.success
    assert "not_null_stg_secop__contratos_valor_del_contrato" in _fallidas(resultado)
