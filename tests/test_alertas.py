"""Las alertas para revisión: a qué contratos mira cada regla, cuándo se activa y qué dice.

Cada caso es inventado y trae la cuenta hecha a mano, con un contrato a cada lado de cada límite.
Los casos comparten una sola base, porque construirla es lo que más tarda.
"""

import re
import shutil
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from conftest import RAIZ
from muestra_sintetica import (
    AVISO,
    DIA,
    SIN_FIRMA,
    adicion,
    contrato,
    escribir_raw,
    modificacion,
    proceso,
    proveedor,
)
from radar import validacion
from radar.export.parquet import FORMAS, exportar
from radar.semillas import umbrales

SEED_UMBRALES = RAIZ / "transform" / "seeds" / "umbrales_valor.csv"
MINIMA, DIRECTA = "Mínima cuantía", "Contratación directa"
ESPECIAL, VENTA = "Contratación régimen especial", "Enajenación de bienes con subasta"
REGLAS = {
    "R01": "alerta_r01_adicion_valor",
    "R02": "alerta_r02_plazo_extendido",
    "R03": "alerta_r03_un_oferente",
    "R04": "alerta_r04_ventana_corta",
    "R05": "alerta_r05_directa_alto_valor",
    "R06": "alerta_r06_procesos_seguidos",
    "R07": "alerta_r07_proveedor_nuevo",
    "R08": "alerta_r08_valor_atipico",
    "R09": "alerta_r09_pago_adelantado",
    "R10": "alerta_r10_dia_no_habil",
}
MODELOS = ("+fct_alertas", "+fct_contratos", "dim_entidad", "int_grupos__umbrales")

Filas = dict[str, list[dict[str, str]]]


def _firmado(dia: str) -> dict[str, str]:
    return {"fecha_de_firma": f"{dia}T10:15:00.000"}


def _empresa(numero: int) -> dict[str, str]:
    """Una empresa: la única clase de proveedor que no está protegida."""
    return {
        "tipodocproveedor": "NIT",
        "documento_proveedor": str(900_000_000 + numero),
        "proveedor_adjudicado": f"Proveedor Ficticio {numero} S.A.S.",
        "codigo_proveedor": str(700_000_000 + numero),
    }


def _otra_persona(numero: int) -> dict[str, str]:
    """Una persona distinta en cada contrato: si fuera la misma, R06 los juntaría."""
    return {
        "documento_proveedor": str(1_100_000_000 + numero),
        "codigo_proveedor": str(700_000_000 + numero),
    }


def _registrada(numero: int, cuando: str | None) -> dict[str, str]:
    """El registro de ``_empresa(numero)``. La fuente escribe la hora en UTC."""
    return proveedor(
        numero, fecha_creacion=cuando, tipo_empresa="Sociedad por acciones simplificada"
    )


# --- Los contratos firmados ----------------------------------------------------------------------

FIRMADOS = {
    "contratos": [
        # Uno con todo lo que una regla puede mirar. Subió de 20 a 30 millones, duró 30 días más y
        # se firmó en diciembre de 2018, cuando el índice de precios valía 100.
        contrato(
            1,
            **_empresa(2),
            **_firmado("2018-12-10"),
            nit_entidad="890000002",
            codigo_entidad="70000002",
            modalidad_de_contratacion=MINIMA,
            justificacion_modalidad_de="Presupuesto inferior al 10% de la menor cuantía",
            tipo_de_contrato="Suministros",
            codigo_de_categoria_principal="V1.72141100",
            fecha_de_inicio_del_contrato="2018-12-11T00:00:00.000",
            fecha_de_fin_del_contrato="2019-07-11T00:00:00.000",
            valor_del_contrato="30000000",
            valor_de_pago_adelantado="6000000",
        ),
        contrato(2, **SIN_FIRMA),
        # Antes de 2015 no hay calendario, ni salario mínimo.
        contrato(3, **_firmado("2014-12-31")),
        contrato(4, **_firmado("2015-01-01")),
        # Todavía no se conoce el salario mínimo de 2027.
        contrato(5, **_firmado("2027-01-05")),
        # No dice su causal ni su clase, y su proveedor no está en el registro.
        contrato(
            6,
            justificacion_modalidad_de="No Definido",
            codigo_de_categoria_principal="UNSPECIFIED",
            codigo_proveedor="799999999",
        ),
        contrato(7, justificacion_modalidad_de="Una causal nueva"),
        contrato(8, justificacion_modalidad_de="Arrendamiento de inmuebles"),
        contrato(9, modalidad_de_contratacion="No Definido"),
        contrato(10, modalidad_de_contratacion=ESPECIAL),
        contrato(11, modalidad_de_contratacion=VENTA),
        # Cambió, y nada dice cuánto valía al firmarse.
        contrato(12, valor_del_contrato="7000000"),
        contrato(13, **_empresa(13), **SIN_FIRMA),
    ],
    "procesos": [
        proceso(
            1,
            modalidad_de_contratacion=MINIMA,
            respuestas_al_procedimiento="4",
            proveedores_unicos_con="3",
            valor_total_adjudicacion="20000000",
        ),
    ],
    "adiciones": [adicion(1, 1), adicion(12, 12)],
    "modificaciones": [
        modificacion(
            1,
            1,
            valor_modificacion="30000000",
            fecha_inicio_contrato="2018-12-11T05:00:00.000",
            fecha_fin_contrato="2019-07-11T05:00:00.000",
            dias_extendidos="30",
        ),
        modificacion(12, 12, valor_modificacion="7000000"),
    ],
    # A las tres de la mañana del 4 de octubre en UTC, en Colombia todavía es 3 de octubre.
    "proveedores": [proveedor(1), _registrada(2, "2018-10-04T03:00:00.000")],
}

# --- R01 y R02: lo que cambió después de la firma ------------------------------------------------
# Todos se firman en 2025, cuando el salario mínimo era de $1.423.500. En 2026 es de $1.750.905.


def _cambiado(
    numero: int, inicial: int, *versiones: tuple[int, str], hoy: int | None = None, **cambios: str
) -> Filas:
    """Un contrato que se firmó por ``inicial``, y sus versiones: cuánto vale en cada una y cuándo
    se aprobó, en UTC. Hoy vale lo que dice la última, si no se dice otra cosa."""
    codigos = [10 * numero + i for i in range(len(versiones))]
    hoy = hoy if hoy is not None else versiones[-1][0]
    return {
        "contratos": [contrato(numero, valor_del_contrato=str(hoy), **cambios)],
        "procesos": [proceso(numero, precio_base=str(inicial))],
        "adiciones": [adicion(codigo, numero) for codigo in codigos],
        "modificaciones": [
            modificacion(codigo, numero, valor_modificacion=str(v), fecha_de_aprobacion=aprobada)
            for codigo, (v, aprobada) in zip(codigos, versiones, strict=True)
        ],
    }


def _sin_detalle(numero: int, registrada: str) -> Filas:
    """Una adición de ``contrato(numero)`` que todavía no trae su detalle."""
    return {"adiciones": [adicion(10 * numero + 9, numero, fecharegistro=registrada)]}


EN_MAYO, EN_JUNIO = "2025-05-29T17:00:00.000", "2025-06-30T17:00:00.000"
EN_2026 = "2026-05-29T17:00:00.000"
SUBE_45 = (10_000_000, (14_500_000, EN_MAYO))

ADICIONADOS = (
    {"contratos": [contrato(100)]},
    # Justo 40 %. En coma flotante, 7,6 ÷ 19 da 0,39999999999999997.
    _cambiado(101, 19_000_000, (26_600_000, EN_MAYO)),
    _cambiado(102, 10_000_000, (13_999_000, EN_MAYO)),
    # 40 % en pesos, y 32,5 % en salarios mínimos: 4 ÷ 1.750.905 frente a 10 ÷ 1.423.500.
    _cambiado(103, 10_000_000, (14_000_000, EN_2026)),
    # Sube 45 % y vuelve a bajar.
    _cambiado(104, 10_000_000, (14_500_000, EN_MAYO), (10_000_000, EN_JUNIO)),
    # Sube 25 %, y después 20 % más.
    _cambiado(105, 10_000_000, (12_500_000, EN_MAYO), (14_500_000, EN_JUNIO)),
    _cambiado(106, *SUBE_45, modalidad_de_contratacion=MINIMA),
    _cambiado(107, *SUBE_45, modalidad_de_contratacion=ESPECIAL),
    _cambiado(108, *SUBE_45, modalidad_de_contratacion=VENTA),
    _cambiado(109, *SUBE_45, modalidad_de_contratacion="No Definido"),
    _cambiado(110, *SUBE_45, tipo_de_contrato="Interventoría"),
    _cambiado(111, *SUBE_45, tipo_de_contrato="No Definido"),
    # Nada dice cuánto valía al firmarse: el precio de su proceso no es creíble.
    _cambiado(112, 1_000, (14_500_000, EN_MAYO)),
    {"contratos": [contrato(113, valor_del_contrato="0")]},
    # Bajó, pero antes se registró una adición de la que falta el detalle: no se sabe cuánto subió.
    _cambiado(114, 10_000_000, (8_000_000, EN_MAYO)),
    _sin_detalle(114, "2025-04-01T17:00:00.000"),
    # Con lo que se conoce ya llega, justo: la adición que falta solo puede subirlo más.
    _cambiado(115, 19_000_000, (26_600_000, EN_MAYO), hoy=30_000_000),
    _sin_detalle(115, "2026-12-01T17:00:00.000"),
    # Con lo que se conoce no llega, y hoy vale más de lo que dice su última versión.
    _cambiado(116, 10_000_000, (11_000_000, EN_MAYO), hoy=15_000_000),
    _sin_detalle(116, "2026-12-01T17:00:00.000"),
    # Lo que falta es una reducción, y esa no cuenta.
    _cambiado(117, 10_000_000, (11_000_000, EN_MAYO), hoy=9_000_000),
    # Se aprobó a las diez de la noche del 31 de diciembre de 2025, hora de Colombia.
    _cambiado(118, 19_000_000, (26_600_000, "2026-01-01T03:00:00.000")),
    # Todavía no se conoce el salario mínimo del año en que se aprobó.
    _cambiado(
        119, *(10_000_000, (14_500_000, "2027-01-05T17:00:00.000")), **_firmado("2026-03-04")
    ),
    # Subió, y la fecha en que se aprobó no puede ser: no hay con qué salario mínimo medirlo. Hoy
    # vale lo mismo que al firmarse, así que la diferencia no lo delata.
    _cambiado(120, 10_000_000, (14_500_000, "2014-12-31T17:00:00.000"), hoy=10_000_000),
    # Sube 10 %, vuelve a bajar y hoy vale más que en su última versión: falta un aumento, aunque
    # sea más pequeño que los que se conocen.
    _cambiado(121, 10_000_000, (11_000_000, EN_MAYO), (10_000_000, EN_JUNIO), hoy=10_500_000),
)


