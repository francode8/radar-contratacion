"""Las consultas de ``sql/exploracion/`` corren sobre datos sintéticos y sus vistas tipan bien."""

from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from radar.exploracion.consultas import ejecutar, leer_consultas
from radar.exploracion.muestra import descargar_muestra

CARPETA = Path(__file__).resolve().parents[1] / "sql" / "exploracion"
ARCHIVOS = sorted(CARPETA.glob("*.sql"))


def _consultas(archivo: Path):
    return leer_consultas(archivo.read_text(encoding="utf-8"))


def test_estan_los_once_archivos_y_tipos_va_primero():
    assert len(ARCHIVOS) == 11
    assert ARCHIVOS[0].name == "00_tipos.sql"


@pytest.mark.parametrize("archivo", ARCHIVOS, ids=lambda archivo: archivo.name)
def test_cada_archivo_tiene_consultas_con_titulo(archivo):
    titulos = [consulta.titulo for consulta in _consultas(archivo)]
    assert titulos
    assert len(set(titulos)) == len(titulos), "títulos repetidos"


@pytest.fixture
def muestra_sintetica(alcance, crear_api, tmp_path):
    """La muestra armada por ``descargar_muestra`` con la API falsa: las mismas tablas ``*_raw``."""
    base = tmp_path / "muestra.duckdb"
    descargar_muestra(crear_api()[0], alcance, base)
    with duckdb.connect(str(base), read_only=True) as con:
        yield con


def test_todas_las_consultas_corren_sobre_datos_sinteticos(muestra_sintetica):
    assert ARCHIVOS
    for archivo in ARCHIVOS:
        resultados = ejecutar(muestra_sintetica, _consultas(archivo))
        assert resultados, archivo.name


def test_vistas_tipadas_convierten_valores_y_fechas(muestra_sintetica):
    ejecutar(muestra_sintetica, _consultas(CARPETA / "00_tipos.sql"))

    def contrato(id_contrato: str, columnas: str):
        return muestra_sintetica.execute(
            f"SELECT {columnas} FROM contratos WHERE id_contrato = ?", [id_contrato]
        ).fetchall()[0]

    tipados = contrato("CO1.PCCNTR.1000002", "valor_del_contrato, fecha_de_firma, dias_adicionados")
    assert tipados == (
        Decimal("850000000.00"),
        datetime(2025, 12, 31, 23, 59, 59, 900000),
        30,
    )
    # «No Definido» en un campo numérico o de fecha queda nulo: no es cero ni una fecha.
    assert contrato("CO1.PCCNTR.1000003", "dias_adicionados, fecha_inicio_liquidacion") == (
        None,
        None,
    )
    # Los identificadores numéricos de la fuente se quedan como texto.
    assert contrato("CO1.PCCNTR.1000001", "nit_entidad, codigo_entidad") == (
        "890000001",
        "70000001",
    )
    assert muestra_sintetica.execute(
        "SELECT dias_extendidos, valor_modificacion FROM modificaciones "
        "WHERE identificador = 'MarketplaceCO10000001'"
    ).fetchall() == [(30, Decimal("50000000.00"))]


def test_entero_no_redondea_lo_que_no_es_entero(muestra_sintetica):
    # DuckDB convierte «30.5» a 31 con un CAST directo; la macro prefiere dejarlo nulo.
    ejecutar(muestra_sintetica, _consultas(CARPETA / "00_tipos.sql"))
    assert muestra_sintetica.execute(
        "SELECT entero('30.5'), entero('30.000000'), entero(' 7 '), entero('No Definido')"
    ).fetchall() == [(None, 30, 7, None)]


def _validacion(con):
    ejecutar(con, _consultas(CARPETA / "00_tipos.sql"))
    (resultado,) = ejecutar(con, _consultas(CARPETA / "10_validacion_manual.sql"))
    return resultado


def test_validacion_manual_trae_la_ultima_modificacion_publicada(muestra_sintetica):
    resultado = _validacion(muestra_sintetica)
    clave = resultado.columnas.index("id_contrato")
    filas = {
        fila[clave]: dict(zip(resultado.columnas, fila, strict=True)) for fila in resultado.filas
    }
    contrato = filas["CO1.PCCNTR.1000002"]
    assert (contrato["valor_ultima_modificacion"], contrato["aprobacion_ultima_modificacion"]) == (
        Decimal("50000000.00"),
        datetime(2026, 3, 2, 15, 0),
    )


def test_validacion_manual_no_trae_datos_del_proveedor(muestra_sintetica):
    # La hoja que sale de esta consulta se versiona en docs/perfilamiento.md.
    columnas = _validacion(muestra_sintetica).columnas
    assert [columna for columna in columnas if "proveedor" in columna] == []


