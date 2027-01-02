"""Lo que dice cada frase del tablero: lo normal, letra por letra, y lo que dice cuando no aplica.

Las cifras del departamento son las del boceto (``docs/tablero.md``), con la foto del 1-ene-2027.
Las de una entidad o un proveedor son inventadas. El espacio antes de «%» no se corta: aquí se
escribe como uno cualquiera, y ``_dice`` lo cambia.
"""

from datetime import date

import pytest

from radar import frases

CORTE = date(2027, 1, 1)
SIN_CONTRATOS = "No hay contratos firmados con estos filtros."
POCOS = "Con menos de 30 no se sacan porcentajes."


def _dice(texto: str) -> str:
    return texto.replace(" %", "\u00a0%")


# --- Lo normal, como en el boceto ----------------------------------------------------------------

RESUMEN = {
    "anio": 2026,
    "entidades": 81,
    "contratos": 40_038,
    "directa": 0.8807,
    "mes": "enero",
    "del_mes": 0.4537,
    "escogida": False,
}
COMO_CONTRATAN = {
    "contratos": 40_038,
    "directa": 0.8807,
    "sin_servicios": 5_605,
    "directa_sin": 0.1636,
    "otra": "régimen especial",
    "parte_otra": 0.6544,
}
COMPETENCIA = {
    "procesos": 1_262,
    "un_oferente": 432 / 1_262,
    "contratos": 40_038,
    "proveedores": 23_289,
    "diez_mayores": 0.1113,
}
CAMBIOS = {
    "anio": 2026,
    "contratos": 40_038,
    "subio": 4_277 / 34_420,
    "se_alargo": 6_248 / 36_357,
    "aumentos": 4_277,
    "de_40_a_50": 2_243 / 4_277,
}
ENTIDAD = {
    "anio": 2026,
    "contratos": 612,
    "valor": 21_300_000_000,
    "pares": 40,
    "aparta": "la contratación directa",
    "cifra": 0.71,
    "mediana": 0.94,
    "extremos": 0,
}
PROVEEDOR = {
    "contratos": 14,
    "entidades": 3,
    "desde": 2021,
    "hasta": 2026,
    "valor": 9_840_000_000,
    "mayor": 0.72,
    "extremos": 0,
    "protegido": False,
}

