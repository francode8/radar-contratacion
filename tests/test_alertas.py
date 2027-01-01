"""Las alertas para revisión: a qué contratos mira cada regla, cuándo se activa y qué dice.

Cada caso es inventado y trae la cuenta hecha a mano, con un contrato a cada lado de cada límite.
Los casos comparten una sola base, porque construirla es lo que más tarda.
"""

import shutil
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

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

MINIMA, DIRECTA = "Mínima cuantía", "Contratación directa"
ESPECIAL, VENTA = "Contratación régimen especial", "Enajenación de bienes con subasta"
REGLAS = {
    "R01": "alerta_r01_adicion_valor",
    "R02": "alerta_r02_plazo_extendido",
    "R03": "alerta_r03_un_oferente",
    "R04": "alerta_r04_ventana_corta",
    "R05": "alerta_r05_directa_alto_valor",
    "R06": "alerta_r06_procesos_seguidos",
}
MODELOS = (
    "+int_contratos__firmados",
    "+dim_regla",
    "dim_entidad",
    *(f"+{m}" for m in REGLAS.values()),
)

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


def _registrada(numero: int, cuando: str) -> dict[str, str]:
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
    # Con lo que se conoce ya llega: la adición que falta solo puede subirlo más.
    _cambiado(115, *SUBE_45, hoy=16_000_000),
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
        "contratos": [contrato(numero, modalidad_de_contratacion=modalidad)],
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
    {"contratos": [contrato(304, modalidad_de_contratacion=MINIMA)]},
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
    {"contratos": [contrato(416, modalidad_de_contratacion=MINIMA)]},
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

GRUPOS = (
    FIRMADOS,
    *ADICIONADOS,
    *PRORROGADOS,
    *OFERTADOS,
    *VENTANAS,
    *DIRECTOS,
    *SEGUIDOS,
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
    """La base con esas filas. El salario mínimo queda hasta 2026 aunque el seed ya traiga más años:
    así ninguna cuenta cambia cuando se actualice."""
    raw, warehouse = carpeta / "raw", carpeta / "radar.duckdb"
    escribir_raw(raw, filas, dia)
    assert correr_dbt(raw, warehouse, "seed").success
    _ejecutar(warehouse, "DELETE FROM main.smmlv WHERE anio > 2026")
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
    assert len(r01) == 16


def test_r01_no_evaluable(base):
    r01 = _evaluadas(base, "R01", 100)
    assert r01[112] == r01[113] == r01[114] == SIN_EVALUAR


def test_r01_con_una_modificacion_que_todavia_no_llega(base):
    """La fuente las publica tarde. Lo que se conoce es un mínimo: puede alcanzar, o no."""
    r01 = _evaluadas(base, "R01", 100)
    assert r01[115] == (0.45, True)
    assert r01[116] == SIN_EVALUAR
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


def test_r06_no_mezcla(base):
    r06 = _evaluadas(base, "R06", 600)
    assert {r06[numero] for numero in range(618, 627)} == {(1.0, False)}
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
    ],
)
def test_cada_alerta_se_explica_en_una_frase(base, regla, numero, frase):
    """Solo si está activa."""
    assert _dice(base, regla, numero) == frase
