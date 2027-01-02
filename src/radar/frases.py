"""Las frases del tablero: qué dice cada página arriba, y cada texto chico que lleva un número.

Cada función recibe las cifras ya calculadas (``radar.tablero``) y devuelve el texto que tiene que
mostrar Power BI, letra por letra. Un porcentaje llega como fracción, o ``None`` si sale de menos de
30 contratos o procesos: entonces la frase dice cuántos son. ``anio`` es ``None`` si hay varios años
escogidos. Un texto vacío quiere decir que ahí no se muestra nada.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

MINIMO = 30
# Con menos pares no hay mediana ni cuartiles.
MINIMO_DE_PARES = 5
MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
SIN_CONTRATOS = "No hay contratos firmados con estos filtros."
POCOS = "Con menos de 30 no se sacan porcentajes."
# El espacio que no se corta: un «88 %» no queda partido en dos renglones.
_FIJO = "\u00a0"


# --- Cómo se escribe un número -------------------------------------------------------------------


def entero(numero: float) -> str:
    return _numero(numero, 0)


def porcentaje(fraccion: float, decimales: int = 0) -> str:
    return f"{_numero(Decimal(_quince(fraccion)) * 100, decimales)}{_FIJO}%"


def pesos(valor: float) -> str:
    """Con todas sus cifras, en millones o en billones, según el tamaño."""
    if valor < 10_000_000:
        return f"${entero(valor)}"
    if valor < 1_000_000_000_000:
        return f"${entero(valor / 1_000_000)} millones"
    return f"${_numero(valor / 1_000_000_000_000, 2)} billones"


def fecha(dia: date) -> str:
    return f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"


def _numero(numero: float | Decimal, decimales: int) -> str:
    """Con punto de miles y coma decimal. La mitad sube, como en ``FORMAT``."""
    valor = numero if isinstance(numero, Decimal) else Decimal(_quince(numero))
    redondo = valor.quantize(Decimal(1).scaleb(-decimales), ROUND_HALF_UP)
    return f"{redondo:,}".translate(str.maketrans(",.", ".,"))


def _quince(numero: float) -> str:
    """Las quince cifras que guarda un decimal de máquina: 0,285 y no 0,28499999999999998."""
    return f"{numero:.15g}"


def _cuantos(numero: int, uno: str, varios: str) -> str:
    return f"{entero(numero)} {uno if numero == 1 else varios}"


def _extremos(cuantos: int) -> str:
    return _cuantos(cuantos, "valor extremo", "valores extremos")


def _juntar(*partes: str) -> str:
    return " ".join(parte for parte in partes if parte)


def _del_anio(anio: int | None) -> str:
    return f"de {anio}" if anio else "de los años escogidos"


def _contratos(cuantos: int, anio: int | None) -> str:
    return _cuantos(cuantos, "contrato", "contratos") + (f" de {anio}" if anio else "")


# --- La frase de cada página ---------------------------------------------------------------------


def resumen(
    anio: int | None,
    entidades: int,
    contratos: int,
    directa: float | None,
    mes: str | None,
    del_mes: float | None,
    escogida: bool,
) -> str:
    """``escogida``: hay una sola entidad en el filtro. ``mes`` es el que tuvo más firmas."""
    if not contratos:
        return SIN_CONTRATOS
    quien = (
        "esta entidad firmó"
        if escogida
        else _cuantos(entidades, "entidad firmó", "entidades firmaron")
    )
    cuando = f"En {anio}" if anio else "En los años escogidos"
    primera = f"{cuando}, {quien} {_contratos(contratos, None)}."
    if directa is None or del_mes is None:
        return _juntar(primera, POCOS)
    return _juntar(
        primera,
        f"El {porcentaje(directa)} fue por contratación directa, y el {porcentaje(del_mes)} se "
        f"firmó en {mes}.",
    )


def como_contratan(
    contratos: int,
    directa: float | None,
    sin_servicios: int,
    directa_sin: float | None,
    otra: str | None,
    parte_otra: float | None,
) -> str:
    """``otra`` es la mayor de las no directas, sin contar la prestación de servicios."""
    if not contratos:
        return SIN_CONTRATOS
    if directa is None:
        son = "Es" if contratos == 1 else "Son"
        return f"{son} {_contratos(contratos, None)}. {POCOS}"
    primera = f"De cada 100 contratos, {_de_cien(directa, 'es directo', 'son directos')}."
    if not sin_servicios:
        return _juntar(primera, "Todos son de prestación de servicios.")
    if directa_sin is None:
        quedan = "queda" if sin_servicios == 1 else "quedan"
        return _juntar(
            primera,
            f"Sin contar la prestación de servicios {quedan} {entero(sin_servicios)}, y con menos "
            "de 30 no se sacan porcentajes.",
        )
    son = "es" if _cien(directa_sin) == "1" else "son"
    segunda = f"Sin contar la prestación de servicios, {son} {_cien(directa_sin)}"
    if otra and parte_otra is not None:
        segunda += f", y {_de_cien(parte_otra, 'va', 'van')} por {otra}"
    return _juntar(primera, f"{segunda}.")


def _cien(parte: float) -> str:
    return porcentaje(parte).removesuffix(f"{_FIJO}%")


def _de_cien(parte: float, uno: str, varios: str) -> str:
    return f"{_cien(parte)} {uno if _cien(parte) == '1' else varios}"


def competencia(
    procesos: int,
    un_oferente: float | None,
    contratos: int,
    proveedores: int,
    diez_mayores: float | None,
) -> str:
    """``procesos`` son todos, digan o no cuántos oferentes tuvieron.

    ``proveedores`` es cero si no hay valor que repartir.
    """
    if not contratos:
        return SIN_CONTRATOS
    if un_oferente is not None:
        primera = (
            f"En el {porcentaje(un_oferente)} de los procesos competitivos se presentó un solo "
            "oferente."
        )
    elif not procesos:
        primera = "No hubo procesos competitivos."
    else:
        cuantos = _cuantos(procesos, "proceso competitivo", "procesos competitivos")
        primera = f"Hubo {cuantos}, y " + (
            "con menos de 30 no se sacan porcentajes."
            if procesos < MINIMO
            else "menos de 30 dicen cuántos oferentes tuvieron."
        )
    segunda = ""
    if proveedores == 1:
        segunda = "Todo el valor va a un solo proveedor."
    elif 1 < proveedores <= 10:
        segunda = f"Todo el valor va a {proveedores} proveedores."
    elif proveedores and diez_mayores is not None:
        segunda = f"Los 10 mayores proveedores reciben el {porcentaje(diez_mayores)} del valor."
    return _juntar(primera, segunda)


def cambios(
    anio: int | None,
    contratos: int,
    subio: float | None,
    se_alargo: float | None,
    aumentos: int,
    de_40_a_50: float | None,
) -> str:
    if not contratos:
        return SIN_CONTRATOS
    if subio is None and se_alargo is None:
        son = "Es" if contratos == 1 else "Son"
        if contratos < MINIMO:
            return f"{son} {_contratos(contratos, anio)}. {POCOS}"
        return f"{son} {_contratos(contratos, anio)}, y de menos de 30 se sabe cuánto cambiaron."
    cambiaron = [
        f"el {porcentaje(parte)} {que}"
        for parte, que in ((subio, "subió de valor"), (se_alargo, "se alargó"))
        if parte is not None
    ]
    de_cuales = f"de {anio}" if anio else "escogidos"
    segunda = ""
    if aumentos >= MINIMO and de_40_a_50 is not None:
        segunda = (
            f"El {porcentaje(de_40_a_50)} de los aumentos quedó entre el {porcentaje(0.4)} y el "
            f"{porcentaje(0.5)}."
        )
    return _juntar(f"De los contratos {de_cuales}, {' y '.join(cambiaron)}.", segunda)


def alertas(altas: int, en_plazo: int) -> str:
    if not altas:
        return "Ningún contrato está en prioridad Alta. Eso no quiere decir que estén bien."
    primera = _cuantos(altas, "contrato está", "contratos están") + " en prioridad Alta"
    if altas == 1:
        segunda = "sigue en plazo: conviene empezar por ese" if en_plazo else "no sigue en plazo"
    elif not en_plazo:
        segunda = "ninguno sigue en plazo"
    else:
        esos = "ese" if en_plazo == 1 else "esos"
        segunda = f"{_cuantos(en_plazo, 'sigue', 'siguen')} en plazo: conviene empezar por {esos}"
    return f"{primera}, y {segunda}."


def entidad(
    anio: int | None,
    contratos: int | None,
    valor: float | None,
    pares: int | None,
    aparta: str | None,
    cifra: float | None,
    mediana: float | None,
    extremos: int,
) -> str:
    """``aparta`` es el indicador que más se aleja de sus pares, o ``None`` si ninguno se aleja."""
    if contratos is None:
        return "Escoge una entidad para ver su ficha."
    if anio is None:
        return "Escoge un solo año para ver la ficha."
    if not contratos:
        return f"No firmó contratos en {anio}."
    if contratos < MINIMO:
        segunda = f"{_son_pocos(contratos)} para compararla."
    elif (pares or 0) < MINIMO_DE_PARES:
        segunda = "No hay cinco entidades parecidas para compararla."
    elif aparta is None or cifra is None or mediana is None:
        segunda = "Está dentro de lo usual entre sus pares."
    else:
        decimales = 1 if porcentaje(cifra) == porcentaje(mediana) else 0
        segunda = (
            f"Se aparta de sus pares en {aparta}: el {porcentaje(cifra, decimales)}, frente al "
            f"{porcentaje(mediana, decimales)}."
        )
    return _juntar(
        f"Firmó {_contratos(contratos, None)} en {anio}{_por(valor)}.",
        segunda,
        _no_suma(extremos),
    )


def proveedor(
    contratos: int | None,
    entidades: int,
    desde: int | None,
    hasta: int | None,
    valor: float | None,
    mayor: float | None,
    extremos: int,
    protegido: bool | None,
) -> str:
    """``mayor`` es la parte del valor que viene de la entidad que más le contrata."""
    if contratos is None:
        return "Escoge un proveedor para ver su ficha."
    if protegido:
        return "No tiene ficha: es una persona, un consorcio o un caso con duda."
    if not contratos:
        return "No tiene contratos firmados con estos filtros."
    con_quien = "una sola entidad" if entidades == 1 else f"{entero(entidades)} entidades"
    cuando = f"en {hasta}" if desde == hasta else f"entre {desde} y {hasta}"
    segunda = ""
    if entidades > 1 and mayor is not None:
        segunda = f"El {porcentaje(mayor)} de ese valor viene de una sola."
    return _juntar(
        f"Tuvo {_contratos(contratos, None)} con {con_quien} {cuando}{_por(valor)}.",
        segunda,
        _no_suma(extremos),
    )


def calidad(contratos: int, corte: date, revisiones: int, sobre_su_limite: int) -> str:
    pasan = (
        _cuantos(sobre_su_limite, "pasa", "pasan") if sobre_su_limite else "ninguna pasa"
    ) + " su límite"
    return (
        f"Salen de {_contratos(contratos, None)} de SECOP II, con corte al {fecha(corte)}. De "
        f"{entero(revisiones)} revisiones de calidad, {pasan}."
    )


def _por(valor: float | None) -> str:
    return f", por {pesos(valor)}" if valor else ""


def _no_suma(extremos: int) -> str:
    return f"No suma {_extremos(extremos)}." if extremos else ""


def _son_pocos(cuantos: int) -> str:
    return "Es muy poco" if cuantos == 1 else "Son muy pocos"


# --- Los textos chicos ---------------------------------------------------------------------------
# 1 · Resumen


def por_valor(valor: float) -> str:
    return f"Por {pesos(valor)}"


def sin_extremos(valor: float, extremos: int) -> str:
    return f"{pesos(valor)} sin {_extremos(extremos)}" if extremos else ""


def directos_sin_servicios(sin_servicios: int, directa_sin: float | None) -> str:
    if not sin_servicios:
        return "Todos son de prestación de servicios"
    if directa_sin is None:
        quedan = "queda" if sin_servicios == 1 else "quedan"
        return f"Sin la prestación de servicios {quedan} {entero(sin_servicios)}"
    return f"Sin la prestación de servicios, el {porcentaje(directa_sin)}"


def de_los_procesos(uno: int, procesos: int) -> str:
    """``procesos`` son los que dicen cuántos oferentes tuvieron."""
    if procesos < MINIMO:
        return de_cuantos_procesos(procesos)
    return f"{entero(uno)} {de_cuantos_procesos(procesos)}"


def de_los_proveedores(proveedores: int) -> str:
    return f"de {_cuantos(proveedores, 'proveedor', 'proveedores')}"


def subio_de_valor(parte: float | None) -> str:
    return "" if parte is None else f"El {porcentaje(parte)} subió de valor"


def siguen_en_plazo(cuantos: int) -> str:
    return f"{_cuantos(cuantos, 'sigue', 'siguen') if cuantos else 'Ninguno sigue'} en plazo"


def firmados_cada_mes(
    hasta: int, entidades_en_2021: int | None, entidades_hasta: int | None
) -> str:
    """Con una entidad escogida no se dice cuántas firman: llegan en ``None``."""
    primera = "Contratos firmados cada mes desde 2021, con la cifra del más alto de cada año."
    if entidades_en_2021 is None or entidades_hasta is None:
        return primera
    return (
        f"{primera} En 2021 firmaron {_cuantos(entidades_en_2021, 'entidad', 'entidades')} y en "
        f"{hasta}, {entero(entidades_hasta)}: entrar a SECOP II no es contratar más."
    )


# 2 · Cómo contratan


def valor_por_tipo(anio: int | None, extremos: int, en_millones: bool) -> str:
    unidad = "millones" if en_millones else "miles de millones"
    return _juntar(
        f"Valor {_del_anio(anio)}, en {unidad} de pesos de diciembre de 2025.",
        f"Sin {_extremos(extremos)}." if extremos else "",
    )


def ley_de_garantias(
    con: int, parte_con: float | None, sin: int, parte_sin: float | None, mes: str
) -> str:
    """``con`` y ``sin``: el último año completo con la restricción y el último sin ella."""
    if parte_con is None or parte_sin is None:
        return "Son muy pocos contratos directos para comparar los dos años."
    return (
        f"En {con}, el {porcentaje(parte_con)} de los contratos directos del año se firmó en "
        f"{mes}. En {sin}, sin restricción, fue el {porcentaje(parte_sin)}."
    )


def anios_sin_porcentaje(anios: Sequence[int], directos: bool = False) -> str:
    """Un año que no sale en un gráfico de porcentajes no desaparece sin explicación."""
    return _sin_anios(anios, f"firmó menos de 30 contratos{' directos' if directos else ''}")


def todavia_reciben_firmas(anios: Sequence[int]) -> str:
    """Los que no han terminado: no se comparan con los demás. A principios de enero son dos."""
    if not anios:
        return ""
    return f"{_lista(anios)} todavía {'recibe' if len(anios) == 1 else 'reciben'} firmas."


def _sin_anios(anios: Sequence[int], por_que: str) -> str:
    return f"Sin {_lista(anios)}: {por_que}." if anios else ""


def _lista(anios: Sequence[int]) -> str:
    *otros, ultimo = (str(anio) for anio in sorted(anios))
    return f"{', '.join(otros)} y {ultimo}" if otros else ultimo


def celda_del_mapa(parte: float | None, restringido: bool) -> str:
    """Debajo del 1 % lleva un decimal. El «○» marca los meses con la restricción puesta."""
    if parte is None:
        return ""
    texto = porcentaje(parte, 1 if 0 < parte < 0.01 else 0)
    return f"{texto} ○" if restringido else texto


# 3 · Competencia


def segun_sus_oferentes(anio: int | None, procesos: int, sin_dato: int) -> str:
    de_cuando = f" de {anio}" if anio else ""
    if not procesos:
        return f"Ningún proceso competitivo{de_cuando} terminó en contrato."
    if procesos == 1:
        primera = f"El único proceso competitivo{de_cuando} que terminó en contrato"
    else:
        primera = (
            f"Los {entero(procesos)} procesos competitivos{de_cuando} que terminaron en contrato"
        )
    segunda = ""
    if sin_dato:
        segunda = _cuantos(sin_dato, "no dice cuántos tuvo", "no dicen cuántos tuvieron") + "."
    return _juntar(f"{primera}, según sus oferentes.", segunda)


def de_cuantos_procesos(procesos: int) -> str:
    if not procesos:
        return "No hay procesos con ese dato"
    cuantos = _cuantos(procesos, "proceso", "procesos")
    if procesos < MINIMO:
        return f"Solo {cuantos}: {_son_pocos(procesos).lower()} para calcularlo"
    return f"de {cuantos}"


def todas_juntas(parte: float | None) -> str:
    return "" if parte is None else f"Todas juntas: {porcentaje(parte)}"


def cuantos_proveedores(anio: int | None, proveedores: int) -> str:
    if not proveedores:
        return SIN_CONTRATOS
    son = "Es" if proveedores == 1 else "Son"
    return (
        f"{son} {_cuantos(proveedores, 'proveedor', 'proveedores')}. Valor {_del_anio(anio)}, sin "
        "extremos."
    )


def mediana(valor: float | None) -> str:
    return "" if valor is None else f"Mediana: {entero(valor)}"


# 4 · Cambios


def anios_sin_cambios(anios: Sequence[int]) -> str:
    return _sin_anios(anios, "de menos de 30 contratos se sabe cuánto cambiaron")


def cedidos_y_suspendidos(anio: int | None, cedidos: int, suspendidos: int) -> str:
    inicio = f"De los de {anio}, además, " if anio else "Además, "
    cedio = _cuantos(cedidos, "se cedió", "se cedieron") if cedidos else "ninguno se cedió"
    suspendio = (
        _cuantos(suspendidos, "se suspendió", "se suspendieron")
        if suspendidos
        else "ninguno se suspendió"
    )
    return f"{inicio}{cedio} a otro proveedor y {suspendio}."


def cuanto_subieron(anio: int | None, contratos: int) -> str:
    return _los_que(
        anio,
        contratos,
        ("subió de valor", "subieron de valor"),
        (
            "según cuánto subió (en % de lo que valía al firmarse)",
            "según cuánto subieron (en % de lo que valían al firmarse)",
        ),
    )


def cuanto_se_alargaron(anio: int | None, contratos: int) -> str:
    segun = "según los días agregados"
    return _los_que(anio, contratos, ("se alargó", "se alargaron"), (segun, segun))


def _los_que(
    anio: int | None, contratos: int, hizo: tuple[str, str], segun: tuple[str, str]
) -> str:
    de_cuando = f" de {anio}" if anio else ""
    if not contratos:
        return f"Ningún contrato{de_cuando} {hizo[0]}."
    if contratos == 1:
        return f"El único contrato{de_cuando} que {hizo[0]}, {_fijar(segun[0])}."
    return f"Los {entero(contratos)} contratos{de_cuando} que {hizo[1]}, {_fijar(segun[1])}."


def _fijar(texto: str) -> str:
    return texto.replace(" %", f"{_FIJO}%")


# 5 · Alertas


def en_plazo(cuantos: int) -> str:
    return f"{entero(cuantos)} en plazo"


def por_que_salio(contrato: str | None) -> str:
    if contrato is None:
        return "Escoge un contrato de la lista para ver por qué salió"
    return f"Por qué salió el contrato {contrato}"


_TIPOS = {
    "Otro": "Es un contrato de otro tipo.",
    "Decreto 092 de 2017": "Es un contrato con una entidad sin ánimo de lucro (Decreto 092).",
    None: "No dice de qué tipo es.",
}


def reglas_evaluadas(tipo: str | None, aplicables: int | None, evaluadas: int | None) -> str:
    """``None`` en las dos cuentas: no hay un contrato escogido."""
    if aplicables is None or evaluadas is None:
        return ""
    primera = _TIPOS[tipo] if tipo in _TIPOS else f"Es un contrato de {str(tipo).lower()}."
    if evaluadas == aplicables:
        return f"{primera} Se pudieron evaluar las {aplicables} reglas que le aplican."
    pudo = "Se pudo evaluar" if evaluadas == 1 else "Se pudieron evaluar"
    return (
        f"{primera} {pudo} {evaluadas} de las {aplicables} reglas que le aplican: para las demás "
        "falta un dato."
    )


# 6 · Ficha de entidad


def quienes_son_sus_pares(
    anio: int | None, contratos: int | None, pares: int | None, especial: bool | None
) -> str:
    """``especial``: la entidad firma la mitad o más por régimen especial, y sus pares también."""
    if anio is None or contratos is None:
        return ""
    if contratos < MINIMO:
        return "Con menos de 30 contratos no se compara con otras."
    con_treinta = f"con 30 contratos o más en {anio}"
    if not pares:
        return f"Ninguna otra entidad {con_treinta} se le parece."
    contrata = ("" if especial else "no ") + ("contrata" if pares == 1 else "contratan")
    como = f"{contrata} sobre todo por régimen especial"
    if pares < MINIMO_DE_PARES:
        cuantas = _cuantos(pares, "entidad", "entidades")
        poco = "es muy poco" if pares == 1 else "son muy pocas"
        return f"Solo hay {cuantas} más {con_treinta} que {como}: {poco} para comparar."
    return f"Las otras {entero(pares)} entidades {con_treinta} que, como ella, {como}."


def nota_de_la_cifra(nota: str | None, de_procesos: bool) -> str:
    """Por qué una fila no tiene cifra. Sin nota, la tabla no trae la fila: no hay qué contar."""
    if nota == "Año incompleto":
        return "Año incompleto: todavía llegan firmas"
    return nota or ("Sin procesos competitivos" if de_procesos else "Sin contratos que contar")


def sus_pares(mediana: float | None, decimales: int) -> str:
    if mediana is None:
        return "Sin pares para comparar"
    return f"Sus pares: {_numero(mediana, decimales)}"


def en_el_atlantico(dias: float | None) -> str:
    return "" if dias is None else f"En el Atlántico: {entero(dias)}"


def parte_del_valor(anio: int | None) -> str:
    return f"Parte del valor {_del_anio(anio)}."


def competitivos_en_alta(parte: float | None, nota: str | None) -> str:
    """I12 cuenta los contratos de todos sus proveedores, también los que no se listan."""
    if parte is not None:
        cuantos = (
            f"El {porcentaje(parte, 1)} de sus contratos competitivos está"
            if parte
            else "Ninguno de sus contratos competitivos está"
        )
        return f"{cuantos} en prioridad Alta, contando a todos sus proveedores."
    if nota == "Por privacidad":
        return (
            "Qué parte de sus contratos competitivos está en prioridad Alta no se muestra, por "
            "privacidad."
        )
    if nota:
        return (
            "Tiene menos de 30 contratos competitivos: son muy pocos para decir qué parte está en "
            "prioridad Alta."
        )
    return "No tiene contratos competitivos con estos filtros."


# 7 · Ficha de proveedor


def parte_de_cada_entidad(desde: int | None, hasta: int | None) -> str:
    if desde is None:
        return ""
    cuando = f"en {hasta}" if desde == hasta else f"de {desde} a {hasta}"
    return f"Parte del valor de sus contratos que viene de cada una, {cuando}."


def cuantos_contratos(contratos: int) -> str:
    return _contratos(contratos, None) if contratos else ""


def cuantos_revisar(para_revisar: int, contratos: int) -> str:
    """Lo que no tiene alertas no está comprobado: la frase lo dice siempre que haya alguno."""
    if not contratos:
        return ""
    if not para_revisar:
        if contratos == 1:
            return "Su único contrato no tiene alertas, y eso no quiere decir que esté bien."
        return (
            f"Ninguno de sus {entero(contratos)} contratos tiene alertas, y eso no quiere decir "
            "que estén bien."
        )
    otros = contratos - para_revisar
    if not otros:
        return "Es el único que tiene." if contratos == 1 else f"Son los {contratos} que tiene."
    son = "Es" if para_revisar == 1 else "Son"
    en_los_otros, esten = (
        ("el otro", "esté") if otros == 1 else (f"los otros {entero(otros)}", "estén")
    )
    return (
        f"{son} {entero(para_revisar)} de {entero(contratos)}. En {en_los_otros} no hay alertas, y "
        f"eso no quiere decir que {esten} bien."
    )


def de_quien_hay_ficha(con_ficha: int, proveedores: int) -> str:
    return (
        f"Solo de las empresas que muestran su nombre: {entero(con_ficha)} de "
        f"{_cuantos(proveedores, 'proveedor', 'proveedores')}. Las personas, los consorcios y los "
        "casos con duda salen con un seudónimo, no tienen ficha y solo cuentan en las cifras de "
        "cada entidad."
    )


# 8 · Calidad, y el pie de todas


def que_cubre(desde: date) -> str:
    return (
        "Contratos de SECOP II de entidades del Atlántico, firmados desde "
        f"{MESES[desde.month - 1]} de {desde.year}."
    )


def cada_cuanto_cambia(corte: date) -> str:
    return f"Cada lunes, con la foto de la semana. Esta es la del {fecha(corte)}."


def fecha_de_los_datos(corte: date) -> str:
    return f"Datos al {fecha(corte)}"