def _prorrogado(numero: int, plazo: int, dias: int, **cambios: str | None) -> Filas:
    """Un contrato que se firmó para durar ``plazo`` días, y después se corrió ``dias``."""
    inicio = date(2025, 3, 5)
    fin = inicio + timedelta(days=plazo + dias)
    fechas = {
        "fecha_de_inicio_del_contrato": f"{inicio}T00:00:00.000",
        "fecha_de_fin_del_contrato": f"{fin}T00:00:00.000",
    }
    version = modificacion(
        10 * numero,
        numero,
        fecha_inicio_contrato=f"{inicio}T05:00:00.000",
        fecha_fin_contrato=f"{fin}T05:00:00.000",
        dias_extendidos=str(dias),
    )
    return {
        "contratos": [contrato(numero, **fechas | cambios)],
        "adiciones": [adicion(10 * numero, numero)],
        "modificaciones": [version],
    }


PRORROGADOS = (
    {"contratos": [contrato(200)]},
    _prorrogado(201, 181, 90),
    _prorrogado(202, 60, 30),
    _prorrogado(203, 58, 29),
    _prorrogado(204, 100, -40),
    _prorrogado(205, 60, 30, modalidad_de_contratacion=ESPECIAL),
    # Sin la fecha de inicio no se sabe cuánto duraba, y sin la de fin, cuánto se corrió.
    {"contratos": [contrato(206, fecha_de_inicio_del_contrato=None)]},
    _prorrogado(207, 60, 30, fecha_de_fin_del_contrato=None),
    _prorrogado(208, 182, 200),
    _prorrogado(209, 1, 1234),
)


# --- R03 y R04: cómo se llegó al contrato --------------------------------------------------------


def _concursado(numero: int, modalidad: str = MINIMA, **del_proceso: str | None) -> Filas:
    """Un contrato y el proceso del que salió, en la misma modalidad."""
    return {
        "contratos": [
            contrato(numero, modalidad_de_contratacion=modalidad, **_otra_persona(numero))
        ],
        "procesos": [proceso(numero, modalidad_de_contratacion=modalidad, **del_proceso)],
    }


def _con_ofertas(numero: int, cuantas: int, modalidad: str = MINIMA) -> Filas:
    return _concursado(
        numero,
        modalidad,
        respuestas_al_procedimiento=str(cuantas),
        proveedores_unicos_con=str(cuantas),
    )


OFERTADOS = (
    *(_con_ofertas(300 + cuantas, cuantas) for cuantas in range(4)),
    {"contratos": [contrato(304, modalidad_de_contratacion=MINIMA, **_otra_persona(304))]},
    _con_ofertas(305, 1, DIRECTA),
    _con_ofertas(306, 1, ESPECIAL),
)

LICITACION, MENOR_CUANTIA = "Licitación pública", "Selección Abreviada de Menor Cuantía"
CONCURSO = "Concurso de méritos abierto"


def _ventana(
    numero: int, publicado: str, cierre: str | None, modalidad: str = MINIMA, **del_proceso: str
) -> Filas:
    """Un contrato cuyo proceso se publicó a las nueve de la mañana y cerró a las cinco de la tarde
    de esos días."""
    return _concursado(
        numero,
        modalidad,
        fecha_de_publicacion_del=f"{publicado}T09:00:00.000",
        fecha_de_recepcion_de=cierre and f"{cierre}T17:00:00.000",
        **del_proceso,
    )


def _otra_fase(numero: int, del_contrato: int, publicado: str | None) -> Filas:
    """Otro proceso del portafolio de ``contrato(del_contrato)``, que no es el suyo."""
    cuando = publicado and f"{publicado}T09:00:00.000"
    portafolio = f"CO1.BDOS.{2_000_000 + del_contrato}"
    return {
        "procesos": [
            proceso(numero, id_del_portafolio=portafolio, fecha_de_publicacion_del=cuando),
        ]
    }


VENTANAS = (
    # De un viernes a un lunes festivo, el de San José.
    _ventana(400, "2025-03-21", "2025-03-24"),
    # De lunes a martes, y de lunes a miércoles.
    _ventana(401, "2025-03-10", "2025-03-11"),
    _ventana(402, "2025-03-10", "2025-03-12"),
    # El mínimo pasó de uno a dos días para lo que se publicó desde el 24 de marzo de 2022.
    _ventana(403, "2022-03-23", "2022-03-24"),
    _ventana(404, "2022-03-24", "2022-03-25"),
    # Desde el lunes 7 de julio de 2025: nueve días hábiles y diez, cuatro y cinco.
    _ventana(405, "2025-07-07", "2025-07-18", LICITACION),
    _ventana(406, "2025-07-07", "2025-07-21", LICITACION),
    _ventana(407, "2025-07-07", "2025-07-11", MENOR_CUANTIA),
    _ventana(408, "2025-07-07", "2025-07-14", MENOR_CUANTIA),
    _ventana(409, "2025-07-07", "2025-07-11", CONCURSO),
    _ventana(410, "2025-07-07", "2025-07-14", CONCURSO),
    # Su portafolio ya se había publicado una semana antes. Otra fase no dice cuándo.
    _ventana(411, "2025-03-10", "2025-03-11"),
    _otra_fase(1411, 411, "2025-03-03"),
    _otra_fase(2411, 411, None),
    # La primera publicación también decide qué mínimo vale.
    _ventana(412, "2022-03-24", "2022-03-25"),
    _otra_fase(1412, 412, "2022-03-23"),
    # Una fase que se publicó después no la acorta.
    _ventana(413, "2025-03-10", "2025-03-12"),
    _otra_fase(1413, 413, "2025-03-11"),
    # No se sabe cuándo cerró, o cerró antes de publicarse.
    _ventana(414, "2025-03-10", None),
    _ventana(415, "2025-03-10", "2025-03-07"),
    {"contratos": [contrato(416, modalidad_de_contratacion=MINIMA, **_otra_persona(416))]},
    _ventana(417, "2025-03-10", "2025-03-11", DIRECTA),
    _ventana(418, "2025-03-10", "2025-03-11", ESPECIAL),
)


# --- R05: contratación directa de alto valor -----------------------------------------------------
# En 2025, mil salarios mínimos son $1.423.500.000.

SIN_MERCADO = (
    "Contratos o convenios Interadministrativos (valor cero)",
    "Contratos o convenios Interadministrativos (con valor)",
    "Arrendamiento de inmuebles",
    "Adquisición de inmuebles",
    "Prestamo de uso",
    "Operaciones de Crédito Público",
)
DOS_MIL_MILLONES = "2000000000"


def _directo(numero: int, valor: str = DOS_MIL_MILLONES, **cambios: str) -> Filas:
    return {"contratos": [contrato(numero, valor_del_contrato=valor, **cambios)]}


DIRECTOS = (
    _directo(500, "15000000"),
    _directo(501, "1423500000"),
    _directo(502, "1423500100"),
    # Pasa del límite solo con la adición.
    _cambiado(503, 1_400_000_000, (1_500_000_000, EN_MAYO)),
    _directo(504, "0"),
    _directo(505, tipo_de_contrato="Suministros"),
    _directo(506),
    # No se sabe cuánto valía al firmarse: se mira lo que vale hoy.
    _cambiado(507, 1_000, (2_000_000_000, EN_MAYO)),
    _directo(508, justificacion_modalidad_de="No Definido"),
    _directo(509, justificacion_modalidad_de="Una causal nueva"),
    *(_directo(510 + i, justificacion_modalidad_de=c) for i, c in enumerate(SIN_MERCADO)),
    _directo(516, modalidad_de_contratacion=MINIMA),
    _directo(517, modalidad_de_contratacion=ESPECIAL),
)

# --- R06: procesos seguidos con el mismo proveedor -----------------------------------------------


def _compras(desde: int, entidad: int, *dias: str, **cambios: str) -> Filas:
    """Contratos seguidos de una entidad con el mismo proveedor y la misma familia de productos.
    Ninguno trae su proceso, así que cada uno cuenta como otro."""
    partes = {
        "nit_entidad": str(890_000_000 + entidad),
        "codigo_entidad": str(70_000_000 + entidad),
        "tipo_de_contrato": "Suministros",
        "codigo_de_categoria_principal": "V1.72141100",
    }
    return {
        "contratos": [
            contrato(desde + i, **partes | _firmado(dia) | cambios) for i, dia in enumerate(dias)
        ]
    }


UN_MES = ("2025-03-03", "2025-03-10", "2025-03-20")
SIN_NADIE = {
    "tipodocproveedor": "No Definido",
    "documento_proveedor": "No Definido",
    "codigo_proveedor": "No Definido",
}

SEGUIDOS = (
    _compras(600, 61, "2025-03-03", "2025-03-10"),
    _compras(602, 62, *UN_MES),
    # Los tres salieron del mismo proceso.
    _compras(
        605, 63, *UN_MES, proceso_de_compra="CO1.BDOS.2000605", urlproceso=f"{AVISO}CO1.NTC.605"
    ),
    {"procesos": [proceso(605)]},
    # Del primero al tercero hay 29 días, y en el otro caso, 30.
    _compras(608, 64, "2025-03-03", "2025-03-10", "2025-04-01"),
    _compras(611, 65, "2025-03-03", "2025-03-10", "2025-04-02"),
    # Una cadena: el primero solo alcanza al segundo, y los otros tres caben en 30 días.
    _compras(614, 66, "2025-03-03", "2025-04-01", "2025-04-12", "2025-04-30"),
    # A los 30 días del primero firmaron otros tres, y él ya no cabe con ellos.
    _compras(649, 82, "2025-03-03", "2025-04-02", "2025-04-02", "2025-04-02"),
    # Otra entidad, otro proveedor u otra familia no suman. Otra clase de la misma familia, sí.
    *(_compras(618 + i, 67 + i, dia) for i, dia in enumerate(UN_MES)),
    *(
        _compras(
            621 + i, 70, dia, documento_proveedor=f"100000001{i}", codigo_proveedor=f"70000001{i}"
        )
        for i, dia in enumerate(UN_MES)
    ),
    *(
        _compras(624 + i, 71, dia, codigo_de_categoria_principal=f"V1.721{5 + i}1100")
        for i, dia in enumerate(UN_MES)
    ),
    *(
        _compras(627 + i, 72, dia, codigo_de_categoria_principal=f"V1.72141{i}00")
        for i, dia in enumerate(UN_MES)
    ),
    # Tres de una familia, y uno de otra en los mismos días.
    _compras(653, 83, *UN_MES),
    _compras(656, 83, "2025-03-20", codigo_de_categoria_principal="V1.72151100"),
    _compras(630, 73, *UN_MES, **SIN_NADIE),
    _compras(633, 74, "2025-03-03", codigo_de_categoria_principal="UNSPECIFIED"),
    _compras(634, 75, *UN_MES, tipo_de_contrato="Prestación de servicios"),
    _compras(
        637,
        76,
        *UN_MES,
        tipo_de_contrato="Prestación de servicios",
        modalidad_de_contratacion=MINIMA,
    ),
    _compras(640, 77, *UN_MES, modalidad_de_contratacion=ESPECIAL),
    _compras(643, 78, *UN_MES, justificacion_modalidad_de="Arrendamiento de inmuebles"),
    # Dos que cuentan, y uno del régimen especial que no.
    _compras(646, 79, "2025-03-03", "2025-03-10"),
    _compras(648, 79, "2025-03-20", modalidad_de_contratacion=ESPECIAL),
)

