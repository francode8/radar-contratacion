"""Muestra sintética para dbt: un caso por problema de calidad, sin una sola fila real.

El crudo de verdad no se puede versionar, porque trae nombres y documentos de personas. Aquí todo
es inventado. Las pruebas y el CI corren ``dbt build`` sobre esta muestra, que se escribe con::

    python tests/muestra_sintetica.py data/ci/raw

``FILAS_SINTETICAS``, en ``conftest.py``, es otra cosa: imita lo que responde la API. Esta imita lo
que el extractor deja en disco, con los errores que la fuente trae de verdad.
"""

import sys
from collections.abc import Mapping
from pathlib import Path

import duckdb

from radar.alcance import cargar_alcance

DIA = "2026-12-21"
# La sal de las pruebas y del CI. Es una frase, y sin tildes: así se puede buscar tal cual en lo que
# deja dbt, y el hook que bloquea la sal de verdad no la confunde con una.
SAL_INVENTADA = "sal inventada para las pruebas, nunca para los datos reales"
AVISO = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID="


def contrato(numero: int, **cambios: str | None) -> dict[str, str]:
    """Un contrato corriente, sin problemas. Cada caso cambia solo lo que quiere mostrar."""
    return {
        "nombre_entidad": "ALCALDÍA FICTICIA DE PRUEBA",
        "nit_entidad": "890000001",
        "codigo_entidad": "70000001",
        "departamento": "Atlántico",
        "ciudad": "Barranquilla",
        "orden": "Territorial",
        "sector": "Servicio Público",
        "rama": "Ejecutivo",
        "entidad_centralizada": "Centralizada",
        "proceso_de_compra": f"CO1.BDOS.{2_000_000 + numero}",
        "id_contrato": f"CO1.PCCNTR.{1_000_000 + numero}",
        "referencia_del_contrato": f"CD-{numero:03d}-2025",
        "urlproceso": f"{AVISO}CO1.NTC.{numero}&isFromPublicArea=True&isModal=False",
        "estado_contrato": "En ejecución",
        "codigo_de_categoria_principal": "V1.80111600",
        "tipo_de_contrato": "Prestación de servicios",
        "modalidad_de_contratacion": "Contratación directa",
        "justificacion_modalidad_de": "Servicios profesionales y apoyo a la gestión",
        "fecha_de_firma": "2025-03-04T10:15:00.000",
        "fecha_de_inicio_del_contrato": "2025-03-05T00:00:00.000",
        "fecha_de_fin_del_contrato": "2025-09-04T00:00:00.000",
        "ultima_actualizacion": "2026-12-20T08:00:00.000",
        "tipodocproveedor": "Cédula de Ciudadanía",
        "documento_proveedor": "1000000001",
        "proveedor_adjudicado": "Persona Ficticia Uno",
        "codigo_proveedor": "700000001",
        "es_grupo": "No",
        "es_pyme": "No",
        "habilita_pago_adelantado": "No",
        "liquidaci_n": "No",
        "el_contrato_puede_ser_prorrogado": "No",
        "valor_del_contrato": "15000000",
        "valor_de_pago_adelantado": "0",
        "valor_facturado": "5000000",
        "valor_pendiente_de_pago": "10000000",
        "valor_pagado": "5000000",
        "valor_pendiente_de_ejecucion": "10000000",
        "dias_adicionados": "0",
        "duraci_n_del_contrato": "6 Mes(es)",
        "origen_de_los_recursos": "Recursos Propios",
        **cambios,
    }