LAS_OCHO = [
    (
        frases.resumen,
        RESUMEN,
        "En 2026, 81 entidades firmaron 40.038 contratos. El 88 % fue por contratación directa, y "
        "el 45 % se firmó en enero.",
    ),
    (
        frases.como_contratan,
        COMO_CONTRATAN,
        "De cada 100 contratos, 88 son directos. Sin contar la prestación de servicios, son 16, y "
        "65 van por régimen especial.",
    ),
    (
        frases.competencia,
        COMPETENCIA,
        "En el 34 % de los procesos competitivos se presentó un solo oferente. Los 10 mayores "
        "proveedores reciben el 11 % del valor.",
    ),
    (
        frases.cambios,
        CAMBIOS,
        "De los contratos de 2026, el 12 % subió de valor y el 17 % se alargó. El 52 % de los "
        "aumentos quedó entre el 40 % y el 50 %.",
    ),
    (
        frases.alertas,
        {"altas": 1_009, "en_plazo": 4},
        "1.009 contratos están en prioridad Alta, y 4 siguen en plazo: conviene empezar por esos.",
    ),
    (
        frases.entidad,
        ENTIDAD,
        "Firmó 612 contratos en 2026, por $21.300 millones. Se aparta de sus pares en la "
        "contratación directa: el 71 %, frente al 94 %.",
    ),
    (
        frases.proveedor,
        PROVEEDOR,
        "Tuvo 14 contratos con 3 entidades entre 2021 y 2026, por $9.840 millones. El 72 % de ese "
        "valor viene de una sola.",
    ),
    (
        frases.calidad,
        {"contratos": 193_826, "corte": CORTE, "revisiones": 30, "sobre_su_limite": 0},
        "Salen de 193.826 contratos de SECOP II, con corte al 1 de enero de 2027. De 30 revisiones "
        "de calidad, ninguna pasa su límite.",
    ),
]
TEXTOS_CHICOS = [
    # 1 · Resumen
    (frases.por_valor, {"valor": 5.97e12}, "Por $5,97 billones"),
    (
        frases.sin_extremos,
        {"valor": 3.52e12, "extremos": 35},
        "$3,52 billones sin 35 valores extremos",
    ),
    (
        frases.directos_sin_servicios,
        {"sin_servicios": 5_605, "directa_sin": 0.1636},
        "Sin la prestación de servicios, el 16 %",
    ),
    (frases.de_los_procesos, {"uno": 432, "procesos": 1_262}, "432 de 1.262 procesos"),
    (frases.de_los_proveedores, {"proveedores": 23_289}, "de 23.289 proveedores"),
    (frases.subio_de_valor, {"parte": 0.1243}, "El 12 % subió de valor"),
    (frases.siguen_en_plazo, {"cuantos": 3}, "3 siguen en plazo"),
    (
        frases.firmados_cada_mes,
        {"hasta": 2026, "entidades_en_2021": 48, "entidades_hasta": 81},
        "Contratos firmados cada mes desde 2021, con la cifra del más alto de cada año. En 2021 "
        "firmaron 48 entidades y en 2026, 81: entrar a SECOP II no es contratar más.",
    ),
    # 2 · Cómo contratan
    (
        frases.valor_por_tipo,
        {"anio": 2026, "extremos": 35, "en_millones": False},
        "Valor de 2026, en miles de millones de pesos de diciembre de 2025. Sin 35 valores "
        "extremos.",
    ),
    (
        frases.ley_de_garantias,
        {"con": 2026, "parte_con": 0.4912, "sin": 2025, "parte_sin": 0.0934, "mes": "enero"},
        "En 2026, el 49 % de los contratos directos del año se firmó en enero. En 2025, sin "
        "restricción, fue el 9 %.",
    ),
    (frases.celda_del_mapa, {"parte": 0.4912, "restringido": False}, "49 %"),
    (frases.celda_del_mapa, {"parte": 0.0031, "restringido": True}, "0,3 % ○"),
    # 3 · Competencia
    (
        frases.segun_sus_oferentes,
        {"anio": 2026, "procesos": 1_262, "sin_dato": 0},
        "Los 1.262 procesos competitivos de 2026 que terminaron en contrato, según sus oferentes.",
    ),
    (frases.de_cuantos_procesos, {"procesos": 933}, "de 933 procesos"),
    (
        frases.de_cuantos_procesos,
        {"procesos": 21},
        "Solo 21 procesos: son muy pocos para calcularlo",
    ),
    (frases.todas_juntas, {"parte": 0.3423}, "Todas juntas: 34 %"),
    (
        frases.cuantos_proveedores,
        {"anio": 2026, "proveedores": 23_289},
        "Son 23.289 proveedores. Valor de 2026, sin extremos.",
    ),
    (frases.mediana, {"valor": 375.3}, "Mediana: 375"),
    # 4 · Cambios
    (
        frases.cedidos_y_suspendidos,
        {"anio": 2026, "cedidos": 321, "suspendidos": 161},
        "De los de 2026, además, 321 se cedieron a otro proveedor y 161 se suspendieron.",
    ),
    (
        frases.cuanto_subieron,
        {"anio": 2026, "contratos": 4_277},
        "Los 4.277 contratos de 2026 que subieron de valor, según cuánto subieron (en % de lo que "
        "valían al firmarse).",
    ),
    (
        frases.cuanto_se_alargaron,
        {"anio": 2026, "contratos": 6_248},
        "Los 6.248 contratos de 2026 que se alargaron, según los días agregados.",
    ),
    # 5 · Alertas
    (frases.en_plazo, {"cuantos": 93}, "93 en plazo"),
    (
        frases.por_que_salio,
        {"contrato": "CO1.PCCNTR.0000000"},
        "Por qué salió el contrato CO1.PCCNTR.0000000",
    ),
    (
        frases.reglas_evaluadas,
        {"tipo": "Obra", "aplicables": 8, "evaluadas": 8},
        "Es un contrato de obra. Se pudieron evaluar las 8 reglas que le aplican.",
    ),
    # 6 · Ficha de entidad
    (
        frases.quienes_son_sus_pares,
        {"anio": 2026, "contratos": 612, "pares": 40, "especial": False},
        "Las otras 40 entidades con 30 contratos o más en 2026 que, como ella, no contratan sobre "
        "todo por régimen especial.",
    ),
    (frases.sus_pares, {"mediana": 3.5, "decimales": 1}, "Sus pares: 3,5"),
    (frases.sus_pares, {"mediana": 357.4, "decimales": 0}, "Sus pares: 357"),
    (frases.en_el_atlantico, {"dias": 6}, "En el Atlántico: 6"),
    (frases.parte_del_valor, {"anio": 2026}, "Parte del valor de 2026."),
    (
        frases.competitivos_en_alta,
        {"parte": 0.034, "nota": None},
        "El 3,4 % de sus contratos competitivos está en prioridad Alta, contando a todos sus "
        "proveedores.",
    ),
    # 7 · Ficha de proveedor
    (
        frases.parte_de_cada_entidad,
        {"desde": 2021, "hasta": 2026},
        "Parte del valor de sus contratos que viene de cada una, de 2021 a 2026.",
    ),
    (frases.cuantos_contratos, {"contratos": 2}, "2 contratos"),
    (
        frases.cuantos_revisar,
        {"para_revisar": 4, "contratos": 14},
        "Son 4 de 14. En los otros 10 no hay alertas, y eso no quiere decir que estén bien.",
    ),
    (
        frases.de_quien_hay_ficha,
        {"con_ficha": 4_069, "proveedores": 51_477},
        "Solo de las empresas que muestran su nombre: 4.069 de 51.477 proveedores. Las personas, "
        "los consorcios y los casos con duda salen con un seudónimo, no tienen ficha y solo "
        "cuentan en las cifras de cada entidad.",
    ),
    # 8 · Calidad, y el pie de las ocho
    (
        frases.que_cubre,
        {"desde": date(2016, 11, 29)},
        "Contratos de SECOP II de entidades del Atlántico, firmados desde noviembre de 2016.",
    ),
    (
        frases.cada_cuanto_cambia,
        {"corte": CORTE},
        "Cada lunes, con la foto de la semana. Esta es la del 1 de enero de 2027.",
    ),
    (frases.fecha_de_los_datos, {"corte": CORTE}, "Datos al 1 de enero de 2027"),
]