# --- R07: proveedores recién registrados ---------------------------------------------------------


def _estrenado(
    numero: int, registrado: str | None, valor: str = DOS_MIL_MILLONES, **cambios: str
) -> Filas:
    """Un contrato del 4 de marzo de 2025 con una empresa que se registró ese día en SECOP II."""
    cuando = f"{registrado}T12:00:00.000" if registrado else None
    return {
        "contratos": [contrato(numero, valor_del_contrato=valor, **_empresa(numero), **cambios)],
        "proveedores": [_registrada(numero, cuando)],
    }


DIEZ_DIAS_ANTES = "2025-02-22"

ESTRENADOS = (
    _estrenado(700, "2025-03-04"),
    _estrenado(701, "2025-02-03"),
    _estrenado(702, "2025-02-02"),
    _estrenado(703, DIEZ_DIAS_ANTES, "1423500000"),
    _estrenado(704, DIEZ_DIAS_ANTES, "1423500100"),
    # Pasa del límite solo con la adición.
    _cambiado(705, 1_400_000_000, (1_500_000_000, EN_MAYO), **_empresa(705)),
    {"proveedores": [_registrada(705, f"{DIEZ_DIAS_ANTES}T12:00:00.000")]},
    # Firmó un día antes de registrarse, el registro no dice cuándo, y no se sabe por cuánto.
    _estrenado(706, "2025-03-05"),
    _estrenado(707, None),
    _estrenado(708, DIEZ_DIAS_ANTES, "0"),
    # Lo mismo, con una persona.
    {
        "contratos": [
            contrato(
                709,
                valor_del_contrato=DOS_MIL_MILLONES,
                documento_proveedor="1000000709",
                codigo_proveedor="700000709",
            )
        ],
        "proveedores": [proveedor(709, fecha_creacion=f"{DIEZ_DIAS_ANTES}T12:00:00.000")],
    },
)

# --- R08: valores atípicos -----------------------------------------------------------------------
# Dos grupos inventados, que reemplazan a los del seed: suministros de la clase 432115 con empresas,
# con una mediana de un millón, y con personas, con una de cien millones. Con esta MAD, el z es la
# mitad del logaritmo de cuántas veces vale la mediana.

UMBRALES = """
    INSERT INTO main.umbrales_valor
        (clase, tipo_de_contrato, es_persona, mediana_log, mad_log, contratos, foto, ipc_base)
    VALUES
        ('432115', 'Suministros', false, 13.815511, 1.349, 30, '2026-12-21', '2025-12-01'),
        ('432115', 'Suministros', true, 18.420681, 1.349, 30, '2026-12-21', '2025-12-01')
"""


def _comparado(numero: int, valor: str, **cambios: str) -> Filas:
    """Un suministro de una empresa. En diciembre de 2025, un peso es un peso constante."""
    partes = {
        "tipo_de_contrato": "Suministros",
        "codigo_de_categoria_principal": "V1.43211500",
        "valor_del_contrato": valor,
    }
    partes |= _empresa(numero) | _firmado("2025-12-10") | cambios
    return {"contratos": [contrato(numero, **partes)]}


UNA_PERSONA = {
    "tipodocproveedor": "Cédula de Ciudadanía",
    "documento_proveedor": "1000000805",
    "proveedor_adjudicado": "Persona Ficticia Cinco",
}

COMPARADOS = (
    # e⁷ veces la mediana, y un poco más.
    _comparado(800, "1096633158"),
    _comparado(801, "1096900000"),
    _comparado(802, "1000000"),
    _comparado(803, "335"),
    # Mil millones de diciembre de 2018 son 1.522,7 millones de hoy.
    _comparado(804, "1000000000", **_firmado("2018-12-10")),
    _comparado(805, "1522700000", **UNA_PERSONA),
    _comparado(806, "1522700000", tipo_de_contrato="Obra"),
    _comparado(807, "1522700000", codigo_de_categoria_principal="V1.43211900"),
    _comparado(808, "1522700000", codigo_de_categoria_principal="UNSPECIFIED"),
    _comparado(809, "0"),
    _comparado(810, "-5"),
)

# --- R09 y R10: el pago y el día -----------------------------------------------------------------


def _adelantado(numero: int, valor: str, pago: str | None, **cambios: str) -> Filas:
    partes = {"valor_del_contrato": valor, "valor_de_pago_adelantado": pago} | cambios
    return {"contratos": [contrato(numero, habilita_pago_adelantado="Si", **partes)]}


ADELANTADOS = (
    # Justo 40 %. En coma flotante y con centavos, la división da 0,39999999999999997.
    _adelantado(900, "19000000.25", "7600000.10"),
    _adelantado(901, "10000000", "3999000"),
    _adelantado(902, "10000000", "4500000", modalidad_de_contratacion=MINIMA),
    _adelantado(903, "10000000", "0"),
    _adelantado(904, "0", "4500000"),
    _adelantado(905, "10000000", None),
    _adelantado(906, "10000000", "4500000", modalidad_de_contratacion=ESPECIAL),
    _adelantado(907, "10000000", "4500000", modalidad_de_contratacion=VENTA),
)
EN_SU_DIA = {
    "contratos": [
        contrato(1000, **_firmado("2025-03-07")),
        contrato(1001, **_firmado("2025-03-08")),
        contrato(1002, **_firmado("2025-03-09")),
        contrato(1003, **_firmado("2025-03-24")),
        contrato(1004, **_firmado("2025-03-08"), modalidad_de_contratacion=ESPECIAL),
    ]
}

# --- Los umbrales de R08 con los datos de hoy ----------------------------------------------------
# De diciembre de 2018, así que en pesos de hoy cada uno vale 1,5227 veces más.

UN_MILLON, DOS_MILLONES, DIECISEIS_MILLONES = "1000000", "2000000", "16000000"


def _parecidos(desde: int, clase: str, *valores: str, **cambios: str) -> Filas:
    partes = {"codigo_de_categoria_principal": f"V1.{clase}00"} | _firmado("2018-12-10") | cambios
    return {
        "contratos": [
            contrato(desde + i, valor_del_contrato=valor, **partes)
            for i, valor in enumerate(valores)
        ]
    }


PARECIDOS = (
    # Treinta, diez de cada valor. El que vale cero no cuenta.
    _parecidos(1100, "432116", *[UN_MILLON, DOS_MILLONES, DIECISEIS_MILLONES] * 10, "0"),
    # De la misma clase, pero uno es una obra y el otro es de una empresa: no son de ese grupo.
    _parecidos(1191, "432116", UN_MILLON, tipo_de_contrato="Obra"),
    _parecidos(1192, "432116", UN_MILLON, **_empresa(1192)),
    # Veintinueve, y otro que vale cero.
    _parecidos(1131, "432117", *[UN_MILLON, DOS_MILLONES] * 14, UN_MILLON, "0"),
    # Treinta, pero más de la mitad vale lo mismo: la MAD es cero.
    _parecidos(1161, "432118", *[UN_MILLON] * 16, *[DOS_MILLONES] * 14),
)

# --- El puntaje: contratos con dos alertas -------------------------------------------------------

UN_OFERENTE = {"respuestas_al_procedimiento": "1", "proveedores_unicos_con": "1"}

JUNTADAS = (
    # Se alargó la mitad de su plazo, y se presentó uno solo.
    _prorrogado(1200, 60, 30, modalidad_de_contratacion=MINIMA, **_otra_persona(1200)),
    {"procesos": [proceso(1200, modalidad_de_contratacion=MINIMA, **UN_OFERENTE)]},
    # Se alargó la mitad de su plazo, y subió la mitad de su valor.
    _prorrogado(1201, 60, 30),
    {"procesos": [proceso(1201, precio_base="10000000")]},
    # Tres procesos seguidos con el mismo proveedor, y en el primero se presentó uno solo.
    _compras(1202, 80, *UN_MES, modalidad_de_contratacion=MINIMA),
    {"procesos": [proceso(1202, modalidad_de_contratacion=MINIMA, **UN_OFERENTE)]},
    # Se presentó uno solo, y se firmó un sábado.
    {
        "contratos": [
            contrato(
                1205,
                modalidad_de_contratacion=MINIMA,
                **_firmado("2025-03-08"),
                **_otra_persona(1205),
            )
        ],
        "procesos": [proceso(1205, modalidad_de_contratacion=MINIMA, **UN_OFERENTE)],
    },
    # Lo mismo, con dos empresas: una firma un sábado, y la otra se alarga y sube de valor.
    {
        "contratos": [
            contrato(
                1206,
                modalidad_de_contratacion=MINIMA,
                **_firmado("2025-03-08"),
                **_empresa(1206),
            )
        ],
        "procesos": [proceso(1206, modalidad_de_contratacion=MINIMA, **UN_OFERENTE)],
        "proveedores": [_registrada(1206, "2020-01-01T00:00:00.000")],
    },
    _prorrogado(1207, 60, 30, **_empresa(1207)),
    {
        "procesos": [proceso(1207, precio_base="10000000")],
        "proveedores": [_registrada(1207, "2020-01-01T00:00:00.000")],
    },
)

GRUPOS = (
    FIRMADOS,
    *ADICIONADOS,
    *PRORROGADOS,
    *OFERTADOS,
    *VENTANAS,
    *DIRECTOS,
    *SEGUIDOS,
    *ESTRENADOS,
    *COMPARADOS,
    *ADELANTADOS,
    EN_SU_DIA,
    *PARECIDOS,
    *JUNTADAS,
)