def proceso(numero: int, **cambios: str) -> dict[str, str]:
    """El proceso del que salió ``contrato(numero)``: comparten el portafolio y el aviso."""
    return {
        "entidad": "ALCALDÍA FICTICIA DE PRUEBA",
        "nit_entidad": "890000001",
        "codigo_entidad": "70000001",
        "departamento_entidad": "Atlántico",
        "id_del_proceso": f"CO1.REQ.{3_000_000 + numero}",
        "id_del_portafolio": f"CO1.BDOS.{2_000_000 + numero}",
        "id_contrato": "No definido",
        "urlproceso": f"{AVISO}CO1.NTC.{numero}",
        "modalidad_de_contratacion": "Contratación directa",
        "tipo_de_contrato": "Prestación de servicios",
        "fase": "Presentación de oferta",
        "estado_del_procedimiento": "Seleccionado",
        "estado_resumen": "Presentación de oferta",
        "adjudicado": "No",
        "fecha_de_publicacion_del": "2025-02-20T09:00:00.000",
        "fecha_de_ultima_publicaci": "2025-02-20T09:00:00.000",
        "precio_base": "15000000",
        "valor_total_adjudicacion": "0",
        "duracion": "6",
        "unidad_de_duracion": "Mes(es)",
        "proveedores_invitados": "0",
        "proveedores_con_invitacion": "0",
        "respuestas_al_procedimiento": "0",
        "proveedores_unicos_con": "0",
        "numero_de_lotes": "0",
        **cambios,
    }


def adicion(numero: int, del_contrato: int, **cambios: str) -> dict[str, str]:
    """Un cambio de ``contrato(del_contrato)``."""
    return {
        "identificador": f"CO1.CTRMOD.{4_000_000 + numero}",
        "id_contrato": f"CO1.PCCNTR.{1_000_000 + del_contrato}",
        "tipo": "Modificacion General",
        "fecharegistro": "2025-05-28T21:58:48.000",
        **cambios,
    }


def modificacion(numero: int, del_contrato: int, **cambios: str) -> dict[str, str]:
    """Cómo quedó el contrato después de ``adicion(numero, del_contrato)``."""
    return {
        "identificador": f"MarketplaceCO{5_000_000 + numero}",
        "identificador_modificacion": f"CO1.CTRMOD.{4_000_000 + numero}",
        "id_contrato": f"CO1.PCCNTR.{1_000_000 + del_contrato}",
        "estado_modificacion": "Publicado",
        "fecha_de_aprobacion": "2025-05-29T23:13:45.000",
        "fecha_creacion": "2025-05-28T21:58:48.000",
        "fecha_de_carga": "2025-05-29T02:23:22.000",
        "fecha_inicio_contrato": "2025-03-05T05:00:00.000",
        "fecha_fin_contrato": "2025-09-04T05:00:00.000",
        "dias_extendidos": "0",
        "valor_modificacion": "15000000",
        "version_anterior_del_contrato": "1",
        "numero_version": "2",
        "fecha_version": "2025-05-29T23:13:44.790",
        **cambios,
    }


def proveedor(numero: int, **cambios: str) -> dict[str, str]:
    return {
        "codigo": str(700_000_000 + numero),
        "fecha_creacion": "2019-12-21T16:02:34.000",
        "departamento": "Atlántico",
        "tipo_empresa": "Persona Natural colombiana",
        "espyme": "NO",
        **cambios,
    }


# Lo que un contrato no trae cuando todavía no se ha firmado.
SIN_FIRMA = {"fecha_de_firma": None}
FIRMADO_EN_JUNIO = {"fecha_de_firma": "2025-06-10T09:00:00.000"}

