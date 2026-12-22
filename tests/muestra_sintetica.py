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
AVISO = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID="


def contrato(numero: int, **cambios: str) -> dict[str, str]:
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
        "justificacion_modalidad_de": "ServiciosProfesionales",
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
        # Duraciones que no dicen cuánto: solo la unidad, o nada. No son un error de conversión.
        contrato(4, duraci_n_del_contrato="Dia(s)"),
        contrato(5, duraci_n_del_contrato="No definido"),
        # Q04: sin modalidad. Está firmado, así que sale en el mart como «No Definido».
        contrato(3, modalidad_de_contratacion="No Definido"),
    ],
    "procesos": [],
    "adiciones": [],
    "modificaciones": [],
    "proveedores": [],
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
            valores = [[fila.get(c) for c in dataset.columnas] for fila in filas.get(tabla, [])]
            if valores:
                marcas = ", ".join("?" for _ in dataset.columnas)
                con.executemany(f"INSERT INTO t VALUES ({marcas})", valores)
            con.execute("COPY t TO ? (FORMAT parquet)", [str(carpeta / f"{tabla}.parquet")])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: python tests/muestra_sintetica.py <carpeta>")
    escribir_raw(Path(sys.argv[1]), MUESTRA)
    print(f"Muestra sintética en {sys.argv[1]}: {sum(map(len, MUESTRA.values()))} filas.")