def _consultar(warehouse: Path, sql: str) -> list[tuple]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(sql).fetchall()


def _ejecutar(warehouse: Path, *ordenes: str) -> None:
    with duckdb.connect(str(warehouse)) as con:
        for orden in ordenes:
            con.execute(orden)


def _copia(base: Path, carpeta: Path, *danos: str) -> Path:
    """Otra base igual, con esos daños."""
    warehouse = carpeta / base.name
    shutil.copy2(base, warehouse)
    _ejecutar(warehouse, *danos)
    return warehouse


def _estados(resultado) -> dict[str, str]:
    assert resultado.result is not None, resultado.exception
    return {r.node.name: str(r.status) for r in resultado.result}


def _construir(correr_dbt, carpeta: Path, dia: str = DIA, **filas) -> Path:
    """La base con esas filas. El salario mínimo queda hasta 2026 aunque el seed ya traiga más años,
    y los umbrales de R08 son los de aquí: así ninguna cuenta cambia cuando se actualicen."""
    raw, warehouse = carpeta / "raw", carpeta / "radar.duckdb"
    escribir_raw(raw, filas, dia)
    assert correr_dbt(raw, warehouse, "seed").success
    _ejecutar(
        warehouse,
        "DELETE FROM main.smmlv WHERE anio > 2026",
        "DELETE FROM main.umbrales_valor",
        UMBRALES,
    )
    modelos = ("--select", *MODELOS, "--indirect-selection", "cautious")
    resultado = correr_dbt(raw, warehouse, "build", *modelos, "--exclude-resource-type", "seed")
    malos = {n: e for n, e in _estados(resultado).items() if e in {"fail", "error"}}
    assert resultado.success, malos
    return warehouse


def _compilada(correr_dbt, prueba: str) -> str:
    """La consulta de una prueba de dbt, ya compilada."""
    (archivo,) = (correr_dbt.artefactos / "target" / "compiled").rglob(f"{prueba}.sql")
    return archivo.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def base(correr_dbt, tmp_path_factory) -> Path:
    """Todos los casos en una base. No se modifica: quien la dañe, usa una ``_copia``."""
    filas = {
        tabla: [fila for grupo in GRUPOS for fila in grupo.get(tabla, [])]
        for tabla in ("contratos", "procesos", "adiciones", "modificaciones", "proveedores")
    }
    return _construir(correr_dbt, tmp_path_factory.mktemp("alertas"), **filas)


def _id(numero: int) -> str:
    return f"CO1.PCCNTR.{1_000_000 + numero}"


def _firmados(warehouse: Path, columna: str) -> dict[int, object]:
    """Número de cada contrato firmado → esa columna."""
    sql = f"SELECT id_contrato, {columna} FROM main.int_contratos__firmados"
    filas = _consultar(warehouse, sql)
    assert len(dict(filas)) == len(filas), "hay contratos repetidos"
    return {int(id_.removeprefix("CO1.PCCNTR.")) - 1_000_000: valor for id_, valor in filas}


def test_solo_entran_los_firmados(base):
    """Con una firma en el calendario, que empieza el 1 de enero de 2015."""
    assert {numero for numero in _firmados(base, "true") if numero < 100} == {1, *range(4, 13)}


def test_un_firmado_trae_lo_que_miran_las_reglas(base):
    with duckdb.connect(str(base), read_only=True) as con:
        consulta = con.execute(
            "SELECT firmados.* EXCLUDE (entidad_key, proveedor_key), codigo_entidad, "
            "proveedor_nombre_publico FROM main.int_contratos__firmados AS firmados "
            "JOIN main.dim_entidad USING (entidad_key) "
            "JOIN main.dim_proveedor USING (proveedor_key) WHERE id_contrato = ?",
            [_id(1)],
        )
        columnas = [nombre for nombre, *_ in consulta.description]
        (fila,) = consulta.fetchall()
    assert dict(zip(columnas, fila, strict=True)) == {
        "id_contrato": _id(1),
        "codigo_entidad": "70000002",
        "proveedor_nombre_publico": "Proveedor Ficticio 2 S.A.S.",
        "protegido": False,
        "es_persona": False,
        "grupo_modalidad": "Competitiva",
        "con_ley_80": True,
        "sin_mercado": False,
        "tipo_de_contrato": "Suministros",
        "es_prestacion_servicios": False,
        "clase": "721411",
        "familia": "7214",
        "id_del_proceso": "CO1.REQ.3000001",
        "fecha_firma": date(2018, 12, 10),
        "es_dia_habil": True,
        "nombre_dia": "lunes",
        "es_festivo": False,
        "smmlv": Decimal("781242.00"),
        "valor_contrato": Decimal("30000000.00"),
        # 30.000.000 × 152,27 ÷ 100.
        "valor_contrato_constante": Decimal("45681000.00"),
        "valor_inicial_estimado": Decimal("20000000.00"),
        "valor_al_firmarse": Decimal("20000000.00"),
        # Del 11 de diciembre al 11 de junio, y 30 días más.
        "plazo_inicial_dias": 182,
        "dias_adicionados": 30,
        "n_oferentes": 3,
        "valor_de_pago_adelantado": Decimal("6000000.00"),
        # Del 3 de octubre al 10 de diciembre.
        "dias_desde_registro": 68,
    }


def test_lo_que_no_se_sabe_queda_nulo(base):
    """Sin información no es un grupo: la regla que lo necesite dirá que no se puede evaluar."""
    for columna in ("clase", "familia", "id_del_proceso", "dias_desde_registro", "n_oferentes"):
        assert _firmados(base, columna)[6] is None, columna


def test_sin_un_valor_inicial_se_usa_el_actual(base):
    assert _firmados(base, "valor_inicial_estimado")[12] is None
    assert _firmados(base, "valor_al_firmarse")[12] == Decimal("7000000.00")


def test_la_ley_80_y_las_causales_sin_mercado(base):
    con_ley_80 = _firmados(base, "con_ley_80")
    assert {numero for numero in range(4, 13) if con_ley_80[numero]} == {4, 5, 6, 7, 8, 12}
    # Una causal que falta o que el mapa no conoce cuenta como si tuviera mercado.
    sin_mercado = _firmados(base, "sin_mercado")
    assert {numero for numero in range(4, 13) if sin_mercado[numero]} == {8}


def test_el_registro_del_proveedor_esta_en_hora_de_colombia(base, correr_dbt, tmp_path):
    """Se registró a las diez de la noche del 3 de marzo, hora de Colombia, y firmó al otro día."""
    warehouse = _construir(
        correr_dbt,
        tmp_path,
        contratos=[contrato(1, **_empresa(1), **_firmado("2025-03-04"))],
        proveedores=[_registrada(1, "2025-03-04T03:00:00.000")],
    )
    assert _firmados(warehouse, "dias_desde_registro") == {1: 1}


# --- El salario mínimo ---------------------------------------------------------------------------


def test_sin_el_salario_minimo_del_ano_usa_el_ultimo_y_avisa(base, correr_dbt, tmp_path):
    """La primera semana de enero, el seed todavía no trae el del año. El contrato no se pierde."""
    salarios = _firmados(base, "smmlv")
    assert salarios[5] == Decimal("1750905.00")
    assert salarios[4] == Decimal("644350.00")
    en_enero = "UPDATE main.fct_contratos SET fecha_extraccion = DATE '2027-01-04'"
    warehouse = _copia(base, tmp_path, en_enero)
    resultado = correr_dbt(base.parent / "raw", warehouse, "test", "--select", "smmlv_al_dia")
    assert (resultado.success, _estados(resultado)) == (True, {"smmlv_al_dia": "warn"})


@pytest.mark.parametrize(
    ("foto", "faltan"),
    [("2026-12-22", []), ("2026-12-31", []), ("2027-01-01", [2027]), ("2028-05-01", [2027, 2028])],
)
def test_sabe_de_que_anos_falta_el_salario_minimo(base, correr_dbt, foto, faltan):
    with duckdb.connect(str(base)) as con:
        con.execute("BEGIN")
        con.execute("UPDATE main.fct_contratos SET fecha_extraccion = ?", [foto])
        anios = con.execute(_compilada(correr_dbt, "smmlv_al_dia")).fetchall()
        con.execute("ROLLBACK")
    assert [anio for (anio,) in anios] == faltan


def test_un_hueco_en_el_salario_minimo_detiene_el_build(base, correr_dbt, tmp_path):
    """No se usa el de otro año sin decirlo: eso es solo para el que no ha salido."""
    warehouse = _copia(base, tmp_path, "DELETE FROM main.smmlv WHERE anio = 2018")
    modelo = ("--select", "int_contratos__firmados", "--indirect-selection", "cautious")
    resultado = correr_dbt(base.parent / "raw", warehouse, "build", *modelo)
    assert not resultado.success
    assert _estados(resultado)["firmados_con_salario_minimo"] == "fail"


# --- Lo que comparten las reglas -----------------------------------------------------------------


def test_dim_regla_trae_cada_version(base):
    columnas = _consultar(base, "DESCRIBE main.dim_regla")
    assert [(nombre, tipo) for nombre, tipo, *_ in columnas] == [
        ("regla_key", "VARCHAR"),
        ("regla", "VARCHAR"),
        ("version", "INTEGER"),
        ("vigente", "BOOLEAN"),
        ("nombre", "VARCHAR"),
        ("familia", "VARCHAR"),
        ("peso", "INTEGER"),
        ("umbral", "DOUBLE"),
        ("segundo_umbral", "DOUBLE"),
        ("unidad", "VARCHAR"),
        ("descripcion", "VARCHAR"),
        ("fuente", "VARCHAR"),
        ("fuente_url", "VARCHAR"),
    ]
    assert _consultar(
        base, "SELECT * EXCLUDE (regla_key) FROM main.dim_regla ORDER BY regla, version"
    ) == _consultar(base, "SELECT * FROM main.reglas_alerta ORDER BY regla, version")
    claves = _consultar(base, "SELECT regla_key, regla, version FROM main.dim_regla")
    assert all(clave == f"{regla}-{version}" for clave, regla, version in claves)