@pytest.mark.parametrize(("frase", "datos", "texto"), LAS_OCHO + TEXTOS_CHICOS)
def test_cada_frase_como_en_el_boceto(frase, datos, texto):
    assert frase(**datos) == _dice(texto)


# --- Con pocos contratos, procesos o proveedores -------------------------------------------------

SIN_PORCENTAJE = {"directa": None, "mes": None, "del_mes": None}
NO_SE_SABE = {"subio": None, "se_alargo": None}
UNA = {"entidades": 1, "escogida": True}

CON_POCOS = [
    # Sin contratos no se dice nada más.
    (frases.resumen, RESUMEN | SIN_PORCENTAJE | {"contratos": 0, "entidades": 0}, SIN_CONTRATOS),
    (frases.como_contratan, COMO_CONTRATAN | {"contratos": 0}, SIN_CONTRATOS),
    (frases.competencia, COMPETENCIA | {"contratos": 0, "procesos": 3}, SIN_CONTRATOS),
    (frases.cambios, CAMBIOS | {"contratos": 0}, SIN_CONTRATOS),
    # Resumen
    (
        frases.resumen,
        RESUMEN | SIN_PORCENTAJE | UNA | {"contratos": 1},
        f"En 2026, esta entidad firmó 1 contrato. {POCOS}",
    ),
    (
        frases.resumen,
        RESUMEN | SIN_PORCENTAJE | UNA | {"contratos": 12},
        f"En 2026, esta entidad firmó 12 contratos. {POCOS}",
    ),
    (
        frases.resumen,
        RESUMEN | SIN_PORCENTAJE | {"contratos": 29, "entidades": 1},
        f"En 2026, 1 entidad firmó 29 contratos. {POCOS}",
    ),
    (
        frases.resumen,
        RESUMEN | UNA | {"contratos": 30},
        "En 2026, esta entidad firmó 30 contratos. El 88 % fue por contratación directa, y el 45 % "
        "se firmó en enero.",
    ),
    # Cómo contratan
    (
        frases.como_contratan,
        COMO_CONTRATAN | {"contratos": 1, "directa": None},
        f"Es 1 contrato. {POCOS}",
    ),
    (
        frases.como_contratan,
        COMO_CONTRATAN | {"contratos": 12, "directa": None},
        f"Son 12 contratos. {POCOS}",
    ),
    (
        frases.como_contratan,
        COMO_CONTRATAN | {"sin_servicios": 12, "directa_sin": None},
        "De cada 100 contratos, 88 son directos. Sin contar la prestación de servicios quedan 12, "
        "y con menos de 30 no se sacan porcentajes.",
    ),
    (
        frases.como_contratan,
        COMO_CONTRATAN | {"sin_servicios": 1, "directa_sin": None},
        "De cada 100 contratos, 88 son directos. Sin contar la prestación de servicios queda 1, y "
        "con menos de 30 no se sacan porcentajes.",
    ),
    (
        frases.como_contratan,
        COMO_CONTRATAN | {"directa": 1.0, "sin_servicios": 0, "directa_sin": None},
        "De cada 100 contratos, 100 son directos. Todos son de prestación de servicios.",
    ),
    (
        frases.como_contratan,
        COMO_CONTRATAN | {"directa_sin": 1.0, "otra": None, "parte_otra": None},
        "De cada 100 contratos, 88 son directos. Sin contar la prestación de servicios, son 100.",
    ),
    (
        frases.como_contratan,
        COMO_CONTRATAN
        | {
            "directa": 0.014,
            "directa_sin": 0.006,
            "otra": "un proceso competitivo",
            "parte_otra": 0.01,
        },
        "De cada 100 contratos, 1 es directo. Sin contar la prestación de servicios, es 1, y 1 va "
        "por un proceso competitivo.",
    ),
    # Competencia: los procesos
    (
        frases.competencia,
        COMPETENCIA | {"procesos": 0, "un_oferente": None},
        "No hubo procesos competitivos. Los 10 mayores proveedores reciben el 11 % del valor.",
    ),
    (
        frases.competencia,
        COMPETENCIA | {"procesos": 1, "un_oferente": None, "diez_mayores": None},
        "Hubo 1 proceso competitivo, y con menos de 30 no se sacan porcentajes.",
    ),
    (
        frases.competencia,
        COMPETENCIA | {"procesos": 29, "un_oferente": None, "diez_mayores": None},
        "Hubo 29 procesos competitivos, y con menos de 30 no se sacan porcentajes.",
    ),
    (
        frases.competencia,
        COMPETENCIA | {"procesos": 30, "un_oferente": 0.5, "diez_mayores": None},
        "En el 50 % de los procesos competitivos se presentó un solo oferente.",
    ),
    (  # Hay de sobra, pero a muchos les falta ese dato.
        frases.competencia,
        COMPETENCIA | {"procesos": 31, "un_oferente": None, "diez_mayores": None},
        "Hubo 31 procesos competitivos, y menos de 30 dicen cuántos oferentes tuvieron.",
    ),
    # Competencia: los proveedores
    (
        frases.competencia,
        COMPETENCIA | {"procesos": 0, "un_oferente": None, "proveedores": 1, "diez_mayores": None},
        "No hubo procesos competitivos. Todo el valor va a un solo proveedor.",
    ),
    (
        frases.competencia,
        COMPETENCIA | {"proveedores": 10, "diez_mayores": 1.0},
        "En el 34 % de los procesos competitivos se presentó un solo oferente. Todo el valor va a "
        "10 proveedores.",
    ),
    (
        frases.competencia,
        COMPETENCIA | {"proveedores": 11, "diez_mayores": 0.98},
        "En el 34 % de los procesos competitivos se presentó un solo oferente. Los 10 mayores "
        "proveedores reciben el 98 % del valor.",
    ),
    (  # Ningún valor que repartir.
        frases.competencia,
        COMPETENCIA | {"proveedores": 0, "diez_mayores": None},
        "En el 34 % de los procesos competitivos se presentó un solo oferente.",
    ),
    # Cambios
    (
        frases.cambios,
        CAMBIOS | {"contratos": 1, "aumentos": 1} | NO_SE_SABE,
        f"Es 1 contrato de 2026. {POCOS}",
    ),
    (
        frases.cambios,
        CAMBIOS | {"contratos": 12, "aumentos": 0} | NO_SE_SABE,
        f"Son 12 contratos de 2026. {POCOS}",
    ),
    (
        frases.cambios,
        CAMBIOS | {"aumentos": 29, "de_40_a_50": None},
        "De los contratos de 2026, el 12 % subió de valor y el 17 % se alargó.",
    ),
    (
        frases.cambios,
        CAMBIOS | {"aumentos": 30, "de_40_a_50": 0.5},
        "De los contratos de 2026, el 12 % subió de valor y el 17 % se alargó. El 50 % de los "
        "aumentos quedó entre el 40 % y el 50 %.",
    ),
    (  # A muchos les falta el valor inicial, o el plazo, o los dos.
        frases.cambios,
        CAMBIOS | {"contratos": 31, "subio": None, "aumentos": 3, "de_40_a_50": None},
        "De los contratos de 2026, el 17 % se alargó.",
    ),
    (
        frases.cambios,
        CAMBIOS | {"contratos": 31, "se_alargo": None, "aumentos": 3, "de_40_a_50": None},
        "De los contratos de 2026, el 12 % subió de valor.",
    ),
    (
        frases.cambios,
        CAMBIOS | {"contratos": 31, "aumentos": 3, "de_40_a_50": None} | NO_SE_SABE,
        "Son 31 contratos de 2026, y de menos de 30 se sabe cuánto cambiaron.",
    ),
    # Alertas
    (
        frases.alertas,
        {"altas": 0, "en_plazo": 0},
        "Ningún contrato está en prioridad Alta. Eso no quiere decir que estén bien.",
    ),
    (
        frases.alertas,
        {"altas": 1, "en_plazo": 0},
        "1 contrato está en prioridad Alta, y no sigue en plazo.",
    ),
    (
        frases.alertas,
        {"altas": 1, "en_plazo": 1},
        "1 contrato está en prioridad Alta, y sigue en plazo: conviene empezar por ese.",
    ),
    (
        frases.alertas,
        {"altas": 12, "en_plazo": 0},
        "12 contratos están en prioridad Alta, y ninguno sigue en plazo.",
    ),
    (
        frases.alertas,
        {"altas": 12, "en_plazo": 1},
        "12 contratos están en prioridad Alta, y 1 sigue en plazo: conviene empezar por ese.",
    ),
    # Ficha de entidad
    (
        frases.entidad,
        ENTIDAD | {"contratos": 0, "valor": 0, "aparta": None},
        "No firmó contratos en 2026.",
    ),
    (
        frases.entidad,
        ENTIDAD | {"contratos": 1, "valor": 950_000, "aparta": None},
        "Firmó 1 contrato en 2026, por $950.000. Es muy poco para compararla.",
    ),
    (
        frases.entidad,
        ENTIDAD | {"contratos": 29, "aparta": None},
        "Firmó 29 contratos en 2026, por $21.300 millones. Son muy pocos para compararla.",
    ),
    (
        frases.entidad,
        ENTIDAD | {"contratos": 30, "aparta": None},
        "Firmó 30 contratos en 2026, por $21.300 millones. Está dentro de lo usual entre sus "
        "pares.",
    ),
    (
        frases.entidad,
        ENTIDAD | {"contratos": 30, "pares": 4, "aparta": None},
        "Firmó 30 contratos en 2026, por $21.300 millones. No hay cinco entidades parecidas para "
        "compararla.",
    ),
    (
        frases.entidad,
        ENTIDAD | {"aparta": None, "extremos": 2},
        "Firmó 612 contratos en 2026, por $21.300 millones. Está dentro de lo usual entre sus "
        "pares. No suma 2 valores extremos.",
    ),
    (
        frases.entidad,
        ENTIDAD | {"contratos": 2, "valor": 0, "aparta": None, "extremos": 1},
        "Firmó 2 contratos en 2026. Son muy pocos para compararla. No suma 1 valor extremo.",
    ),
    (  # Si se leerían iguales, llevan un decimal.
        frases.entidad,
        ENTIDAD | {"aparta": "el aumento total del plazo", "cifra": 0.134, "mediana": 0.1262},
        "Firmó 612 contratos en 2026, por $21.300 millones. Se aparta de sus pares en el aumento "
        "total del plazo: el 13,4 %, frente al 12,6 %.",
    ),
    (
        frases.entidad,
        ENTIDAD | {"contratos": None, "valor": None, "pares": None, "aparta": None},
        "Escoge una entidad para ver su ficha.",
    ),
    (
        frases.entidad,
        ENTIDAD | {"anio": None, "aparta": None},
        "Escoge un solo año para ver la ficha.",
    ),
    # Ficha de proveedor
    (
        frases.proveedor,
        PROVEEDOR | {"contratos": 0, "entidades": 0, "desde": None, "hasta": None, "valor": 0},
        "No tiene contratos firmados con estos filtros.",
    ),
    (
        frases.proveedor,
        PROVEEDOR | {"contratos": 1, "entidades": 1, "desde": 2026, "valor": 950_000, "mayor": 1.0},
        "Tuvo 1 contrato con una sola entidad en 2026, por $950.000.",
    ),
    (
        frases.proveedor,
        PROVEEDOR | {"contratos": 2, "entidades": 2, "valor": 0, "mayor": None},
        "Tuvo 2 contratos con 2 entidades entre 2021 y 2026.",
    ),
    (
        frases.proveedor,
        PROVEEDOR | {"extremos": 2},
        "Tuvo 14 contratos con 3 entidades entre 2021 y 2026, por $9.840 millones. El 72 % de ese "
        "valor viene de una sola. No suma 2 valores extremos.",
    ),
    (
        frases.proveedor,
        PROVEEDOR | {"protegido": True},
        "No tiene ficha: es una persona, un consorcio o un caso con duda.",
    ),
    (
        frases.proveedor,
        PROVEEDOR | {"contratos": None, "protegido": None},
        "Escoge un proveedor para ver su ficha.",
    ),
    # Calidad
    (
        frases.calidad,
        {"contratos": 1, "corte": date(2026, 12, 22), "revisiones": 30, "sobre_su_limite": 1},
        "Salen de 1 contrato de SECOP II, con corte al 22 de diciembre de 2026. De 30 revisiones "
        "de calidad, 1 pasa su límite.",
    ),
    (
        frases.calidad,
        {"contratos": 12, "corte": CORTE, "revisiones": 30, "sobre_su_limite": 2},
        "Salen de 12 contratos de SECOP II, con corte al 1 de enero de 2027. De 30 revisiones de "
        "calidad, 2 pasan su límite.",
    ),
]