MUESTRA: dict[str, list[dict[str, str]]] = {
    "contratos": [
        # Un contrato directo sin problemas.
        contrato(1),
        # Una licitación con proveedor empresa, firmada en el último instante del año.
        contrato(
            2,
            modalidad_de_contratacion="Licitación pública Obra Publica",
            tipo_de_contrato="Obra",
            codigo_de_categoria_principal="V1.72141100",
            estado_contrato="Modificado",
            fecha_de_firma="2025-12-31T23:59:59.900",
            fecha_de_inicio_del_contrato="2026-01-10T00:00:00.000",
            fecha_de_fin_del_contrato="2026-07-10T00:00:00.000",
            tipodocproveedor="NIT",
            documento_proveedor="900000001",
            proveedor_adjudicado="Proveedor Ficticio S.A.S.",
            codigo_proveedor="700000002",
            valor_del_contrato="850000000",
        ),
        # Sin modalidad. Está firmado, así que sale en el mart como «No Definido».
        contrato(3, modalidad_de_contratacion="No Definido"),
        # Duraciones que no dicen cuánto: solo la unidad, o nada. No son un error de conversión.
        # El primero, además, se firmó antes de que su proveedor se registrara.
        contrato(4, duraci_n_del_contrato="Dia(s)", codigo_proveedor="700000004"),
        contrato(5, duraci_n_del_contrato="No definido"),
        # El mismo mes, con dos modalidades, y dos contratos del mismo valor en una de ellas.
        # Uno de ellos dice que no habilita el pago adelantado, y trae un valor. El otro también lo
        # trae, pero lo habilita: ahí no hay nada que contar.
        contrato(6, **FIRMADO_EN_JUNIO, valor_de_pago_adelantado="3000000"),
        contrato(
            7, **FIRMADO_EN_JUNIO, habilita_pago_adelantado="Si", valor_de_pago_adelantado="3000000"
        ),
        contrato(8, **FIRMADO_EN_JUNIO, modalidad_de_contratacion="Mínima cuantía"),
        # La entidad con otro nombre. Es también la primera de las cuatro formas en que un contrato
        # encuentra, o no, su proceso: por el aviso, porque es el único de su portafolio, sin poder
        # escoger entre dos, y sin ninguno. El último vale mucho menos que los contratos parecidos.
        contrato(10, nombre_entidad="ALCALDÍA FICTICIA CON OTRO NOMBRE"),
        contrato(11, urlproceso="No Definido"),
        contrato(12, urlproceso=f"{AVISO}CO1.NTC.999"),
        contrato(13, proceso_de_compra="CO1.BDOS.2999999", valor_del_contrato="1000"),
        # El proveedor no está en el registro.
        contrato(14, codigo_proveedor="799999999"),
        # Termina antes de empezar.
        contrato(15, fecha_de_fin_del_contrato="2025-03-01T00:00:00.000"),
        # Valor cero y valor extremo. Los extremos son dos, para que ninguno pase el percentil.
        contrato(16, valor_del_contrato="0"),
        contrato(17, valor_del_contrato="100000000000"),
        contrato(24, valor_del_contrato="100000000000"),
        # Un nombre en el campo del documento.
        contrato(18, documento_proveedor="Persona Ficticia"),
        # Sin firma: uno que espera al proveedor, sin fecha de inicio y con una modalidad que el
        # mapa no conoce, y otro que ya debería tenerla.
        contrato(
            19,
            **SIN_FIRMA,
            fecha_de_inicio_del_contrato=None,
            estado_contrato="enviado Proveedor",
            modalidad_de_contratacion="Una modalidad nueva",
        ),
        contrato(20, **SIN_FIRMA, estado_contrato="Modificado"),
        # Una fecha imposible, y cuatro valores que las listas no conocen. El estado existe en otros
        # departamentos: dbt avisa y la exportación lo deja pasar.
        contrato(21, fecha_de_fin_del_contrato="2206-01-31T00:00:00.000"),
        contrato(
            22,
            estado_contrato="Prorrogado",
            justificacion_modalidad_de="Una causal nueva",
            tipodocproveedor="Un documento nuevo",
            codigo_de_categoria_principal="V1.99999900",
        ),
        # Relleno en dos columnas que casi siempre vienen.
        contrato(23, codigo_de_categoria_principal="UNSPECIFIED", ciudad="No Definido"),
    ],
    "procesos": [
        # Directo y con contrato, pero adjudicado: no cuenta en N04. Al valor adjudicado le sobra un
        # cero, y el contrato 1 tiene una modificación: se usa el precio base.
        proceso(1, adjudicado="Si", valor_total_adjudicacion="150000000"),
        # Sin precio: el contrato 2 tiene modificaciones, y no se sabe cuánto valía al firmarse.
        # Tampoco dice cuándo se cerró. Ofertó uno solo, y el proveedor es una empresa: es la única
        # alerta de la muestra que se lista.
        proceso(
            2,
            modalidad_de_contratacion="Licitación pública Obra Publica",
            adjudicado="Si",
            precio_base="0",
            respuestas_al_procedimiento="1",
        ),
        # Otro proceso en los portafolios de los contratos 10 y 12. El del 10 va primero en orden
        # alfabético: solo el aviso dice que no es el suyo.
        proceso(30, id_del_portafolio="CO1.BDOS.2000010", id_del_proceso="CO1.REQ.2999999"),
        proceso(32, id_del_portafolio="CO1.BDOS.2000012"),
        # La modalidad y la fase que los mapas no conocen.
        proceso(19, modalidad_de_contratacion="Una modalidad nueva", fase="Una fase nueva"),
        # Competitivo y con contrato, pero dice que nadie ofertó.
        proceso(
            8,
            modalidad_de_contratacion="Mínima cuantía",
            fecha_de_recepcion_de="2025-02-25T17:00:00.000",
        ),
        *(proceso(numero) for numero in (*range(3, 8), *range(10, 13), *range(14, 19))),
        *(proceso(numero) for numero in range(20, 25)),
    ],
    "adiciones": [
        adicion(1, del_contrato=2),
        adicion(2, del_contrato=2, tipo="Un tipo nuevo"),
        # Sin tipo y sin su detalle en modificaciones.
        adicion(3, del_contrato=2, tipo="No definido"),
        adicion(4, del_contrato=2),
        adicion(5, del_contrato=2),
        # El identificador coincide, pero el detalle es de otro contrato.
        adicion(6, del_contrato=2),
    ],
    "modificaciones": [
        modificacion(1, del_contrato=2),
        modificacion(2, del_contrato=2, estado_modificacion="Un estado nuevo"),
        # Cancelada, pero con fecha de aprobación.
        modificacion(4, del_contrato=2, estado_modificacion="Cancelado"),
        # Sin estado, y con fecha de aprobación: también cuenta en N06.
        modificacion(7, del_contrato=2, estado_modificacion="No Definido"),
        # Un valor imposible, que no cabe en DECIMAL(18,2).
        modificacion(5, del_contrato=2, valor_modificacion="287977824202578611"),
        modificacion(6, del_contrato=1),
    ],
    "proveedores": [
        proveedor(1),
        proveedor(2, tipo_empresa="Sociedad por acciones simplificada", espyme="SI"),
        # El mismo código dos veces.
        proveedor(3, fecha_creacion="2024-05-01T00:00:00.000"),
        proveedor(3, fecha_creacion="2020-01-01T00:00:00.000"),
        # Sin departamento.
        proveedor(4, departamento="No Provisto", fecha_creacion="2025-04-01T12:00:00.000"),
        # Un tipo de empresa que el mapa no conoce.
        proveedor(5, tipo_empresa="Un tipo nuevo"),
    ],
}