def test_numero_en_espanol(correr_dbt, tmp_path):
    """Con punto en los miles y coma en los decimales, como se lee en Colombia."""
    casos = {
        ("1234.5", 1): "1.234,5",
        ("0", 1): "0,0",
        ("999.95", 1): "1.000,0",
        ("1430000000 / 1e6", 0): "1.430",
        ("12", 0): "12",
        ("cast('0.4520' as decimal(18, 4)) * 100", 1): "45,2",
        ("1234567.891", 2): "1.234.567,89",
    }
    expresiones = [
        f"{{{{ numero({valor!r}, {decimales}) }}}} as n{i}"
        for i, (valor, decimales) in enumerate(casos)
    ]
    resultado = correr_dbt(
        tmp_path / "raw",
        tmp_path / "radar.duckdb",
        "show",
        "--inline",
        f"select {', '.join(expresiones)}",
    )
    assert resultado.success, resultado.exception
    (fila,) = resultado.result.results[0].agate_table.rows
    assert dict(zip(casos, fila, strict=True)) == casos


# --- Cada regla ----------------------------------------------------------------------------------


def _evaluadas(
    warehouse: Path, regla: str, desde: int
) -> dict[int, tuple[float | None, bool | None]]:
    """Los casos de una regla, que van de cien en cien: a cuáles les aplica, y qué dio cada uno."""
    filas = _consultar(
        warehouse, f"SELECT id_contrato, valor_observado, activa FROM main.{REGLAS[regla]}"
    )
    assert len({fila[0] for fila in filas}) == len(filas), "hay contratos repetidos"
    casos = {int(id_.removeprefix("CO1.PCCNTR.")) - 1_000_000: resto for id_, *resto in filas}
    return {n: tuple(resto) for n, resto in sorted(casos.items()) if desde <= n < desde + 100}


def _dice(warehouse: Path, regla: str, numero: int) -> str | None:
    ((explicacion,),) = _consultar(
        warehouse,
        f"SELECT explicacion FROM main.{REGLAS[regla]} WHERE id_contrato = '{_id(numero)}'",
    )
    return explicacion


SIN_EVALUAR = (None, None)


def test_r01_en_su_limite(base):
    """En salarios mínimos: los de la firma y los del año en que se aprobó cada aumento."""
    r01 = _evaluadas(base, "R01", 100)
    assert r01[100] == (0.0, False)
    assert r01[101] == (0.4, True)
    assert r01[102] == (0.3999, False)
    assert r01[103] == (0.3252, False)
    assert r01[118] == (0.4, True)
    assert r01[119] == (0.45, True)


def test_r01_suma_los_aumentos_y_no_los_borra_una_reduccion(base):
    r01 = _evaluadas(base, "R01", 100)
    assert r01[104] == (0.45, True)
    assert r01[105] == (0.45, True)


def test_r01_a_quien_aplica(base):
    """El tope es de la Ley 80, y no vale para la interventoría."""
    r01 = _evaluadas(base, "R01", 100)
    assert r01[106] == r01[111] == (0.45, True)
    assert not {107, 108, 109, 110} & r01.keys()
    assert len(r01) == 18


def test_r01_no_evaluable(base):
    r01 = _evaluadas(base, "R01", 100)
    assert r01[112] == r01[113] == r01[114] == r01[120] == SIN_EVALUAR


def test_r01_con_una_modificacion_que_todavia_no_llega(base):
    """La fuente las publica tarde. Lo que se conoce es un mínimo: puede alcanzar, o no."""
    r01 = _evaluadas(base, "R01", 100)
    assert r01[115] == (0.4, True)
    assert r01[116] == r01[121] == SIN_EVALUAR
    assert r01[117] == (0.1, False)


def test_r02_en_su_limite(base):
    """Las dos cosas: la mitad de su plazo, y 30 días."""
    r02 = _evaluadas(base, "R02", 200)
    assert r02[200] == (0.0, False)
    assert r02[201] == (0.4972, False)
    assert r02[202] == (0.5, True)
    assert r02[203] == (0.5, False)
    assert r02[204] == (-0.4, False)
    assert r02[208] == (1.0989, True)


def test_r02_aplica_a_todos_y_dice_cuando_no_se_puede(base):
    r02 = _evaluadas(base, "R02", 200)
    assert r02[205] == (0.5, True)
    assert r02[206] == r02[207] == SIN_EVALUAR
    assert r02.keys() == set(range(200, 210))


def test_r03_con_cero_uno_dos_y_tres_oferentes(base):
    """Cero no puede ser: hubo contrato."""
    r03 = _evaluadas(base, "R03", 300)
    assert r03[300] == SIN_EVALUAR
    assert r03[301] == (1.0, True)
    assert r03[302] == (2.0, False)
    assert r03[303] == (3.0, False)


def test_r03_solo_aplica_donde_hay_competencia(base):
    r03 = _evaluadas(base, "R03", 300)
    assert r03[304] == SIN_EVALUAR
    assert r03.keys() == set(range(300, 305))


def test_r04_cuenta_dias_habiles(base):
    """Desde el día siguiente a la publicación, y con el del cierre."""
    r04 = _evaluadas(base, "R04", 400)
    assert r04[400] == (0.0, True)
    assert r04[401] == (1.0, True)
    assert r04[402] == (2.0, False)


def test_r04_el_minimo_cambia_en_marzo_de_2022(base):
    r04 = _evaluadas(base, "R04", 400)
    assert r04[403] == (1.0, False)
    assert r04[404] == (1.0, True)


def test_r04_cada_modalidad_con_su_minimo(base):
    r04 = _evaluadas(base, "R04", 400)
    assert (r04[405], r04[406]) == ((9.0, True), (10.0, False))
    assert (r04[407], r04[408]) == ((4.0, True), (5.0, False))
    assert (r04[409], r04[410]) == ((4.0, True), (5.0, False))


def test_r04_empieza_en_la_primera_fase(base):
    r04 = _evaluadas(base, "R04", 400)
    assert r04[411] == (6.0, False)
    assert r04[412] == (2.0, False)
    assert r04[413] == (2.0, False)
    umbrales = _consultar(
        base,
        f"SELECT umbral FROM main.{REGLAS['R04']} WHERE id_contrato IN "
        f"('{_id(411)}', '{_id(412)}') ORDER BY id_contrato",
    )
    assert umbrales == [(2.0,), (1.0,)]


def test_r04_con_un_minimo_que_baja(correr_dbt, base, tmp_path):
    """Vale el último que empezó antes de la publicación, aunque el de antes fuera más largo."""
    warehouse = _copia(
        base,
        tmp_path,
        "INSERT INTO main.plazos_minimos "
        "SELECT * REPLACE (DATE '2025-01-01' AS desde, 1 AS dias_habiles) "
        f"FROM main.plazos_minimos WHERE modalidad = '{MINIMA}' AND desde = DATE '2022-03-24'",
    )
    assert correr_dbt(base.parent / "raw", warehouse, "run", "--select", REGLAS["R04"]).success
    assert _evaluadas(base, "R04", 400)[401] == (1.0, True)
    assert _evaluadas(warehouse, "R04", 400)[401] == (1.0, False)


def test_r04_no_evaluable_y_a_quien_aplica(base):
    r04 = _evaluadas(base, "R04", 400)
    assert r04[414] == r04[415] == r04[416] == SIN_EVALUAR
    assert r04.keys() == set(range(400, 417))


def test_r05_en_su_limite(base):
    """Más de mil salarios mínimos, con lo que valía al firmarse."""
    r05 = _evaluadas(base, "R05", 500)
    assert r05[500] == (10.5374, False)
    assert r05[501] == (1000.0, False)
    assert r05[502] == (1000.0001, True)
    assert r05[503] == (983.4914, False)
    assert r05[507] == (1404.9877, True)
    assert r05[504] == SIN_EVALUAR


def test_r05_incluye_los_servicios(base):
    r05 = _evaluadas(base, "R05", 500)
    assert r05[505] == r05[506] == (1404.9877, True)


def test_r05_las_causales_sin_mercado_no_aplican(base):
    """Si no dice su causal, o es nueva, sí se mira."""
    r05 = _evaluadas(base, "R05", 500)
    assert r05[508] == r05[509] == (1404.9877, True)
    assert r05.keys() == set(range(500, 510))


def test_r06_dos_no_tres_si(base):
    """Y marca a los tres: también al primero, que al firmarse estaba solo."""
    r06 = _evaluadas(base, "R06", 600)
    assert r06[600] == r06[601] == (2.0, False)
    assert r06[602] == r06[603] == r06[604] == (3.0, True)


def test_r06_cuenta_procesos_y_no_contratos(base):
    r06 = _evaluadas(base, "R06", 600)
    assert r06[605] == r06[606] == r06[607] == (1.0, False)


def test_r06_la_ventana_es_de_30_dias(base):
    r06 = _evaluadas(base, "R06", 600)
    assert r06[608] == r06[609] == r06[610] == (3.0, True)
    assert r06[611] == r06[612] == r06[613] == (2.0, False)
    assert r06[614] == (2.0, False)
    assert r06[615] == r06[616] == r06[617] == (3.0, True)
    assert r06[649] == (1.0, False)
    assert r06[650] == r06[651] == r06[652] == (3.0, True)


def test_r06_no_mezcla(base):
    r06 = _evaluadas(base, "R06", 600)
    assert {r06[numero] for numero in range(618, 627)} == {(1.0, False)}
    assert (r06[655], r06[656]) == ((3.0, True), (1.0, False))
    assert r06[627] == r06[628] == r06[629] == (3.0, True)


def test_sin_proveedor_no_hay_grupo(base):
    """Tres contratos que no dicen con quién no son tres del mismo."""
    r06 = _evaluadas(base, "R06", 600)
    assert r06[630] == r06[631] == r06[632] == r06[633] == SIN_EVALUAR


def test_r06_a_quien_aplica(base):
    r06 = _evaluadas(base, "R06", 600)
    assert r06[637] == r06[638] == r06[639] == (3.0, True)
    assert r06[646] == r06[647] == (2.0, False)
    assert not {634, 635, 636, *range(640, 646), 648} & r06.keys()


def test_r07_en_sus_limites(base):
    """Menos de 30 días en el registro, y más de mil salarios mínimos al firmarse."""
    r07 = _evaluadas(base, "R07", 700)
    assert r07[700] == (0.0, True)
    assert r07[701] == (29.0, True)
    assert r07[702] == (30.0, False)
    assert r07[703] == (10.0, False)
    assert r07[704] == (10.0, True)
    assert r07[705] == (10.0, False)


def test_r07_no_evaluable_y_a_quien_aplica(base):
    """Solo a las empresas: el registro de una persona no se mira."""
    r07 = _evaluadas(base, "R07", 700)
    assert r07[706] == r07[707] == r07[708] == SIN_EVALUAR
    assert r07.keys() == set(range(700, 709))