@pytest.mark.parametrize(("frase", "datos", "texto"), CON_POCOS)
def test_las_frases_con_pocos_contratos(frase, datos, texto):
    assert frase(**datos) == _dice(texto)


CHICOS_CON_POCOS = [
    (frases.sin_extremos, {"valor": 3.52e12, "extremos": 1}, "$3,52 billones sin 1 valor extremo"),
    (frases.sin_extremos, {"valor": 3.52e12, "extremos": 0}, ""),
    (
        frases.directos_sin_servicios,
        {"sin_servicios": 12, "directa_sin": None},
        "Sin la prestación de servicios quedan 12",
    ),
    (
        frases.directos_sin_servicios,
        {"sin_servicios": 1, "directa_sin": None},
        "Sin la prestación de servicios queda 1",
    ),
    (
        frases.directos_sin_servicios,
        {"sin_servicios": 0, "directa_sin": None},
        "Todos son de prestación de servicios",
    ),
    (
        frases.de_los_procesos,
        {"uno": 3, "procesos": 29},
        "Solo 29 procesos: son muy pocos para calcularlo",
    ),
    (frases.de_los_procesos, {"uno": 0, "procesos": 30}, "0 de 30 procesos"),
    (frases.de_cuantos_procesos, {"procesos": 30}, "de 30 procesos"),
    (frases.de_cuantos_procesos, {"procesos": 1}, "Solo 1 proceso: es muy poco para calcularlo"),
    (frases.de_cuantos_procesos, {"procesos": 0}, "No hay procesos con ese dato"),
    (frases.de_los_proveedores, {"proveedores": 1}, "de 1 proveedor"),
    (frases.subio_de_valor, {"parte": None}, ""),
    (frases.siguen_en_plazo, {"cuantos": 1}, "1 sigue en plazo"),
    (frases.siguen_en_plazo, {"cuantos": 0}, "Ninguno sigue en plazo"),
    (
        frases.firmados_cada_mes,
        {"hasta": 2026, "entidades_en_2021": None, "entidades_hasta": None},
        "Contratos firmados cada mes desde 2021, con la cifra del más alto de cada año.",
    ),
    (
        frases.valor_por_tipo,
        {"anio": None, "extremos": 0, "en_millones": True},
        "Valor de los años escogidos, en millones de pesos de diciembre de 2025.",
    ),
    (
        frases.valor_por_tipo,
        {"anio": 2026, "extremos": 1, "en_millones": True},
        "Valor de 2026, en millones de pesos de diciembre de 2025. Sin 1 valor extremo.",
    ),
    (
        frases.ley_de_garantias,
        {"con": 2022, "parte_con": None, "sin": 2025, "parte_sin": 0.1, "mes": "enero"},
        "Son muy pocos contratos directos para comparar los dos años.",
    ),
    (
        frases.ley_de_garantias,
        {"con": 2022, "parte_con": 0.1, "sin": 2025, "parte_sin": None, "mes": "enero"},
        "Son muy pocos contratos directos para comparar los dos años.",
    ),
    (frases.celda_del_mapa, {"parte": None, "restringido": True}, ""),
    (frases.celda_del_mapa, {"parte": 0.0, "restringido": False}, "0 %"),
    (frases.celda_del_mapa, {"parte": 0.01, "restringido": False}, "1 %"),
    (frases.celda_del_mapa, {"parte": 0.00951, "restringido": False}, "1,0 %"),
    (
        frases.segun_sus_oferentes,
        {"anio": 2022, "procesos": 1_355, "sin_dato": 196},
        "Los 1.355 procesos competitivos de 2022 que terminaron en contrato, según sus oferentes. "
        "196 no dicen cuántos tuvieron.",
    ),
    (
        frases.segun_sus_oferentes,
        {"anio": None, "procesos": 2, "sin_dato": 1},
        "Los 2 procesos competitivos que terminaron en contrato, según sus oferentes. 1 no dice "
        "cuántos tuvo.",
    ),
    (
        frases.segun_sus_oferentes,
        {"anio": 2026, "procesos": 1, "sin_dato": 0},
        "El único proceso competitivo de 2026 que terminó en contrato, según sus oferentes.",
    ),
    (
        frases.segun_sus_oferentes,
        {"anio": 2026, "procesos": 0, "sin_dato": 0},
        "Ningún proceso competitivo de 2026 terminó en contrato.",
    ),
    (frases.todas_juntas, {"parte": None}, ""),
    (
        frases.cuantos_proveedores,
        {"anio": None, "proveedores": 1},
        "Es 1 proveedor. Valor de los años escogidos, sin extremos.",
    ),
    (frases.cuantos_proveedores, {"anio": 2026, "proveedores": 0}, SIN_CONTRATOS),
    (frases.mediana, {"valor": None}, ""),
    (
        frases.cedidos_y_suspendidos,
        {"anio": None, "cedidos": 1, "suspendidos": 0},
        "Además, 1 se cedió a otro proveedor y ninguno se suspendió.",
    ),
    (
        frases.cedidos_y_suspendidos,
        {"anio": 2026, "cedidos": 0, "suspendidos": 1},
        "De los de 2026, además, ninguno se cedió a otro proveedor y 1 se suspendió.",
    ),
    (
        frases.cuanto_subieron,
        {"anio": 2026, "contratos": 1},
        "El único contrato de 2026 que subió de valor, según cuánto subió (en % de lo que valía al "
        "firmarse).",
    ),
    (
        frases.cuanto_subieron,
        {"anio": None, "contratos": 21_720},
        "Los 21.720 contratos que subieron de valor, según cuánto subieron (en % de lo que valían "
        "al firmarse).",
    ),
    (
        frases.cuanto_subieron,
        {"anio": 2026, "contratos": 0},
        "Ningún contrato de 2026 subió de valor.",
    ),
    (
        frases.cuanto_se_alargaron,
        {"anio": 2026, "contratos": 1},
        "El único contrato de 2026 que se alargó, según los días agregados.",
    ),
    (frases.cuanto_se_alargaron, {"anio": None, "contratos": 0}, "Ningún contrato se alargó."),
    (
        frases.por_que_salio,
        {"contrato": None},
        "Escoge un contrato de la lista para ver por qué salió",
    ),
    (
        frases.reglas_evaluadas,
        {"tipo": "Prestación de servicios", "aplicables": 8, "evaluadas": 6},
        "Es un contrato de prestación de servicios. Se pudieron evaluar 6 de las 8 reglas que le "
        "aplican: para las demás falta un dato.",
    ),
    (
        frases.reglas_evaluadas,
        {"tipo": "Otro", "aplicables": 5, "evaluadas": 1},
        "Es un contrato de otro tipo. Se pudo evaluar 1 de las 5 reglas que le aplican: para las "
        "demás falta un dato.",
    ),
    (
        frases.reglas_evaluadas,
        {"tipo": "Decreto 092 de 2017", "aplicables": 5, "evaluadas": 5},
        "Es un contrato con una entidad sin ánimo de lucro (Decreto 092). Se pudieron evaluar las "
        "5 reglas que le aplican.",
    ),
    (
        frases.reglas_evaluadas,
        {"tipo": None, "aplicables": 3, "evaluadas": 3},
        "No dice de qué tipo es. Se pudieron evaluar las 3 reglas que le aplican.",
    ),
    (frases.reglas_evaluadas, {"tipo": None, "aplicables": None, "evaluadas": None}, ""),
    (
        frases.quienes_son_sus_pares,
        {"anio": 2026, "contratos": 42, "pares": 6, "especial": True},
        "Las otras 6 entidades con 30 contratos o más en 2026 que, como ella, contratan sobre todo "
        "por régimen especial.",
    ),
    (
        frases.quienes_son_sus_pares,
        {"anio": 2020, "contratos": 42, "pares": 4, "especial": True},
        "Solo hay 4 entidades más con 30 contratos o más en 2020 que contratan sobre todo por "
        "régimen especial: son muy pocas para comparar.",
    ),
    (
        frases.quienes_son_sus_pares,
        {"anio": 2020, "contratos": 42, "pares": 1, "especial": False},
        "Solo hay 1 entidad más con 30 contratos o más en 2020 que no contrata sobre todo por "
        "régimen especial: es muy poco para comparar.",
    ),
    (
        frases.quienes_son_sus_pares,
        {"anio": 2020, "contratos": 42, "pares": 0, "especial": False},
        "Ninguna otra entidad con 30 contratos o más en 2020 se le parece.",
    ),
    (
        frases.quienes_son_sus_pares,
        {"anio": 2026, "contratos": 29, "pares": None, "especial": None},
        "Con menos de 30 contratos no se compara con otras.",
    ),
    (
        frases.quienes_son_sus_pares,
        {"anio": None, "contratos": None, "pares": None, "especial": None},
        "",
    ),
    (frases.sus_pares, {"mediana": None, "decimales": 1}, "Sin pares para comparar"),
    (frases.en_el_atlantico, {"dias": None}, ""),
    (frases.parte_del_valor, {"anio": None}, "Parte del valor de los años escogidos."),
    (
        frases.competitivos_en_alta,
        {"parte": 0.0, "nota": None},
        "Ninguno de sus contratos competitivos está en prioridad Alta, contando a todos sus "
        "proveedores.",
    ),
    (
        frases.competitivos_en_alta,
        {"parte": None, "nota": "Menos de 30 contratos"},
        "Tiene menos de 30 contratos competitivos: son muy pocos para decir qué parte está en "
        "prioridad Alta.",
    ),
    (
        frases.competitivos_en_alta,
        {"parte": None, "nota": "Por privacidad"},
        "Qué parte de sus contratos competitivos está en prioridad Alta no se muestra, por "
        "privacidad.",
    ),
    (
        frases.competitivos_en_alta,
        {"parte": None, "nota": None},
        "No tiene contratos competitivos con estos filtros.",
    ),
    (
        frases.parte_de_cada_entidad,
        {"desde": 2026, "hasta": 2026},
        "Parte del valor de sus contratos que viene de cada una, en 2026.",
    ),
    (frases.parte_de_cada_entidad, {"desde": None, "hasta": None}, ""),
    (frases.cuantos_contratos, {"contratos": 1}, "1 contrato"),
    (frases.cuantos_contratos, {"contratos": 0}, ""),
    (
        frases.cuantos_revisar,
        {"para_revisar": 1, "contratos": 2},
        "Es 1 de 2. En el otro no hay alertas, y eso no quiere decir que esté bien.",
    ),
    (frases.cuantos_revisar, {"para_revisar": 3, "contratos": 3}, "Son los 3 que tiene."),
    (frases.cuantos_revisar, {"para_revisar": 1, "contratos": 1}, "Es el único que tiene."),
    (
        frases.cuantos_revisar,
        {"para_revisar": 0, "contratos": 14},
        "Ninguno de sus 14 contratos tiene alertas, y eso no quiere decir que estén bien.",
    ),
    (
        frases.cuantos_revisar,
        {"para_revisar": 0, "contratos": 1},
        "Su único contrato no tiene alertas, y eso no quiere decir que esté bien.",
    ),
    (frases.cuantos_revisar, {"para_revisar": 0, "contratos": 0}, ""),
]


