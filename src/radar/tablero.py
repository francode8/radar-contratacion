"""Las cifras y las frases que el tablero tiene que mostrar, calculadas por otro camino.

Power BI las calcula con DAX. Aquí salen de los mismos Parquet: ``radar.cuentas`` cuenta, este
módulo divide y ``radar.frases`` redacta. Si los dos caminos no dan lo mismo, uno está mal.

Uso: ``make cifras-tablero`` (o ``python -m radar.tablero``), después de ``make export``. Escribe
las esperadas en ``data/tablero/esperadas.csv``. Con ``LEIDAS=<archivo.csv>`` las compara con las
que dio Power BI: dice qué medida no coincide y en cuántas filas, y no nombra a nadie.

Cada cifra tiene un corte (``consulta``) y una ``clave``, que son los filtros: en el corte
«general», «2026·Sin ella» es el año 2026 sin la prestación de servicios. ``medida`` es el nombre en
Power BI. Un ``valor`` vacío es lo que allá sale en blanco.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from datetime import date
from decimal import Decimal
from itertools import accumulate, chain
from pathlib import Path
from typing import Any, NamedTuple

import duckdb

from radar import frases, rutas
from radar.avisos import mostrar_error
from radar.cuentas import (
    DESDE,
    EN_LA_FRASE,
    OPCIONES,
    Datos,
    Filtros,
    TableroError,
    consultar,
    contar,
    leer,
    parte,
    por,
    ultimo_completo,
)
from radar.frases import MESES, MINIMO

_RAIZ = Path(__file__).resolve().parents[2]
RUTA_EXPORT = _RAIZ / "data" / "export"
SALIDA = _RAIZ / "data" / "tablero" / "esperadas.csv"

# Una cifra se aparta de sus pares si queda a más de estos anchos de la mitad central, contados
# desde su borde. Es la regla de Tukey, la de los diagramas de caja.
LEJOS = 1.5
CABEN = 7  # Los tipos de contrato que se ven por separado. Los demás van en una sola barra.
MAYORES = (("10", 10), ("50", 50), ("100", 100), ("500", 500), ("1.000", 1_000), ("5.000", 5_000))
MIL_MILLONES = 1e11  # Desde cien mil millones, los ejes de valor van en miles de millones.
CAMBIARON = ("pct_contratos_con_adicion", "pct_contratos_con_dias")
# Las filas de la ficha que salen de procesos, y las dos que van debajo del gráfico, con los
# decimales que se muestran.
DE_PROCESOS = ("pct_un_oferente", "oferentes_promedio")
DECIMALES = {"oferentes_promedio": 1, "hhi": 0}

type Valor = float | str | None
type Medidas = dict[str, Valor]
type Filas = Iterator[tuple[str, Medidas]]  # Cada clave, con sus medidas.


class Cifra(NamedTuple):
    consulta: str
    clave: str
    medida: str
    valor: Valor


def esperadas(carpeta: Path, anio: int) -> list[Cifra]:
    """Todas las cifras, con ``anio`` en el filtro de año."""
    with duckdb.connect() as con:
        leer(con, carpeta)
        datos = contar(con, anio)
        cortes: dict[str, Filas] = {
            "general": _general(datos),
            "entidad": chain(_entidades(datos), _proveedores_de_cada_entidad(con, datos)),
            "proveedor": _proveedores(con),
            "periodo": chain(_anios(datos), _meses(con, datos)),
            "modalidad": chain(_grupos_por_anio(con, datos), _modalidades(con, anio)),
            "tipo": _tipos(con, anio),
            "aumento": _grupos(con, anio, "aumento", "Subieron de valor"),
            "días": _grupos(con, anio, "dias", "Se alargaron"),
            "oferentes": _oferentes(con, anio),
            "mayores": _mayores(con, datos),
            "prioridad": _prioridades(con),
            "regla": _reglas(con),
            "contrato": _por_que(con),
            "comparación": _comparacion(datos),
        }
        return [
            Cifra(consulta, clave, medida, _limpio(valor))
            for consulta, filas in cortes.items()
            for clave, medidas in filas
            for medida, valor in medidas.items()
        ]


def comparar(esperadas: Sequence[Cifra], leidas: Sequence[Cifra]) -> list[str]:
    """Qué medidas no dan lo mismo y en cuántas filas. Vacío si todo coincide.

    Dos números son iguales si difieren en menos de una milmillonésima parte; dos textos, si son
    idénticos. No dice en qué fila: la clave puede nombrar a una entidad.
    """
    espera = {cifra[:3]: cifra.valor for cifra in esperadas if cifra.valor is not None}
    lee = {cifra[:3]: cifra.valor for cifra in leidas if cifra.valor is not None}
    total = Counter(medida for _, _, medida in espera)
    distintas = Counter(
        fila[2] for fila in espera.keys() & lee.keys() if not _iguales(espera[fila], lee[fila])
    )
    faltan = Counter(medida for _, _, medida in espera.keys() - lee.keys())
    sobran = Counter(medida for _, _, medida in lee.keys() - espera.keys())
    return [
        f"{medida}: "
        + "; ".join(
            f"{una if cuantas[medida] == 1 else varias} {cuantas[medida]}{de}"
            for cuantas, una, varias, de in (
                (distintas, "no coincide", "no coinciden", f" de {total[medida]}"),
                (faltan, "falta", "faltan", f" de {total[medida]}"),
                (sobran, "sobra", "sobran", ""),
            )
            if cuantas[medida]
        )
        for medida in sorted(distintas | faltan | sobran)
    ]


def _iguales(uno: Valor, otro: Valor) -> bool:
    if isinstance(uno, str) or isinstance(otro, str):
        return uno == otro
    return math.isclose(uno, otro, rel_tol=1e-9)


def _limpio(valor: Any) -> Valor:
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, date):
        return valor.isoformat()
    return None if valor == "" else valor


# --- Las páginas, con sus filtros ----------------------------------------------------------------


def _general(d: Datos) -> Filas:
    """El departamento, en el año escogido y en todos."""
    for anio in (d.anio, None):
        for opcion in OPCIONES:
            medidas = _pagina(d, Filtros(None, anio, opcion)) | _sin_filtros(d)
            yield f"{anio or 'Todos'}·{opcion}", medidas


def _entidades(d: Datos) -> Filas:
    """Cada entidad, en el año escogido."""
    for entidad in d.entidades:
        for opcion in OPCIONES:
            yield f"{entidad}·{opcion}", _pagina(d, Filtros(entidad, d.anio, opcion))


def _pagina(d: Datos, f: Filtros) -> Medidas:
    """Lo que dicen las páginas 1 a 6 con esos filtros."""
    firmas, modificados = d.firmas[f], d.modificados[f]
    procesos = d.procesos[f.entidad, f.anio]
    contratos = firmas["contratos"]
    cifras: Medidas = {
        "Contratos firmados": contratos or None,
        "Entidades que firmaron": firmas["entidades"] or None,
        "Proveedores con contrato": firmas["proveedores"] or None,
        "Valor": firmas["valor"] if contratos else None,
        "Valor con extremos": firmas["con_extremos"] if contratos else None,
        "Extremos por fuera": firmas["extremos"] or None,
        "% de contratos directos": parte(firmas["directos"], contratos),
        "% directos sin servicios": parte(firmas["directos_sin"], firmas["sin_servicios"]),
        "Procesos competitivos": procesos["procesos"] or None,
        "Con un solo oferente": procesos["con_uno"] or None,
        "% con un solo oferente": parte(procesos["con_uno"], procesos["con_dato"]),
        "Oferentes por proceso": parte(procesos["oferentes"], procesos["con_dato"]),
        "Días para ofertar": _dias_para_ofertar(procesos),
        "Días para ofertar en el Atlántico": _dias_para_ofertar(d.procesos[None, f.anio]),
        "Concentración (HHI)": _concentracion(d, f.entidad, f.opcion),
        "Mediana de la concentración": _mediana_de_la_concentracion(d, f),
        "Subieron de valor": firmas["subieron"] or None,
        "Se alargaron": firmas["se_alargaron"] or None,
        "% que subió de valor": d.cambio("pct_contratos_con_adicion", f),
        "% que se alargó": d.cambio("pct_contratos_con_dias", f),
        "Aumento total del valor": d.cambio("razon_adiciones", f),
        "Aumento total del plazo": d.cambio("razon_dias", f),
        "Cedidos": modificados["cedidos"] or None,
        "Suspendidos": modificados["suspendidos"] or None,
        "Modificaciones": firmas["modificaciones"] if contratos else None,
        "Para revisar": firmas["para_revisar"],
        "En Alta": firmas["altas"],
        "Siguen en plazo": firmas["en_plazo"],
        "% de competitivos en Alta": d.en_alta.get(f.entidad, (None, None))[0],
        "Grupo de pares": d.grupos.get(f.entidad),
        "Frase de Alertas": frases.alertas(firmas["altas"], firmas["altas_en_plazo"]),
    }
    return (
        cifras
        | _textos_del_resumen(d, f)
        | _textos_de_como_contratan(d, f)
        | _textos_de_competencia(d, f)
        | _textos_de_cambios(d, f)
        | _textos_de_la_ficha(d, f)
    )


def _textos_del_resumen(d: Datos, f: Filtros) -> Medidas:
    firmas, procesos = d.firmas[f], d.procesos[f.entidad, f.anio]
    contratos, el_mes = firmas["contratos"], d.el_mes[f]
    # Con una entidad escogida no hay cuántas comparar.
    entidades = [
        d.firmas[None, anio, f.opcion]["entidades"] if f.entidad is None and d.ultimo else None
        for anio in (DESDE, d.ultimo)
    ]
    sin_servicios = firmas["sin_servicios"]
    directos = parte(firmas["directos_sin"], sin_servicios)
    medidas: Medidas = {
        "Frase de Resumen": frases.resumen(
            f.anio,
            firmas["entidades"],
            contratos,
            parte(firmas["directos"], contratos),
            MESES[el_mes["mes"] - 1] if contratos else None,
            parte(el_mes["cuantos"], contratos),
            escogida=f.entidad is not None,
        ),
        "Texto de un solo oferente": frases.de_los_procesos(
            procesos["con_uno"], procesos["con_dato"]
        ),
        "Texto de los que subieron": frases.subio_de_valor(
            d.cambio("pct_contratos_con_adicion", f)
        ),
        "Texto de los firmados cada mes": frases.firmados_cada_mes(d.ultimo, *entidades),
    }
    if contratos:
        medidas |= {
            "Texto del valor": frases.por_valor(firmas["con_extremos"]),
            "Texto del valor sin extremos": frases.sin_extremos(
                firmas["valor"] or 0, firmas["extremos"]
            ),
            "Texto de los directos": frases.directos_sin_servicios(sin_servicios, directos),
            "Texto de los proveedores": frases.de_los_proveedores(firmas["proveedores"]),
        }
    if firmas["altas"]:
        medidas["Texto de los que siguen en plazo"] = frases.siguen_en_plazo(
            firmas["altas_en_plazo"]
        )
    return medidas


def _textos_de_como_contratan(d: Datos, f: Filtros) -> Medidas:
    # La frase ya trae las dos cifras, con y sin prestación de servicios: ese filtro no la mueve.
    todas = d.firmas[f._replace(opcion="Incluida")]
    sin_servicios = todas["sin_servicios"]
    especiales, competitivos = todas["especiales_sin"], todas["competitivos_sin"]
    otra = "régimen especial" if especiales >= competitivos else "un proceso competitivo"
    firmas = d.firmas[f]
    pocos = {
        que: d.completos(lambda anio, que=que: d.firmas[f._replace(anio=anio)][que] < MINIMO)
        for que in ("contratos", "directos")
    }
    medidas: Medidas = {
        "Frase de Cómo contratan": frases.como_contratan(
            todas["contratos"],
            parte(todas["directos"], todas["contratos"]),
            sin_servicios,
            parte(todas["directos_sin"], sin_servicios),
            otra if especiales or competitivos else None,
            parte(max(especiales, competitivos), sin_servicios),
        ),
        "Texto de la Ley de Garantías": _ley_de_garantias(d, f),
        "Años sin porcentaje": _y_los_que_van(d, frases.anios_sin_porcentaje(pocos["contratos"])),
        "Años sin porcentaje de directos": _y_los_que_van(
            d, frases.anios_sin_porcentaje(pocos["directos"], directos=True)
        ),
    }
    if firmas["contratos"]:
        medidas["Texto del valor por tipo"] = frases.valor_por_tipo(
            f.anio, firmas["extremos"], en_millones=(firmas["valor"] or 0) < MIL_MILLONES
        )
    return medidas


def _ley_de_garantias(d: Datos, f: Filtros) -> Valor:
    if d.restriccion is None:
        return None
    con, sin, mes = d.restriccion
    partes = [
        parte(firmas["directos_previos"], firmas["directos"])
        for firmas in (d.firmas[f._replace(anio=anio)] for anio in (con, sin))
    ]
    return frases.ley_de_garantias(con, partes[0], sin, partes[1], MESES[mes - 1])


def _y_los_que_van(d: Datos, texto: str) -> str:
    return " ".join(filter(None, (texto, frases.todavia_reciben_firmas(d.sin_terminar))))


def _textos_de_competencia(d: Datos, f: Filtros) -> Medidas:
    firmas, procesos, diez = d.firmas[f], d.procesos[f.entidad, f.anio], d.diez[f]
    un_oferente = parte(procesos["con_uno"], procesos["con_dato"])
    return {
        "Frase de Competencia": frases.competencia(
            procesos["procesos"],
            un_oferente,
            firmas["contratos"],
            firmas["proveedores"] if firmas["valor"] else 0,
            parte(diez["diez"] or 0, diez["valor"], firmas["contratos"]),
        ),
        "Texto de los oferentes": frases.segun_sus_oferentes(
            f.anio, procesos["procesos"], procesos["procesos"] - procesos["con_dato"]
        ),
        "Texto de todas juntas": frases.todas_juntas(un_oferente),
        "Texto de cuántos proveedores": frases.cuantos_proveedores(f.anio, firmas["proveedores"]),
        "Texto de la mediana": frases.mediana(_mediana_de_la_concentracion(d, f)),
    }


def _textos_de_cambios(d: Datos, f: Filtros) -> Medidas:
    firmas, modificados = d.firmas[f], d.modificados[f]
    sin_cifra = d.completos(
        lambda anio: any(d.cambio(medida, f._replace(anio=anio)) is None for medida in CAMBIARON)
    )
    medidas: Medidas = {
        "Frase de Cambios": frases.cambios(
            f.anio,
            firmas["contratos"],
            *(d.cambio(medida, f) for medida in CAMBIARON),
            firmas["subieron"],
            parte(firmas["de_40_a_50"], firmas["subieron"]),
        ),
        "Años sin porcentaje de cambios": _y_los_que_van(d, frases.anios_sin_cambios(sin_cifra)),
        "Texto de los aumentos": frases.cuanto_subieron(f.anio, firmas["subieron"]),
        "Texto de los días": frases.cuanto_se_alargaron(f.anio, firmas["se_alargaron"]),
    }
    if firmas["contratos"]:
        medidas["Texto de cesiones y suspensiones"] = frases.cedidos_y_suspendidos(
            f.anio, modificados["cedidos"], modificados["suspendidos"]
        )
    return medidas


def _textos_de_la_ficha(d: Datos, f: Filtros) -> Medidas:
    comunes: Medidas = {
        "Texto de los días en el Atlántico": frases.en_el_atlantico(
            _dias_para_ofertar(d.procesos[None, f.anio])
        ),
        "Texto de la parte del valor": frases.parte_del_valor(f.anio),
    }
    if f.entidad is None:
        sin_escoger = frases.entidad(f.anio, None, None, None, None, None, None, 0)
        return comunes | {"Frase de Ficha de entidad": sin_escoger}
    firmas, grupo = d.firmas[f], d.grupos.get(f.entidad)
    pares = sum(suyo == grupo for otra, suyo in d.grupos.items() if otra != f.entidad)
    # La que más se aparta. Si dos empatan, la primera de la lista.
    lejana = max(
        (fila for fila in d.fichas[f.entidad, f.opcion] if fila.fila.fila in EN_LA_FRASE),
        key=lambda fila: fila.distancia,
    )
    aparta = (None, None, None)
    if lejana.distancia > LEJOS:
        aparta = (EN_LA_FRASE[lejana.fila.fila], lejana.cifra, lejana.cuartiles[1])
    return comunes | {
        "Frase de Ficha de entidad": frases.entidad(
            f.anio, firmas["contratos"], firmas["valor"], pares, *aparta, firmas["extremos"]
        ),
        "Texto de los pares": frases.quienes_son_sus_pares(
            f.anio,
            d.firmas[f._replace(opcion="Incluida")]["contratos"],
            pares,
            grupo == "Régimen especial",
        ),
        "Texto de los competitivos en Alta": frases.competitivos_en_alta(
            *d.en_alta.get(f.entidad, (None, None))
        ),
    }


def _sin_filtros(d: Datos) -> Medidas:
    """Lo de la página 8, el pie de todas y quién tiene ficha."""
    todos = d.de_todos
    corte = todos["corte"]
    return {
        "Fecha de los datos": corte,
        "Frase de Calidad": frases.calidad(
            todos["contratos"], corte, todos["revisiones"], todos["pasan"]
        ),
        "Texto de qué cubre": frases.que_cubre(todos["primera"]),
        "Texto de cada cuánto cambia": frases.cada_cuanto_cambia(corte),
        "Texto de la fecha": frases.fecha_de_los_datos(corte),
        "Texto de quién tiene ficha": frases.de_quien_hay_ficha(
            todos["con_ficha"], todos["proveedores"]
        ),
        "Años sin terminar": frases.todavia_reciben_firmas(d.sin_terminar),
    }


def _dias_para_ofertar(procesos: dict[str, Any]) -> float | None:
    """La mediana, solo en mínima cuantía: cada modalidad tiene su propio mínimo de días."""
    return procesos["dias"] if procesos["con_dias"] >= MINIMO else None


def _concentracion(d: Datos, entidad: str | None, opcion: str) -> float | None:
    filas = d.fichas.get((entidad, opcion), ())
    return next((fila.cifra for fila in filas if fila.fila.medida == "hhi"), None)


def _mediana_de_la_concentracion(d: Datos, f: Filtros) -> float | None:
    """La de todas las entidades en un año, también cuando hay una escogida."""
    if f.anio is None:
        return None
    de_cada_una = (_concentracion(d, entidad, f.opcion) for entidad in d.entidades)
    con_dato = [hhi for hhi in de_cada_una if hhi is not None]
    return statistics.median(con_dato) if con_dato else None


# --- Los gráficos, uno por corte -----------------------------------------------------------------


def _anios(d: Datos) -> Filas:
    """Su eje es la tabla suelta ``Periodo``: el filtro de año no lo mueve."""
    for anio in d.anios:
        for opcion in OPCIONES:
            f = Filtros(None, anio, opcion)
            firmas = d.firmas[f]
            subio, se_alargo = (
                d.cambio(medida, f) if anio <= d.ultimo else None for medida in CAMBIARON
            )
            yield (
                f"{anio}·{opcion}",
                {
                    "Firmados en el periodo": firmas["contratos"] or None,
                    "Valor en el periodo": firmas["valor"] if firmas["contratos"] else None,
                    "Texto de cuántos contratos": frases.cuantos_contratos(firmas["contratos"]),
                    "% que subió en el periodo": subio,
                    "% que se alargó en el periodo": se_alargo,
                },
            )


def _meses(con: duckdb.DuckDBPyConnection, d: Datos) -> Filas:
    firmados = por(
        ("anio", "mes", "opcion"),
        consultar(
            con,
            "SELECT anio, mes, opcion, count(*) AS contratos, "
            "count(*) FILTER (grupo = 'Directa') AS directos FROM firmas GROUP BY ALL",
        ),
    )
    mas_alto = {
        opcion: max(
            (
                cuenta["contratos"]
                for (anio, _, otra), cuenta in firmados.items()
                if anio >= DESDE and otra == opcion
            ),
            default=None,
        )
        for opcion in OPCIONES
    }
    for fila in consultar(con, "SELECT anio, mes, restringido FROM periodo ORDER BY anio, mes"):
        anio, mes, restringido = fila.values()
        for opcion in OPCIONES:
            cuenta = firmados[anio, mes, opcion]
            contratos = cuenta["contratos"] or None
            directos = d.firmas[None, anio, opcion]["directos"]
            del_anio = parte(cuenta["directos"], directos) if anio <= d.ultimo else None
            es_el_mas_alto = mes == d.el_mes[None, anio, opcion]["mes"]
            yield (
                f"{anio}·{mes}·{opcion}",
                {
                    "Firmados en el periodo": contratos,
                    "Mes más alto del año": contratos if es_el_mas_alto else None,
                    "Mes con restricción": mas_alto[opcion] if restringido else None,
                    "% de los directos del año": del_anio,
                    "Celda del mapa": frases.celda_del_mapa(del_anio, restringido),
                },
            )


def _grupos_por_anio(con: duckdb.DuckDBPyConnection, d: Datos) -> Filas:
    for fila in consultar(
        con,
        "SELECT anio, grupo, opcion, count(*) AS cuantos FROM firmas WHERE anio <= $ultimo "
        "GROUP BY ALL",
        ultimo=d.ultimo,
    ):
        del_anio = d.firmas[None, fila["anio"], fila["opcion"]]["contratos"]
        clave = f"{fila['anio']}·{fila['grupo']}·{fila['opcion']}"
        yield clave, {"% de cada modalidad": parte(fila["cuantos"], del_anio)}


# Con su nombre completo no caben al lado de las barras.
_MAS_CORTAS = {
    "Selección Abreviada de Menor Cuantía": "Menor cuantía",
    "Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes": (
        "Menor cuantía sin manifestación de interés"
    ),
    "Selección abreviada subasta inversa": "Subasta inversa",
    "Licitación pública Obra Publica": "Licitación de obra",
    "Concurso de méritos abierto": "Concurso de méritos",
}


def _modalidades(con: duckdb.DuckDBPyConnection, anio: int) -> Filas:
    """Un solo oferente, en cada modalidad."""
    for modalidad, procesos, con_dato, con_uno in con.execute(
        """
        SELECT
            modalidad, count(*), count(n_oferentes), count(*) FILTER (n_oferentes = 1)
        FROM procesos
        WHERE anio = $anio
        GROUP BY modalidad
        """,
        {"anio": anio},
    ).fetchall():
        yield (
            _MAS_CORTAS.get(modalidad, modalidad),
            {
                "Procesos competitivos": procesos,
                "Con un solo oferente": con_uno or None,
                "% con un solo oferente": parte(con_uno, con_dato),
                "Texto de cuántos procesos": frases.de_cuantos_procesos(con_dato),
            },
        )


_OTROS_NOMBRES = {
    None: "Sin tipo",
    "Otro": "Otro tipo",
    "Decreto 092 de 2017": "Sin ánimo de lucro (Decreto 092)",
}


def _tipos(con: duckdb.DuckDBPyConnection, anio: int) -> Filas:
    """Los siete tipos con más valor, y los demás en una sola barra."""
    de_cada_opcion = defaultdict(list)
    for opcion, tipo, valor in con.execute(
        "SELECT opcion, tipo_de_contrato, sum(valor) FROM firmas "
        "WHERE anio = $anio AND NOT valor_extremo GROUP BY ALL",
        {"anio": anio},
    ).fetchall():
        de_cada_opcion[opcion].append((_OTROS_NOMBRES.get(tipo, tipo), valor))
    for opcion, tipos in de_cada_opcion.items():
        tipos.sort(key=lambda tipo: (-tipo[1], tipo[0]))
        if los_demas := [valor for _, valor in tipos[CABEN:]]:
            tipos[CABEN:] = [("Los demás tipos", sum(los_demas))]
        for nombre, valor in tipos:
            yield f"{nombre}·{opcion}", {"Valor del tipo": valor}


def _grupos(con: duckdb.DuckDBPyConnection, anio: int, columna: str, medida: str) -> Filas:
    """Cuántos contratos hay en cada grupo de aumento o de días."""
    for grupo, opcion, cuantos in con.execute(
        f"SELECT {columna}, opcion, count(*) FROM firmas "
        f"WHERE anio = $anio AND {columna} IS NOT NULL GROUP BY ALL",
        {"anio": anio},
    ).fetchall():
        yield f"{grupo}·{opcion}", {medida: cuantos}


def _oferentes(con: duckdb.DuckDBPyConnection, anio: int) -> Filas:
    for oferentes, cuantos in con.execute(
        "SELECT least(n_oferentes, 10), count(*) FROM procesos "
        "WHERE anio = $anio AND n_oferentes IS NOT NULL GROUP BY ALL",
        {"anio": anio},
    ).fetchall():
        grupo = "10 o más" if oferentes == 10 else str(oferentes)
        yield grupo, {"Procesos competitivos": cuantos}


def _mayores(con: duckdb.DuckDBPyConnection, d: Datos) -> Filas:
    """Cuánto suman los mayores proveedores, y quiénes son los diez primeros.

    Si dos tienen el mismo valor, va primero el de la clave menor: siempre salen los mismos diez.
    """
    de_cada_opcion = defaultdict(list)
    for opcion, proveedor, valor in con.execute(
        "SELECT opcion, proveedor, sum(valor) AS valor FROM firmas "
        "WHERE anio = $anio AND NOT valor_extremo GROUP BY opcion, proveedor, proveedor_key "
        "ORDER BY valor DESC, proveedor_key",
        {"anio": d.anio},
    ).fetchall():
        de_cada_opcion[opcion].append((proveedor, valor))
    for opcion, proveedores in de_cada_opcion.items():
        contratos = d.firmas[None, d.anio, opcion]["contratos"]
        acumulado = list(accumulate(valor for _, valor in proveedores))
        total = acumulado[-1]
        for etiqueta, cuantos in (*MAYORES, ("Todos", len(acumulado))):
            suman = acumulado[min(cuantos, len(acumulado)) - 1]
            yield f"{etiqueta}·{opcion}", {"% de los mayores": parte(suman, total, contratos)}
        for (proveedor, valor), suman in zip(proveedores[:10], acumulado, strict=False):
            yield (
                f"{proveedor}·{opcion}",
                {
                    "% del valor total": parte(valor, total, contratos),
                    "% acumulado": parte(suman, total, contratos),
                },
            )


def _proveedores_de_cada_entidad(con: duckdb.DuckDBPyConnection, d: Datos) -> Filas:
    for entidad, proveedor, valor in con.execute(
        "SELECT entidad, proveedor, sum(valor) FROM contratos "
        "WHERE anio = $anio AND NOT valor_extremo GROUP BY ALL",
        {"anio": d.anio},
    ).fetchall():
        todo = d.firmas[Filtros(entidad, d.anio)]
        de_la_entidad = parte(valor, todo["valor"], todo["contratos"])
        yield f"{entidad}·{proveedor}", {"% del valor de la entidad": de_la_entidad}


def _prioridades(con: duckdb.DuckDBPyConnection) -> Filas:
    for prioridad, cuantos, en_plazo in con.execute(
        "SELECT prioridad, count(*), count(*) FILTER (en_plazo) FROM contratos "
        "WHERE para_revisar GROUP BY prioridad"
    ).fetchall():
        yield (
            prioridad,
            {
                "Para revisar": cuantos,
                "Siguen en plazo": en_plazo,
                "Texto de la prioridad": frases.en_plazo(en_plazo),
            },
        )


def _reglas(con: duckdb.DuckDBPyConnection) -> Filas:
    for regla, prioridad, cuantos in con.execute(
        "SELECT nombre, prioridad, count(DISTINCT id_contrato) FROM fct_alertas "
        "INNER JOIN contratos USING (id_contrato) INNER JOIN dim_regla USING (regla_key) "
        "GROUP BY ALL"
    ).fetchall():
        yield f"{regla}·{prioridad}", {"Contratos con la regla": cuantos}


def _por_que(con: duckdb.DuckDBPyConnection) -> Filas:
    """Por qué salió cada contrato. Las reglas van por su número."""
    for contrato, tipo, aplicables, evaluadas, reglas, explicacion in con.execute(
        """
        SELECT
            id_contrato,
            tipo_de_contrato,
            reglas_aplicables,
            reglas_evaluadas,
            string_agg(nombre, ' + ' ORDER BY regla_key),
            string_agg(explicacion, chr(10) || chr(10) ORDER BY regla_key)
        FROM fct_alertas
        INNER JOIN contratos USING (id_contrato)
        INNER JOIN dim_regla USING (regla_key)
        GROUP BY ALL
        """
    ).fetchall():
        yield (
            contrato,
            {
                "Por qué salió": reglas,
                "Explicación": explicacion,
                "Título de por qué salió": frases.por_que_salio(contrato),
                "Texto de las reglas evaluadas": frases.reglas_evaluadas(
                    tipo, aplicables, evaluadas
                ),
            },
        )


def _comparacion(d: Datos) -> Filas:
    """La ficha de cada entidad frente a sus pares."""
    for (entidad, opcion), filas in d.fichas.items():
        for fila, cifra, base, nota, pares, cuartiles in filas:
            abajo, mediana, arriba = cuartiles or (None, None, None)
            medidas: Medidas = {
                "Cifra de la entidad": cifra,
                "Base de la cifra": base,
                "Pares con el dato": pares or None,
                "Cuartil de abajo": abajo,
                "Mediana de los pares": mediana,
                "Cuartil de arriba": arriba,
            }
            if cifra is None:
                medidas["Nota de la cifra"] = frases.nota_de_la_cifra(
                    nota, fila.medida in DE_PROCESOS
                )
            if fila.medida in DECIMALES:
                medidas["Texto de la mediana de los pares"] = frases.sus_pares(
                    mediana, DECIMALES[fila.medida]
                )
            yield f"{entidad}·{opcion}·{fila.fila}", medidas


def _proveedores(con: duckdb.DuckDBPyConnection) -> Filas:
    """La ficha de cada proveedor, con todos los años."""
    de_cada_entidad = defaultdict(dict)
    for proveedor, entidad, valor in con.execute(
        "SELECT p.proveedor, entidad, sum(valor) FROM con_ficha AS p "
        "INNER JOIN contratos USING (proveedor_key) WHERE NOT valor_extremo GROUP BY ALL"
    ).fetchall():
        de_cada_entidad[proveedor][entidad] = valor
    for fila in consultar(
        con,
        """
        SELECT
            p.proveedor,
            p.protegido,
            count(id_contrato) AS contratos,
            count(DISTINCT entidad_key) AS entidades,
            min(anio) AS desde,
            max(anio) AS hasta,
            sum(valor) AS valor,
            count(*) FILTER (valor_extremo) AS extremos,
            count(*) FILTER (para_revisar) AS para_revisar
        FROM con_ficha AS p
        LEFT JOIN contratos USING (proveedor_key)
        GROUP BY p.proveedor_key, p.proveedor, p.protegido
        """,
    ):
        proveedor, contratos, total = fila["proveedor"], fila["contratos"], fila["valor"]
        partes = {
            entidad: float(valor) / float(total)
            for entidad, valor in de_cada_entidad[proveedor].items()
            if total
        }
        medidas: Medidas = {
            "Contratos firmados": contratos or None,
            "Valor": total,
            "Para revisar": fila["para_revisar"],
            "Frase de Ficha de proveedor": frases.proveedor(
                contratos,
                fila["entidades"],
                fila["desde"],
                fila["hasta"],
                total,
                max(partes.values(), default=None),
                fila["extremos"],
                fila["protegido"],
            ),
        }
        # De un protegido no se dice nada más: sus alertas solo cuentan en las de cada entidad.
        if not fila["protegido"]:
            medidas |= {
                "Texto de cada entidad": frases.parte_de_cada_entidad(fila["desde"], fila["hasta"]),
                "Texto de cuántos revisar": frases.cuantos_revisar(fila["para_revisar"], contratos),
            }
        yield proveedor, medidas
        for entidad, suya in partes.items():
            yield f"{proveedor}·{entidad}", {"% del valor del proveedor": suya}


# --- Escribirlas y compararlas -------------------------------------------------------------------


def _escribir(cifras: Iterable[Cifra], archivo: Path) -> None:
    archivo.parent.mkdir(parents=True, exist_ok=True)
    with archivo.open("w", encoding="utf-8", newline="") as salida:
        escritor = csv.writer(salida, lineterminator="\n")
        escritor.writerow(Cifra._fields)
        escritor.writerows(cifras)


def _leer_cifras(archivo: Path) -> list[Cifra]:
    with archivo.open(encoding="utf-8-sig", newline="") as entrada:
        filas = list(csv.DictReader(entrada))
    try:
        return [
            Cifra(fila["consulta"], fila["clave"], fila["medida"], _valor(fila["valor"]))
            for fila in filas
        ]
    except KeyError as falta:
        raise TableroError(f"a {archivo} le falta la columna {falta}") from None


def _valor(texto: str) -> Valor:
    try:
        return float(texto) if texto else None
    except ValueError:
        return texto


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.tablero",
        description="Calcula las cifras que el tablero tiene que mostrar, y las compara.",
    )
    parser.add_argument(
        "--datos",
        type=Path,
        default=rutas.desde_entorno("RADAR_EXPORT", RUTA_EXPORT),
        help="carpeta con los Parquet (por defecto, RADAR_EXPORT o data/export/)",
    )
    parser.add_argument(
        "--anio", type=int, help="el del filtro de año (por defecto, el último completo)"
    )
    parser.add_argument(
        "--salida", type=Path, default=SALIDA, help="por defecto, data/tablero/esperadas.csv"
    )
    parser.add_argument("--leidas", type=Path, help="CSV con lo que dio Power BI, para compararlo")
    args = parser.parse_args(argv)
    try:
        anio = args.anio or _anio_por_defecto(args.datos)
        cifras = esperadas(args.datos, anio)
        _escribir(cifras, args.salida)
        cuantas = frases.entero(sum(cifra.valor is not None for cifra in cifras))
        print(f"{cuantas} cifras esperadas, con {anio} en el filtro de año: {args.salida}")
        if args.leidas is None:
            return 0
        no_coinciden = comparar(cifras, _leer_cifras(args.leidas))
    except (TableroError, OSError) as error:
        mostrar_error(str(error))
        return 1
    if no_coinciden:
        print("No dan lo mismo en Power BI:", *no_coinciden, sep="\n  ", file=sys.stderr)
        return 1
    print("Todas coinciden con las de Power BI.")
    return 0


def _anio_por_defecto(carpeta: Path) -> int:
    with duckdb.connect() as con:
        leer(con, carpeta)
        anio = ultimo_completo(con)
    if anio is None:
        raise TableroError("ningún año está completo; escoge uno con --anio")
    return anio


if __name__ == "__main__":
    raise SystemExit(main())