def test_r08_a_mano(base):
    """Muy por encima de los parecidos. Lo que está muy por debajo se cuenta aparte (N22)."""
    r08 = _evaluadas(base, "R08", 800)
    assert r08[800] == (3.5, False)
    assert r08[801] == (3.5001, True)
    assert r08[802] == (0.0, False)
    assert r08[803] == (-4.0007, False)


def test_r08_compara_en_pesos_constantes(base):
    """En pesos corrientes el z sería 3,45."""
    assert _evaluadas(base, "R08", 800)[804] == (3.6641, True)


def test_r08_no_compara_personas_con_empresas(base):
    assert _evaluadas(base, "R08", 800)[805] == (1.3615, False)


def test_no_evaluable_no_es_inactiva(base):
    """Sin parecidos, sin clase o con un valor que no puede ser."""
    r08 = _evaluadas(base, "R08", 800)
    assert {r08[numero] for numero in range(806, 811)} == {SIN_EVALUAR}
    assert r08.keys() == set(range(800, 811))


def test_un_umbral_no_cambia_con_contratos_nuevos(correr_dbt, base, tmp_path):
    """Cincuenta contratos más, mil veces más caros, no mueven a los que ya estaban."""
    warehouse = _copia(
        base,
        tmp_path,
        "INSERT INTO main.int_contratos__firmados SELECT firmados.* REPLACE ("
        "    'CO1.PCCNTR.' || (1900000 + i) AS id_contrato, "
        "    1000 * valor_contrato_constante * (1 + i) AS valor_contrato_constante"
        ") FROM main.int_contratos__firmados AS firmados, range(50) AS t (i) "
        f"WHERE id_contrato = '{_id(801)}'",
    )
    modelos = ("--select", "int_grupos__umbrales", REGLAS["R08"])
    assert correr_dbt(base.parent / "raw", warehouse, "run", *modelos).success
    suministros = "SELECT contratos FROM main.int_grupos__umbrales WHERE clase = '432115'"
    assert (_consultar(base, suministros), len(_consultar(warehouse, suministros))) == ([], 1)
    assert _evaluadas(warehouse, "R08", 800) == _evaluadas(base, "R08", 800)


def test_r09_en_su_limite(base):
    r09 = _evaluadas(base, "R09", 900)
    assert r09[900] == (0.4, True)
    assert r09[901] == (0.3999, False)
    assert r09[902] == (0.45, True)
    assert r09[903] == (0.0, False)


def test_r09_solo_con_la_ley_80(base):
    r09 = _evaluadas(base, "R09", 900)
    assert r09[904] == r09[905] == SIN_EVALUAR
    assert r09.keys() == set(range(900, 906))


def test_r10_sabado_domingo_festivo_y_habil(base):
    """Aplica a todos."""
    r10 = _evaluadas(base, "R10", 1000)
    assert r10 == {1000: (0.0, False)} | dict.fromkeys(range(1001, 1005), (1.0, True))


def test_los_grupos_que_alcanzan_para_r08(base):
    """Treinta contratos o más, y que no casi todos valgan lo mismo. En pesos de hoy son diez de
    1.522.700, diez de 3.045.400 y diez de 24.363.200. La mediana es la de 3.045.400, que no es el
    promedio, y la mediana de las distancias a ella, un logaritmo de 2."""
    columnas = "tipo_de_contrato, es_persona, mediana_log, mad_log, contratos, foto, ipc_base"
    grupos = _consultar(
        base,
        f"SELECT clase, {columnas} FROM main.int_grupos__umbrales WHERE starts_with(clase, '4321')",
    )
    servicios = ("432116", "Prestación de servicios", True)
    assert grupos == [
        (*servicios, 14.929143, 0.693147, 30, date.fromisoformat(DIA), date(2025, 12, 1))
    ]


def test_sin_clase_o_sin_tipo_no_hay_grupo(correr_dbt, base, tmp_path):
    """Treinta contratos que no dicen su clase, o su tipo, no son treinta parecidos."""
    warehouse = _copia(
        base,
        tmp_path,
        "INSERT INTO main.int_contratos__firmados SELECT firmados.* REPLACE ("
        "    if(sin_clase, NULL, clase) AS clase, "
        "    if(sin_clase, tipo_de_contrato, NULL) AS tipo_de_contrato"
        ") FROM main.int_contratos__firmados AS firmados, "
        "(VALUES (true), (false)) AS t (sin_clase) WHERE clase = '432116'",
    )
    modelo, grupos = "int_grupos__umbrales", "SELECT * FROM main.int_grupos__umbrales ORDER BY ALL"
    assert correr_dbt(base.parent / "raw", warehouse, "run", "--select", modelo).success
    assert _consultar(warehouse, grupos) == _consultar(base, grupos)


def test_make_umbrales_escribe_el_seed(base, tmp_path, capsys):
    """Las mismas columnas del seed versionado, y los mismos números de la base."""
    archivo = tmp_path / "umbrales_valor.csv"
    assert umbrales.main(["--base", str(base), "--archivo", str(archivo)]) == 0
    encabezado, *filas = archivo.read_text(encoding="utf-8").splitlines()
    assert encabezado == SEED_UMBRALES.read_text(encoding="utf-8").splitlines()[0]
    esperada = f"432116,Prestación de servicios,true,14.929143,0.693147,30,{DIA},2025-12-01"
    assert esperada in filas
    assert f"Grupos: {len(filas)}." in capsys.readouterr().out


def test_avisa_si_los_umbrales_envejecen(correr_dbt, base, tmp_path):
    """La foto del seed tiene más de un año, o le falta más de un contrato de cada cien."""
    prueba = _compilada(correr_dbt, "umbrales_valor_al_dia")

    def _motivos(foto: str, sin_umbral: int) -> list[str]:
        grupo = "'{}', 'Suministros', false, 1, 1, {}, DATE '2026-12-21', DATE '2025-12-01'"
        copia = _copia(
            base,
            tmp_path,
            f"UPDATE main.umbrales_valor SET foto = DATE '{foto}'",
            "DELETE FROM main.int_grupos__umbrales",
            f"INSERT INTO main.int_grupos__umbrales VALUES ({grupo.format('432115', 990)})",
            f"INSERT INTO main.int_grupos__umbrales VALUES ({grupo.format('999999', sin_umbral)})",
        )
        return [motivo for (motivo, *_) in _consultar(copia, prueba)]

    # La foto de los datos es del 21 de diciembre de 2026.
    assert _motivos("2025-12-21", 10) == []
    assert _motivos("2025-12-20", 10) == ["La foto del seed tiene más de un año"]
    assert _motivos("2025-12-21", 11) == ["A más del 1 % de los contratos les falta su grupo"]


def test_unos_umbrales_viejos_avisan_y_no_detienen(correr_dbt, base, tmp_path):
    warehouse = _copia(base, tmp_path, "UPDATE main.umbrales_valor SET foto = DATE '2024-01-01'")
    raw = base.parent / "raw"
    resultado = correr_dbt(raw, warehouse, "test", "--select", "umbrales_valor_al_dia")
    assert (resultado.success, _estados(resultado)) == (True, {"umbrales_valor_al_dia": "warn"})


def test_otra_base_del_ipc_detiene_el_build(correr_dbt, base, tmp_path):
    """Los umbrales están en pesos de un mes: si no es ese, antes o después, no se comparan."""
    otros = "if(es_persona, DATE '2026-12-01', DATE '2024-12-01')"
    warehouse = _copia(base, tmp_path, f"UPDATE main.umbrales_valor SET ipc_base = {otros}")
    raw, prueba = base.parent / "raw", "umbrales_valor_con_su_base"
    assert correr_dbt(raw, base, "test", "--select", prueba).success
    resultado = correr_dbt(raw, warehouse, "test", "--select", prueba)
    assert [(str(r.status), r.failures) for r in resultado.result] == [("fail", 2)]


@pytest.mark.parametrize(
    ("regla", "numero", "frase"),
    [
        (
            "R01",
            101,
            "Sus aumentos de valor suman el 40,0 % de lo que valía al firmarse, medidos en "
            "salarios mínimos; se revisa desde el 40 %, porque el tope general de la Ley 80 es el "
            "50 %.",
        ),
        (
            "R02",
            208,
            "Su plazo se alargó 200 días, el 109,9 % del que tenía al firmarse (182 días); se "
            "revisa desde el 50 % y 30 días.",
        ),
        (
            "R02",
            209,
            "Su plazo se alargó 1.234 días, el 123.400,0 % del que tenía al firmarse (1 día); se "
            "revisa desde el 50 % y 30 días.",
        ),
        ("R03", 301, "Solo se presentó un proveedor, en un proceso abierto a competencia."),
        (
            "R04",
            400,
            "Según las fechas de SECOP II, entre la primera publicación y el cierre de ofertas "
            "hubo 0 días hábiles; el mínimo general de esta modalidad es 2.",
        ),
        (
            "R04",
            401,
            "Según las fechas de SECOP II, entre la primera publicación y el cierre de ofertas "
            "hubo 1 día hábil; el mínimo general de esta modalidad es 2.",
        ),
        (
            "R05",
            502,
            "Se firmó por contratación directa, por $1.424 millones; se revisa por encima de 1.000 "
            "salarios mínimos, la menor cuantía más alta que permite la ley.",
        ),
        (
            "R06",
            602,
            "Es parte de 3 procesos de la misma entidad con el mismo proveedor y la misma familia "
            "de productos, firmados en 30 días; se revisa desde 3.",
        ),
        (
            "R07",
            700,
            "El proveedor se registró en SECOP II 0 días antes de firmar por $2.000 millones; se "
            "revisa con menos de 30 días y más de 1.000 salarios mínimos.",
        ),
        (
            "R08",
            804,
            "Vale 1.522,7 veces la mediana de los contratos parecidos: la misma clase, el mismo "
            "tipo de contrato y el mismo tipo de proveedor.",
        ),
        (
            "R09",
            902,
            "El pago adelantado es el 45,0 % de su valor; se revisa desde el 40 %, porque el tope "
            "de la Ley 80 es el 50 %.",
        ),
        ("R10", 1001, "Se firmó un sábado, que no es día hábil."),
        ("R10", 1003, "Se firmó un lunes festivo, que no es día hábil."),
        ("R01", 102, None),
        ("R01", 112, None),
        ("R02", 203, None),
        ("R02", 206, None),
        ("R03", 302, None),
        ("R03", 300, None),
        ("R04", 402, None),
        ("R04", 414, None),
        ("R05", 501, None),
        ("R05", 504, None),
        ("R06", 600, None),
        ("R06", 630, None),
        ("R07", 703, None),
        ("R07", 706, None),
        ("R08", 803, None),
        ("R08", 809, None),
        ("R09", 901, None),
        ("R09", 904, None),
        ("R10", 1000, None),
    ],
)
def test_cada_alerta_se_explica_en_una_frase(base, regla, numero, frase):
    """Solo si está activa."""
    assert _dice(base, regla, numero) == frase