@pytest.mark.parametrize(("frase", "datos", "texto"), CHICOS_CON_POCOS)
def test_los_textos_chicos_cuando_no_aplican(frase, datos, texto):
    assert frase(**datos) == _dice(texto)


def test_con_varios_anos_escogidos_no_se_nombra_ninguno():
    """El filtro de año puede decir «Todos»: la frase vale igual, sin decir de qué año habla."""
    resumen = frases.resumen(**RESUMEN | {"anio": None})
    cambios = frases.cambios(**CAMBIOS | {"anio": None})
    pocos = frases.cambios(**CAMBIOS | {"anio": None, "contratos": 12} | NO_SE_SABE)
    assert resumen.startswith("En los años escogidos, 81 entidades firmaron")
    assert cambios.startswith(_dice("De los contratos escogidos, el 12 % subió"))
    assert pocos == f"Son 12 contratos. {POCOS}"


# --- Los años, los valores y los porcentajes -----------------------------------------------------


@pytest.mark.parametrize(
    ("anios", "directos", "texto"),
    [
        ((), False, ""),
        ((2021,), False, "Sin 2021: firmó menos de 30 contratos."),
        ((2022, 2021), False, "Sin 2021 y 2022: firmó menos de 30 contratos."),
        ((2021, 2022, 2024), False, "Sin 2021, 2022 y 2024: firmó menos de 30 contratos."),
        ((2021,), True, "Sin 2021: firmó menos de 30 contratos directos."),
    ],
)
def test_los_anos_sin_porcentaje_se_dicen(anios, directos, texto):
    assert frases.anios_sin_porcentaje(anios, directos) == texto