def test_pregunta_f_tolera_las_decimas_entre_la_version_y_la_aprobacion(
    alcance, crear_api, tmp_path
):
    # SECOP II guarda la versión del contrato (ultima_actualizacion, en hora de Colombia) unas
    # décimas de segundo antes de aprobar la modificación (en UTC): eso no es un atraso.
    base = tmp_path / "muestra.duckdb"
    descargar_muestra(crear_api()[0], alcance, base)
    with duckdb.connect(str(base)) as con:
        con.execute(
            "UPDATE contratos_raw SET ultima_actualizacion = '2026-03-02T09:59:59.700'"
            " WHERE id_contrato = 'CO1.PCCNTR.1000002'"
        )
        ejecutar(con, _consultas(CARPETA / "00_tipos.sql"))
        resultados = ejecutar(con, _consultas(CARPETA / "07_preguntas.sql"))
    pregunta_f = next(resultado for resultado in resultados if resultado.titulo.startswith("(f)"))
    fila = dict(zip(pregunta_f.columnas, pregunta_f.filas[0], strict=True))
    assert fila["aprobada_despues"] == 0
    assert fila["al_dia_con_la_ultima_aprobacion"] == 1


URL_AVISO = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID="


@contextmanager
def _muestra_con(alcance, crear_api, tmp_path, *cambios):
    """La muestra sintética, con los ``cambios`` (SQL sobre las *_raw) y las vistas tipadas."""
    base = tmp_path / "muestra.duckdb"
    descargar_muestra(crear_api()[0], alcance, base)
    with duckdb.connect(str(base)) as con:
        for cambio in cambios:
            con.execute(cambio)
        ejecutar(con, _consultas(CARPETA / "00_tipos.sql"))
        yield con


def _resultado(con, archivo: str, prefijo: str) -> list[dict]:
    """Las filas, como diccionarios, de la consulta de ``archivo`` cuyo título empieza así."""
    resultados = [
        resultado
        for resultado in ejecutar(con, _consultas(CARPETA / archivo))
        if resultado.titulo.startswith(prefijo)
    ]
    assert len(resultados) == 1, f"{archivo}: falta la consulta «{prefijo}…» o hay más de una"
    (resultado,) = resultados
    return [dict(zip(resultado.columnas, fila, strict=True)) for fila in resultado.filas]


def test_desglose_q06_suma_el_total_de_la_regla(alcance, crear_api, tmp_path):
    # Puntos y guiones caben en un documento válido; letras o «No Definido», no. El desglose de
    # Q06 usa la misma regla que Q06: su suma es el total de la regla.
    cambios = (
        "UPDATE contratos_raw SET documento_proveedor = '1.000.000.001'"
        " WHERE id_contrato = 'CO1.PCCNTR.1000001'",
        "UPDATE contratos_raw SET documento_proveedor = '900000001-5'"
        " WHERE id_contrato = 'CO1.PCCNTR.1000002'",
        "INSERT INTO contratos_raw (id_contrato, tipodocproveedor, documento_proveedor)"
        " VALUES ('CO1.PCCNTR.1000004', 'Pasaporte', 'AB123456')",
    )
    with _muestra_con(alcance, crear_api, tmp_path, *cambios) as con:
        reglas = _resultado(con, "09_calidad.sql", "Reglas de calidad")
        desglose = _resultado(con, "09_calidad.sql", "Q06 por tipo de documento")
    q06 = next(fila["contratos"] for fila in reglas if fila["regla"] == "Q06")
    assert q06 == 2
    assert sum(fila["contratos"] for fila in desglose) == q06


def test_no_provisto_se_cuenta_como_relleno(alcance, crear_api, tmp_path):
    # «No Provisto» es el relleno de proveedores.departamento en SECOP II.
    cambio = "UPDATE proveedores_raw SET departamento = 'No Provisto' WHERE codigo = '700000002'"
    with _muestra_con(alcance, crear_api, tmp_path, cambio) as con:
        filas = _resultado(con, "02_nulos.sql", "Nulos, vacíos y relleno")
    (fila,) = [f for f in filas if (f["tabla"], f["columna"]) == ("proveedores", "departamento")]
    assert fila["pct_relleno"] == 50