def test_la_exportacion_admite_justo_las_frases_de_las_reglas(base):
    """Cada alerta que se publica dice una de esas, y no sobra ninguna. La de R10 no está: esa regla
    no pesa."""
    admitidas = FORMAS["explicacion"].split("|")
    assert len(admitidas) == 9
    usadas = {
        (regla, admitida)
        for regla, frase in _consultar(
            base,
            "SELECT DISTINCT regla, explicacion FROM main.int_reglas__evaluacion "
            "WHERE activa AND regla <> 'R10'",
        )
        for admitida in [a for a in admitidas if re.fullmatch(a, frase)] or [frase]
    }
    assert sorted(admitida for _, admitida in usadas) == sorted(admitidas)
    assert sorted(regla for regla, _ in usadas) == sorted(REGLAS)[:9]


@pytest.mark.parametrize(
    ("tabla", "columna"),
    [("dim_regla", "familia"), ("dim_regla", "unidad"), ("fct_contratos", "prioridad")],
)
def test_la_exportacion_admite_justo_lo_que_dice_la_tabla(base, tabla, columna):
    textos = _consultar(base, f"SELECT DISTINCT {columna} FROM main.{tabla}")
    forma = FORMAS.get(f"{tabla}.{columna}") or FORMAS[columna]
    assert sorted(texto for (texto,) in textos) == sorted(forma.split("|"))


def _prioridades(warehouse: Path) -> dict[int, tuple[int, str, int, int]]:
    """Número de cada contrato firmado → puntaje, prioridad, reglas aplicables y evaluadas."""
    filas = _consultar(
        warehouse,
        "SELECT id_contrato, puntaje, prioridad, reglas_aplicables, reglas_evaluadas "
        "FROM main.int_contratos__prioridad",
    )
    assert len({id_ for id_, *_ in filas}) == len(filas), "hay contratos repetidos"
    return {int(id_[-7:]) - 1_000_000: tuple(lo_demas) for id_, *lo_demas in filas}


def _activas(warehouse: Path, numero: int) -> set[str]:
    del_contrato = f"activa AND id_contrato = '{_id(numero)}'"
    filas = _consultar(
        warehouse, f"SELECT regla FROM main.int_reglas__evaluacion WHERE {del_contrato}"
    )
    return {regla for (regla,) in filas}


def test_la_evaluacion_junta_las_diez_reglas(base):
    """Con todos sus contratos: los que no se pudieron evaluar, también."""
    juntas = _consultar(
        base,
        "SELECT regla, count(*), count(activa), count(*) FILTER (activa), count(explicacion) "
        "FROM main.int_reglas__evaluacion GROUP BY regla ORDER BY regla",
    )
    assert juntas == [
        (
            regla,
            *_consultar(
                base,
                f"SELECT count(*), count(activa), count(*) FILTER (activa), count(explicacion) "
                f"FROM main.{modelo}",
            )[0],
        )
        for regla, modelo in REGLAS.items()
    ]


def test_una_familia_suma_una_vez(base):
    """Alargar un contrato y subirle el valor es un mismo hecho: 3 puntos y no 5."""
    prioridades = _prioridades(base)
    assert _activas(base, 1201) == {"R01", "R02"}
    assert prioridades[1201][:2] == (3, "Media")
    assert _activas(base, 1202) == {"R03", "R06"}
    assert prioridades[1202][:2] == (3, "Media")


def test_dos_familias_son_alta(base):
    """Desde 4 puntos. Con 3 es Media, y con 2, Baja."""
    prioridades = _prioridades(base)
    assert _activas(base, 1200) == {"R02", "R03"}
    assert prioridades[1200][:2] == (4, "Alta")
    assert (_activas(base, 700), prioridades[700][:2]) == ({"R05", "R07"}, (5, "Alta"))
    assert (_activas(base, 101), prioridades[101][:2]) == ({"R01"}, (3, "Media"))
    assert (_activas(base, 301), prioridades[301][:2]) == ({"R03"}, (2, "Baja"))
    assert (_activas(base, 100), prioridades[100][:2]) == (set(), (0, "Sin alerta"))


def test_firmar_un_sabado_no_cambia_la_prioridad(base):
    prioridades = _prioridades(base)
    assert (_activas(base, 1205), prioridades[1205][:2]) == ({"R03", "R10"}, (2, "Baja"))
    assert (_activas(base, 1001), prioridades[1001]) == ({"R10"}, prioridades[1000])


def test_dice_cuantas_reglas_se_evaluaron(base):
    """R10 no cuenta, porque no pesa. En esta base, R08 no se puede evaluar en ninguno de estos."""
    reglas = {numero: conteos for numero, (_, _, *conteos) in _prioridades(base).items()}
    # Un contrato directo con una persona: R01, R02, R05, R08 y R09.
    assert reglas[100] == [5, 4]
    # Lo mismo, pero no se sabe cuánto valía al firmarse: R01 tampoco.
    assert reglas[112] == [5, 3]
    # Con una empresa, también R07.
    assert reglas[700] == [6, 5]
    # Competitivo: R01, R02, R03, R04, R06, R08 y R09. Su proceso no dice cuándo cerró.
    assert reglas[301] == [7, 5]
    # Del régimen especial, solo R02 y R08.
    assert reglas[107] == [2, 1]


def test_cada_firmado_tiene_su_prioridad(base):
    assert _prioridades(base).keys() == _firmados(base, "true").keys()


def test_fct_alertas_trae_solo_las_de_empresas(base):
    """Una fila por alerta con peso. Las de personas y las del proveedor que no se sabe quién es no
    se listan."""
    alertas: dict[int, set[str]] = {}
    for id_contrato, regla in _consultar(
        base, "SELECT id_contrato, regla_key FROM main.fct_alertas"
    ):
        alertas.setdefault(int(id_contrato[-7:]) - 1_000_000, set()).add(regla)
    assert alertas == {
        700: {"R05-1", "R07-1"},
        701: {"R05-1", "R07-1"},
        702: {"R05-1"},
        704: {"R05-1", "R07-1"},
        706: {"R05-1"},
        707: {"R05-1"},
        # Haber firmado un sábado no sale. Las dos de una misma familia sí, aunque sume una.
        1206: {"R03-1"},
        1207: {"R01-1", "R02-1"},
    }


def test_una_version_retirada_no_cuenta(correr_dbt, base, tmp_path):
    """Así se cambia una regla: la de antes se queda en el seed, sin vigencia. Aquí, R05 pasa a
    pesar 1 y a mirar desde 1.200 salarios mínimos."""
    de_r05 = "main.reglas_alerta WHERE regla = 'R05'"
    warehouse = _copia(
        base,
        tmp_path,
        "UPDATE main.reglas_alerta SET vigente = false WHERE regla = 'R05'",
        "INSERT INTO main.reglas_alerta SELECT * REPLACE "
        f"(2 AS version, true AS vigente, 1 AS peso, 1200 AS umbral) FROM {de_r05}",
    )
    modelos = ("dim_regla", REGLAS["R05"], "int_reglas__evaluacion", "int_contratos__prioridad")
    seleccion = ("--select", *modelos, "fct_alertas", "fct_contratos")
    # Las pruebas que solo miran esos modelos y los de antes: aquí no están los demás.
    opciones = ("--indirect-selection", "buildable", "--exclude-resource-type", "seed")
    resultado = correr_dbt(base.parent / "raw", warehouse, "build", *seleccion, *opciones)
    malos = {n: e for n, e in _estados(resultado).items() if e in {"fail", "error"}}
    assert malos == {}
    antes, despues = _prioridades(base), _prioridades(warehouse)
    assert (antes[702][:2], despues[702][:2]) == ((3, "Media"), (1, "Baja"))
    assert (antes[700][:2], despues[700][:2]) == ((5, "Alta"), (3, "Media"))
    assert _consultar(
        warehouse,
        "SELECT DISTINCT regla_key FROM main.fct_alertas WHERE regla_key LIKE 'R05%'",
    ) == [("R05-2",)]


def test_un_protegido_tiene_puntaje_pero_no_alerta(base):
    """Cuenta en las cifras de la entidad, y no se señala."""
    assert _prioridades(base)[506][:2] == (3, "Media")
    assert _firmados(base, "protegido")[506] is True
    listado = f"SELECT count(*) FROM main.fct_alertas WHERE id_contrato = '{_id(506)}'"
    assert _consultar(base, listado) == [(0,)]


def _en_la_estrella(warehouse: Path, numero: int) -> tuple:
    """Lo que dice ``fct_contratos``: puntaje, prioridad, reglas aplicables y evaluadas."""
    (fila,) = _consultar(
        warehouse,
        "SELECT puntaje_alerta, prioridad, reglas_aplicables, reglas_evaluadas "
        f"FROM main.fct_contratos WHERE id_contrato = '{_id(numero)}'",
    )
    return fila


def test_un_contrato_con_una_empresa_dice_su_prioridad(base):
    """También que no tiene alertas."""
    prioridades = _prioridades(base)
    de_empresas = {700: "Alta", 702: "Media", 1206: "Baja", 703: "Sin alerta"}
    for numero, prioridad in de_empresas.items():
        assert prioridades[numero][1] == prioridad
        assert _en_la_estrella(base, numero) == prioridades[numero]


def test_que_dice_un_contrato_que_no_se_lista(base):
    """De uno con alguien protegido, lo mismo tenga o no alertas. El 630 no dice con quién es."""
    prioridades = _prioridades(base)
    protegidos = {1200: "Alta", 101: "Media", 301: "Baja", 100: "Sin alerta", 630: "Sin alerta"}
    for numero, prioridad in protegidos.items():
        assert prioridades[numero][1] == prioridad
        assert _en_la_estrella(base, numero) == (None, "Solo en cifras", None, None)
    # Sin una firma en el calendario tampoco cuentan en las cifras: ni el de una persona, ni el de
    # una empresa, ni el que se firmó antes de 2015.
    for numero in (2, 13, 3):
        assert _en_la_estrella(base, numero) == (None, "Sin firma", None, None)


def test_fct_alertas_tiene_sus_columnas_y_tipos(base):
    columnas = _consultar(base, "DESCRIBE main.fct_alertas")
    assert [(nombre, tipo) for nombre, tipo, *_ in columnas] == [
        ("id_contrato", "VARCHAR"),
        ("regla_key", "VARCHAR"),
        ("valor_observado", "DOUBLE"),
        ("umbral", "DOUBLE"),
        ("explicacion", "VARCHAR"),
    ]