@pytest.mark.parametrize(
    ("anios", "texto"),
    [
        ((), ""),
        ((2021,), "Sin 2021: de menos de 30 contratos se sabe cuánto cambiaron."),
        ((2023, 2021), "Sin 2021 y 2023: de menos de 30 contratos se sabe cuánto cambiaron."),
    ],
)
def test_los_anos_sin_cambios_se_dicen(anios, texto):
    """Una entidad puede firmar 31 contratos y que de 29 se sepa: no es que haya firmado pocos."""
    assert frases.anios_sin_cambios(anios) == texto


@pytest.mark.parametrize(
    ("anios", "texto"),
    [
        ((), ""),
        ((2027,), "2027 todavía recibe firmas."),
        # Los primeros diez días de enero, el anterior tampoco se da por terminado.
        ((2027, 2026), "2026 y 2027 todavía reciben firmas."),
    ],
)
def test_los_anos_sin_terminar_se_dicen(anios, texto):
    assert frases.todavia_reciben_firmas(anios) == texto


@pytest.mark.parametrize(
    ("nota", "de_procesos", "texto"),
    [
        ("Menos de 30 contratos", False, "Menos de 30 contratos"),
        ("Año sin restricción", False, "Año sin restricción"),
        ("Año incompleto", False, "Año incompleto: todavía llegan firmas"),
        # Sin fila en la tabla: no hay nada que contar.
        (None, True, "Sin procesos competitivos"),
        (None, False, "Sin contratos que contar"),
    ],
)
def test_una_fila_sin_cifra_dice_por_que(nota, de_procesos, texto):
    assert frases.nota_de_la_cifra(nota, de_procesos) == texto


@pytest.mark.parametrize(
    ("valor", "texto"),
    [
        (0, "$0"),
        (950_000, "$950.000"),
        (9_999_999, "$9.999.999"),
        (10_000_000, "$10 millones"),
        (21_300_000_000, "$21.300 millones"),
        (999_999_000_000, "$999.999 millones"),
        (1_000_000_000_000, "$1,00 billones"),
        (5_970_000_000_000, "$5,97 billones"),
        (32_400_000_000_000, "$32,40 billones"),
    ],
)
def test_los_valores_se_leen(valor, texto):
    assert frases.pesos(valor) == texto


@pytest.mark.parametrize(
    ("fraccion", "decimales", "texto"),
    [
        (0.5, 0, "50 %"),
        (0.125, 0, "13 %"),
        (0.285, 0, "29 %"),  # En binario, 0,285 es un poco menos.
        (0.1249999, 0, "12 %"),
        (0.0345, 1, "3,5 %"),
        (17.12, 0, "1.712 %"),
        (0, 0, "0 %"),
    ],
)
def test_la_mitad_se_redondea_hacia_arriba(fraccion, decimales, texto):
    assert frases.porcentaje(fraccion, decimales) == _dice(texto)