def escribir_raw(raw: Path, filas: Mapping[str, list[dict[str, str]]], dia: str = DIA) -> None:
    """Escribe la foto de un día como la deja el extractor: cinco Parquet de solo texto.

    Siempre van las cinco tablas, con todas las columnas del alcance: la que no está en ``filas``
    queda vacía, y la columna que una fila no trae queda nula.
    """
    alcance = cargar_alcance()
    desconocidas = filas.keys() - alcance.datasets.keys()
    if desconocidas:
        raise ValueError(f"Tablas que no están en el alcance: {sorted(desconocidas)}")
    with duckdb.connect() as con:
        for tabla, dataset in alcance.datasets.items():
            carpeta = Path(raw) / tabla / f"fecha_extraccion={dia}"
            carpeta.mkdir(parents=True, exist_ok=True)
            columnas = ", ".join(f'"{columna}" VARCHAR' for columna in dataset.columnas)
            con.execute(f"CREATE OR REPLACE TABLE t ({columnas})")
            # Una lista por columna: fila por fila, miles de contratos tardan medio minuto.
            valores = [[fila.get(c) for fila in filas.get(tabla, [])] for c in dataset.columnas]
            listas = ", ".join("unnest(?::VARCHAR[])" for _ in dataset.columnas)
            con.execute(f"INSERT INTO t SELECT {listas}", valores)
            con.execute("COPY t TO ? (FORMAT parquet)", [str(carpeta / f"{tabla}.parquet")])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python tests/muestra_sintetica.py <carpeta>")
    escribir_raw(Path(sys.argv[1]), MUESTRA)
    print(f"Muestra sintética en {sys.argv[1]}: {sum(map(len, MUESTRA.values()))} filas.")