def test_la_hoja_de_validacion_lee_las_tablas_de_dbt(base):
    """Sus pruebas (``tests/test_validacion.py``) usan unas inventadas, con las mismas columnas."""
    casos = {caso.contrato: caso for caso in validacion.candidatos(base, "una semilla")}
    prorroga = casos[_id(1200)]
    assert (prorroga.alta, prorroga.reglas, prorroga.protegido) == (True, ("R02", "R03"), True)
    assert (prorroga.anio, prorroga.servicios, prorroga.datos_del) == (2025, True, "21/12/2026")
    assert prorroga.datos == {
        "valor": "$15.000.000, igual que al firmarse",
        "plazo": "del 05/03/2025 al 03/06/2025; días adicionados: 30 (terminaba el 04/05/2025)",
        "oferentes": "1",
        "fechas": "publicado el 20/02/2025; cierre, sin dato",
        "modalidad": "Mínima cuantía: Servicios profesionales y apoyo a la gestión",
        "pago": "no tiene",
    }
    assert casos[_id(106)].datos["valor"] == "$14.500.000; al firmarse, $10.000.000"
    assert casos[_id(902)].datos["pago"] == "$4.500.000"
    assert (casos[_id(700)].protegido, casos[_id(700)].datos["fechas"]) == (False, "no aplica")


def test_una_persona_no_queda_senalada(correr_dbt, base, tmp_path):
    """En ninguno de los archivos que se publican. Un contrato con alguien protegido solo está en
    los hechos y en sus modificaciones, y lo que dice de él es lo mismo tenga o no alertas."""
    warehouse = _copia(base, tmp_path)
    faltan = (
        "mart_contratos_mensual",
        "fct_modificaciones",
        "ind_proceso",
        "+ind_entidad_anual",
        "dq_resultados",
    )
    raw = base.parent / "raw"
    assert correr_dbt(raw, warehouse, "run", "--select", *faltan, "--exclude", "staging").success
    protegidos = "main.int_contratos__proveedor WHERE protegido"
    con_alerta = _consultar(
        warehouse,
        "SELECT DISTINCT regla FROM main.int_reglas__evaluacion WHERE activa AND id_contrato IN "
        f"(SELECT id_contrato FROM {protegidos})",
    )
    # R07 solo mira empresas.
    assert {regla for (regla,) in con_alerta} == REGLAS.keys() - {"R07"}
    suyos = {id_ for (id_,) in _consultar(warehouse, f"SELECT id_contrato FROM {protegidos}")}

    los_nombran: dict[str, list[dict[str, object]]] = {}
    with duckdb.connect() as con:
        for tabla in exportar(warehouse, tmp_path / "export"):
            consulta = con.execute("SELECT * FROM read_parquet(?)", [str(tabla.archivo)])
            columnas = [nombre for nombre, *_ in consulta.description]
            for fila in consulta.fetchall():
                if not suyos.isdisjoint(str(celda) for celda in fila):
                    los_nombran.setdefault(tabla.tabla, []).append(
                        dict(zip(columnas, fila, strict=True))
                    )
    assert los_nombran.keys() == {"fct_contratos", "fct_modificaciones"}
    de_alertas = ("puntaje_alerta", "prioridad", "reglas_aplicables", "reglas_evaluadas")
    assert {tuple(fila[c] for c in de_alertas) for fila in los_nombran["fct_contratos"]} == {
        (None, "Solo en cifras", None, None),
        (None, "Sin firma", None, None),
    }
    assert not {"alerta", "prioridad", "puntaje", "regla"} & {
        palabra
        for columna in los_nombran["fct_modificaciones"][0]
        for palabra in columna.split("_")
    }


UNA_ALERTA = f"id_contrato = '{_id(702)}'"
OTRA = (
    f"INSERT INTO main.fct_alertas SELECT * REPLACE ({{}}) FROM main.fct_alertas WHERE {UNA_ALERTA}"
)
SU_PRIORIDAD = f"main.int_contratos__prioridad WHERE id_contrato = '{_id(702)}'"


@pytest.mark.parametrize(
    ("prueba", "dano"),
    [
        (
            "alertas_se_explican",
            f"UPDATE main.fct_alertas SET explicacion = ' ' WHERE {UNA_ALERTA}",
        ),
        (
            "alertas_se_explican",
            f"UPDATE main.fct_alertas SET explicacion = NULL WHERE {UNA_ALERTA}",
        ),
        ("alertas_se_explican", f"UPDATE main.fct_alertas SET umbral = NULL WHERE {UNA_ALERTA}"),
        (
            "alertas_se_explican",
            f"UPDATE main.fct_alertas SET valor_observado = 1 WHERE {UNA_ALERTA}",
        ),
        ("alertas_se_explican", f"DELETE FROM main.fct_alertas WHERE {UNA_ALERTA}"),
        ("alertas_se_explican", OTRA.format("umbral AS umbral")),
        ("alertas_se_explican", OTRA.format("'R01-1' AS regla_key")),
        ("alertas_sin_protegidos", OTRA.format(f"'{_id(506)}' AS id_contrato")),
        ("alertas_sin_protegidos", OTRA.format("'CO1.PCCNTR.9' AS id_contrato")),
        ("prioridad_sale_de_sus_alertas", f"DELETE FROM {SU_PRIORIDAD}"),
        (
            "prioridad_sale_de_sus_alertas",
            f"INSERT INTO main.int_contratos__prioridad SELECT * REPLACE ('CO1.PCCNTR.9' AS "
            f"id_contrato) FROM {SU_PRIORIDAD}",
        ),
        (
            "prioridad_sale_de_sus_alertas",
            f"UPDATE main.int_contratos__prioridad SET puntaje = 2 WHERE {UNA_ALERTA}",
        ),
        *(
            (
                "prioridad_sale_de_sus_alertas",
                f"UPDATE main.int_contratos__prioridad SET prioridad = {otra} WHERE {UNA_ALERTA}",
            )
            for otra in ("'Alta'", "'Baja'", "'Sin alerta'", "NULL")
        ),
    ],
)
def test_las_pruebas_de_las_alertas_detectan_el_dano(correr_dbt, base, tmp_path, prueba, dano):
    consulta = _compilada(correr_dbt, prueba)
    assert _consultar(base, consulta) == []
    assert _consultar(_copia(base, tmp_path, dano), consulta) != []


def test_una_alerta_que_no_se_explica_se_nota_aunque_su_regla_la_deje_asi(
    correr_dbt, base, tmp_path
):
    """Si a la regla misma le falta la frase, las dos tablas dicen lo mismo: no falta ni sobra."""
    consulta = _compilada(correr_dbt, "alertas_se_explican")
    for columna, valor in (
        ("explicacion", "NULL"),
        ("explicacion", "' '"),
        ("valor_observado", "NULL"),
        ("umbral", "NULL"),
    ):
        warehouse = _copia(
            base,
            tmp_path,
            f"UPDATE main.int_reglas__evaluacion SET {columna} = {valor} WHERE {UNA_ALERTA}",
            f"UPDATE main.fct_alertas SET {columna} = {valor} WHERE {UNA_ALERTA}",
        )
        motivos = {motivo for motivo, *_ in _consultar(warehouse, consulta)}
        assert motivos == {"No se explica"}, (columna, valor)


def test_una_alerta_danada_detiene_el_build(correr_dbt, base, tmp_path):
    """Las tres son de las que detienen, no de las que avisan."""
    warehouse = _copia(
        base,
        tmp_path,
        OTRA.format(f"'{_id(506)}' AS id_contrato"),
        f"DELETE FROM {SU_PRIORIDAD}",
    )
    pruebas = ("alertas_se_explican", "alertas_sin_protegidos", "prioridad_sale_de_sus_alertas")
    resultado = correr_dbt(base.parent / "raw", warehouse, "test", "--select", *pruebas)
    assert _estados(resultado) == dict.fromkeys(pruebas, "fail")


# --- Las consultas de docs/alertas.md -------------------------------------------------------------


@pytest.fixture(scope="module")
def crudo(base):
    """Una sesión con el arranque de las consultas, sobre el Parquet inventado."""
    documento = (RAIZ / "docs" / "alertas.md").read_text(encoding="utf-8")
    bloques = r"^\*\*(Arranque|R\d\d)\b.*?\*\*\n\n```sql\n(.+?)```"
    # Los dos seeds que `_construir` cambia se leen de la base: las cuentas no dependen del año.
    cambiados = {seed: base.parent / f"{seed}.csv" for seed in ("smmlv", "umbrales_valor")}
    with duckdb.connect(str(base), read_only=True) as con:
        for seed, archivo in cambiados.items():
            con.execute(f"COPY main.{seed} TO '{archivo}'")
    consultas = {}
    for nombre, sql in re.findall(bloques, documento, flags=re.M | re.S):
        for seed, archivo in cambiados.items():
            sql = sql.replace(f"transform/seeds/{seed}.csv", str(archivo))
        sql = sql.replace("transform/seeds/", f"{RAIZ}/transform/seeds/")
        sql = sql.replace("data/raw/", f"{base.parent}/raw/").replace("2026-12-22", DIA)
        consultas[nombre] = sql
    with duckdb.connect() as con:
        con.execute(consultas.pop("Arranque"))
        yield con, consultas


# Lo que las consultas dejan por fuera, y el documento lo dice: un año que todavía no tiene salario
# mínimo, un aumento del que falta el detalle y un precio de proceso que no es creíble.
RAROS = {"R01": {5, 119}, "R05": {5, 112, 507}}


@pytest.mark.parametrize("regla", REGLAS)
def test_la_consulta_de_la_ficha_da_lo_mismo_que_la_tabla(base, crudo, regla):
    """Cualquiera puede repetir una alerta desde el Parquet crudo, sin el SQL del proyecto."""
    sesion, consultas = crudo
    distintos = {}
    for id_contrato, valor in _consultar(
        base,
        f"SELECT id_contrato, valor_observado FROM main.{REGLAS[regla]} "
        "WHERE valor_observado IS NOT NULL",
    ):
        sesion.execute(f"SET VARIABLE contrato = '{id_contrato}'")
        filas = sesion.execute(consultas[regla]).fetchall()
        if len(filas) != 1 or filas[0][-1] is None or round(float(filas[0][-1]), 4) != valor:
            distintos[int(id_contrato[-7:]) - 1_000_000] = (valor, filas)
    assert distintos.keys() == RAROS.get(regla, set()), distintos