def test_cruce_por_aviso_preserva_un_contrato_y_excluye_cancelado(alcance, crear_api, tmp_path):
    # El portafolio del contrato tiene dos procesos de contratación directa sin adjudicar: el
    # suyo y uno cancelado con otro aviso. La URL del contrato trae más parámetros que la del
    # proceso, pero el aviso (noticeUID) es el mismo.
    cambios = (
        f"UPDATE contratos_raw SET urlproceso = '{URL_AVISO}CO1.NTC.1&isFromPublicArea=True"
        "&isModal=true&asPopupView=true' WHERE id_contrato = 'CO1.PCCNTR.1000001'",
        "UPDATE procesos_raw SET adjudicado = 'No' WHERE id_del_proceso = 'CO1.REQ.3000001'",
        "INSERT INTO procesos_raw (id_del_proceso, id_del_portafolio, modalidad_de_contratacion,"
        " adjudicado, estado_del_procedimiento, urlproceso) VALUES ('CO1.REQ.3000004',"
        f" 'CO1.BDOS.2000001', 'Contratación directa', 'No', 'Cancelado', '{URL_AVISO}CO1.NTC.4')",
    )
    with _muestra_con(alcance, crear_api, tmp_path, *cambios) as con:
        problemas = {
            fila["problema"]: fila["filas"]
            for fila in _resultado(con, "09_calidad.sql", "Problemas nuevos")
        }
        assert problemas["N04"] == 1
        (cruce,) = _resultado(con, "06_cruces.sql", "Contrato → proceso, por portafolio y aviso")
        unidos = con.execute(
            "SELECT id_del_proceso, cruce FROM contrato_proceso"
            " WHERE id_contrato = 'CO1.PCCNTR.1000001'"
        ).fetchall()
    assert unidos == [("CO1.REQ.3000001", "por aviso")]
    # El otro portafolio tiene dos procesos: el contrato con aviso se une al suyo, y el que no
    # trae URL queda ambiguo.
    assert cruce == {
        "contratos": 3,
        "por_aviso": 2,
        "por_proceso_unico": 0,
        "ambiguos": 1,
        "sin_proceso": 0,
        "procesos_unidos": 2,
    }


def test_r01_distingue_adiciones_y_reducciones(alcance, crear_api, tmp_path):
    # Versiones publicadas 100 → 145 → 120: 45 de aumento, 25 de reducción y 20 netos. Las dos
    # últimas se aprobaron a la misma hora, así que el orden lo da numero_version.
    cambios = (
        "UPDATE modificaciones_raw SET valor_modificacion = '100', numero_version = '1'"
        " WHERE identificador = 'MarketplaceCO10000001'",
        "INSERT INTO modificaciones_raw (identificador, id_contrato, estado_modificacion,"
        " fecha_de_aprobacion, valor_modificacion, numero_version) VALUES"
        " ('MarketplaceCO10000004', 'CO1.PCCNTR.1000002', 'Publicado',"
        " '2026-04-01T10:00:00.000', '120', '3'),"
        " ('MarketplaceCO10000003', 'CO1.PCCNTR.1000002', 'Publicado',"
        " '2026-04-01T10:00:00.000', '145', '2')",
    )
    with _muestra_con(alcance, crear_api, tmp_path, *cambios) as con:
        contratos = _resultado(con, "07_preguntas.sql", "(b) Contratos con aumentos y reducciones")
    assert contratos == [
        {
            "id_contrato": "CO1.PCCNTR.1000002",
            "versiones_publicadas": 3,
            "aumento_acumulado": 45,
            "reduccion_acumulada": 25,
            "variacion_neta": 20,
        }
    ]


def test_duracion_inicial_no_positiva_se_cuenta(alcance, crear_api, tmp_path):
    # 30 días declarados, 30 adicionados y 60 de inicio a fin: la duración ya trae la prórroga,
    # y restársela deja un plazo inicial de 0 días.
    cambio = (
        "UPDATE contratos_raw SET duraci_n_del_contrato = '30 Dia(s)', dias_adicionados = '30',"
        " fecha_de_inicio_del_contrato = '2026-01-10T00:00:00.000',"
        " fecha_de_fin_del_contrato = '2026-03-11T00:00:00.000'"
        " WHERE id_contrato = 'CO1.PCCNTR.1000002'"
    )
    with _muestra_con(alcance, crear_api, tmp_path, cambio) as con:
        (fila,) = _resultado(con, "07_preguntas.sql", "(e) Duración menos días adicionados")
    assert (fila["contratos"], fila["da_cero"], fila["da_negativo"]) == (1, 1, 0)


def test_nit_de_persona_natural_se_cuenta(alcance, crear_api, tmp_path):
    # El contrato dice NIT, pero el registro de proveedores dice persona natural.
    cambio = (
        "UPDATE contratos_raw SET tipodocproveedor = 'NIT' WHERE id_contrato = 'CO1.PCCNTR.1000001'"
    )
    with _muestra_con(alcance, crear_api, tmp_path, cambio) as con:
        filas = _resultado(con, "06_cruces.sql", "Contratos con NIT cuyo proveedor")
    assert filas == [{"tipo_empresa": "Persona Natural colombiana", "contratos": 1, "codigos": 1}]
