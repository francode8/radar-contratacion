"""Las cuentas de las que salen las cifras del tablero, hechas con los Parquet que se publican.

Aquí el SQL cuenta y suma, y se escoge a los pares de cada entidad. Lo que se divide y se redacta
está en ``radar.tablero``.
"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import duckdb

from radar.frases import MINIMO, MINIMO_DE_PARES

TABLAS = (
    *("fct_contratos", "fct_modificaciones", "fct_alertas", "ind_entidad_anual", "ind_proceso"),
    *("dim_entidad", "dim_proveedor", "dim_modalidad", "dim_fecha", "dim_regla", "dq_resultados"),
)
# Antes de ese año casi nadie usaba SECOP II: los gráficos con años empiezan ahí, y lo dicen.
DESDE = 2021
# El filtro «Prestación de servicios». En ``ind_entidad_anual``, cada opción usa dos ámbitos: uno
# para contar contratos y otro, sin los valores extremos, para sumar pesos.
OPCIONES = {
    "Incluida": ("Todos", "Sin extremos"),
    "Sin ella": ("Sin prestación de servicios", "Sin prestación de servicios ni extremos"),
}
_DE_CONTRATOS, _DE_PESOS = zip(*OPCIONES.values(), strict=True)
_DE_PROCESOS = ("Todos", "Todos")  # Un proceso no dice qué tipo de contrato busca.
_SIN_SERVICIOS = _DE_CONTRATOS[1]


class TableroError(RuntimeError):
    """Falta un archivo o algo que se pidió no está. El mensaje dice cuál."""


class Fila(NamedTuple):
    """Una fila de la ficha de entidad. Es la misma lista de la tabla «Comparación» del modelo."""

    orden: int
    fila: str
    medida: str
    ambito: str
    ambito_sin_ella: str | None  # Vacío si, sin los servicios, diría lo mismo que otra fila.


FILAS = (
    Fila(1, "Contratación directa", "pct_contratos_directa", *_DE_CONTRATOS),
    Fila(2, "Directa, sin prestación de servicios", "pct_contratos_directa", _SIN_SERVICIOS, None),
    Fila(3, "Un solo oferente", "pct_un_oferente", *_DE_PROCESOS),
    Fila(4, "Su mayor proveedor, en valor", "pct_mayor_proveedor", *_DE_PESOS),
    Fila(5, "Sus cinco mayores, en valor", "pct_cinco_mayores", *_DE_PESOS),
    Fila(6, "Contratos que subieron de valor", "pct_contratos_con_adicion", *_DE_CONTRATOS),
    Fila(7, "Aumento total del valor", "razon_adiciones", *_DE_PESOS),
    Fila(8, "Contratos que se alargaron", "pct_contratos_con_dias", *_DE_CONTRATOS),
    Fila(9, "Aumento total del plazo", "razon_dias", *_DE_CONTRATOS),
    Fila(10, "Firmados en diciembre", "pct_contratos_diciembre", *_DE_CONTRATOS),
    Fila(11, "Firmados antes de la restricción", "pct_contratos_vispera_garantias", *_DE_CONTRATOS),
    Fila(12, "Oferentes por proceso", "oferentes_promedio", *_DE_PROCESOS),
    Fila(13, "Concentración (HHI)", "hhi", *_DE_PESOS),
)
# Las únicas que puede nombrar la frase de la página, y cómo las nombra.
EN_LA_FRASE = {
    "Contratación directa": "la contratación directa",
    "Directa, sin prestación de servicios": "la contratación directa sin prestación de servicios",
    "Un solo oferente": "los procesos con un solo oferente",
    "Su mayor proveedor, en valor": "la parte de su mayor proveedor",
    "Sus cinco mayores, en valor": "la parte de sus cinco mayores proveedores",
    "Contratos que subieron de valor": "los contratos que subieron de valor",
    "Aumento total del valor": "el aumento total del valor",
    "Contratos que se alargaron": "los contratos que se alargaron",
    "Aumento total del plazo": "el aumento total del plazo",
}

_PREPARAR = """
CREATE TABLE opciones AS
SELECT * FROM (VALUES ('Incluida', true), ('Sin ella', false)) AS o (opcion, con_servicios);

-- Power BI no distingue mayúsculas: dos nombres que solo cambian en eso serían la misma entidad.
CREATE TABLE entidades AS
SELECT
    entidad_key,
    nombre_entidad || CASE
        WHEN count(*) OVER (PARTITION BY lower(nombre_entidad)) > 1
            THEN ' (' || codigo_entidad || ')'
        ELSE ''
    END AS entidad
FROM dim_entidad;

CREATE TABLE proveedores AS
SELECT
    proveedor_key,
    protegido,
    proveedor_nombre_publico || CASE
        WHEN count(*) OVER (PARTITION BY lower(proveedor_nombre_publico)) > 1
            THEN ' (' || left(proveedor_key, 6) || ')'
        ELSE ''
    END AS proveedor
FROM dim_proveedor;

-- Los firmados. El valor va sin los extremos: el total con ellos es valor_contrato_constante.
CREATE TABLE contratos AS
SELECT
    c.*,
    f.anio,
    f.mes,
    e.entidad,
    p.proveedor,
    CASE WHEN m.grupo_modalidad IN ('Directa', 'Competitiva', 'Régimen especial')
        THEN m.grupo_modalidad ELSE 'Otra o sin dato' END AS grupo,
    CASE WHEN NOT c.valor_extremo THEN c.valor_contrato_constante END AS valor,
    c.prioridad IN ('Alta', 'Media', 'Baja') AS para_revisar,
    coalesce(c.fecha_fin >= c.fecha_extraccion, false) AS en_plazo,
    -- De diez en diez puntos, cada grupo con su límite de arriba. Desde cero, subió más del 100 %.
    CASE WHEN c.valor_adicionado > 0 THEN
        least(coalesce(ceil(c.valor_adicionado * 10 / nullif(c.valor_inicial_estimado, 0)), 11), 11)
    END::INTEGER AS decena,
    CASE decena
        WHEN 11 THEN 'más de 100'
        ELSE ((decena - 1) * 10) || ' a ' || (decena * 10)
    END AS aumento,
    CASE
        WHEN c.dias_adicionados <= 0 THEN NULL
        WHEN c.dias_adicionados <= 30 THEN '1 a 30'
        WHEN c.dias_adicionados <= 60 THEN '31 a 60'
        WHEN c.dias_adicionados <= 90 THEN '61 a 90'
        WHEN c.dias_adicionados <= 180 THEN '91 a 180'
        WHEN c.dias_adicionados > 180 THEN 'Más de 180'
    END AS dias
FROM fct_contratos AS c
INNER JOIN dim_fecha AS f ON c.fecha_firma_key = f.fecha_key
INNER JOIN entidades AS e USING (entidad_key)
INNER JOIN proveedores AS p USING (proveedor_key)
INNER JOIN dim_modalidad AS m USING (modalidad_key)
WHERE c.fecha_firma_key > 0;

-- Cada contrato, una vez por cada opción del filtro en la que cuenta.
CREATE VIEW firmas AS
SELECT * FROM contratos INNER JOIN opciones ON con_servicios OR NOT es_prestacion_servicios;

CREATE TABLE procesos AS
SELECT p.*, coalesce(f.anio, 0) AS anio, e.entidad, m.modalidad
FROM ind_proceso AS p
INNER JOIN entidades AS e USING (entidad_key)
INNER JOIN dim_modalidad AS m USING (modalidad_key)
LEFT JOIN dim_fecha AS f ON p.fecha_publicacion_key = f.fecha_key;

-- Los proveedores con ficha, y uno de los protegidos: su página solo dice que no la tiene.
CREATE TABLE con_ficha AS
SELECT * FROM proveedores
WHERE NOT protegido
    OR proveedor_key = (
        SELECT min(proveedor_key) FROM proveedores WHERE protegido AND proveedor_key <> '-1'
    );

-- Los meses completos, de la primera firma a la última. Está restringido el que tuvo la Ley de
-- Garantías más de la mitad de los días.
CREATE TABLE periodo AS
SELECT anio, mes, 2 * count(*) FILTER (ley_garantias_directa) > count(*) AS restringido
FROM dim_fecha
WHERE fecha BETWEEN (SELECT date_trunc('month', min(fecha_firma)) FROM contratos)
    AND (SELECT last_day(max(fecha_firma)) FROM contratos)
GROUP BY anio, mes;
"""

# En estas cuentas, entidad o año vacíos son todas las entidades o todos los años: lo hace CUBE.
_FIRMAS = """
SELECT
    entidad,
    anio,
    opcion,
    count(*) AS contratos,
    count(DISTINCT entidad_key) AS entidades,
    count(DISTINCT proveedor_key) FILTER (NOT valor_extremo) AS proveedores,
    sum(valor) AS valor,
    sum(valor_contrato_constante) AS con_extremos,
    count(*) FILTER (valor_extremo) AS extremos,
    count(*) FILTER (grupo = 'Directa') AS directos,
    count(*) FILTER (grupo = 'Directa' AND mes = $mes_previo) AS directos_previos,
    count(*) FILTER (NOT es_prestacion_servicios) AS sin_servicios,
    count(*) FILTER (NOT es_prestacion_servicios AND grupo = 'Directa') AS directos_sin,
    count(*) FILTER (NOT es_prestacion_servicios AND grupo = 'Competitiva') AS competitivos_sin,
    count(*) FILTER (NOT es_prestacion_servicios AND grupo = 'Régimen especial') AS especiales_sin,
    count(*) FILTER (valor_adicionado > 0) AS subieron,
    count(*) FILTER (aumento = '40 a 50') AS de_40_a_50,
    count(*) FILTER (dias_adicionados > 0) AS se_alargaron,
    sum(n_modificaciones) AS modificaciones,
    count(*) FILTER (para_revisar) AS para_revisar,
    count(*) FILTER (para_revisar AND en_plazo) AS en_plazo,
    count(*) FILTER (prioridad = 'Alta') AS altas,
    count(*) FILTER (prioridad = 'Alta' AND en_plazo) AS altas_en_plazo
FROM firmas
GROUP BY opcion, CUBE (entidad, anio)
"""
_EL_MES_CON_MAS = """
WITH por_mes AS (
    SELECT entidad, anio, opcion, mes, count(*) AS cuantos
    FROM firmas
    GROUP BY opcion, mes, CUBE (entidad, anio)
)
SELECT
    entidad, anio, opcion, first(mes ORDER BY cuantos DESC, mes) AS mes, max(cuantos) AS cuantos
FROM por_mes
GROUP BY entidad, anio, opcion
"""
_LOS_DIEZ_MAYORES = """
WITH por_proveedor AS (
    SELECT entidad, anio, opcion, proveedor_key, sum(valor) AS valor
    FROM firmas
    WHERE NOT valor_extremo
    GROUP BY opcion, proveedor_key, CUBE (entidad, anio)
), en_orden AS (
    SELECT
        *,
        row_number() OVER (
            PARTITION BY entidad, anio, opcion ORDER BY valor DESC, proveedor_key
        ) AS puesto
    FROM por_proveedor
)
SELECT entidad, anio, opcion, sum(valor) FILTER (puesto <= 10) AS diez, sum(valor) AS valor
FROM en_orden
GROUP BY entidad, anio, opcion
"""
_MODIFICADOS = """
SELECT
    entidad,
    anio,
    opcion,
    count(DISTINCT id_contrato) FILTER (tipo = 'Cesion') AS cedidos,
    count(DISTINCT id_contrato) FILTER (tipo = 'Suspensión') AS suspendidos
FROM fct_modificaciones
INNER JOIN firmas USING (id_contrato)
GROUP BY opcion, CUBE (entidad, anio)
"""
_PROCESOS = """
SELECT
    entidad,
    anio,
    count(*) AS procesos,
    count(n_oferentes) AS con_dato,
    count(*) FILTER (n_oferentes = 1) AS con_uno,
    sum(n_oferentes) AS oferentes,
    median(ventana_dias) FILTER (modalidad = 'Mínima cuantía') AS dias,
    count(ventana_dias) FILTER (modalidad = 'Mínima cuantía') AS con_dias
FROM procesos
GROUP BY CUBE (entidad, anio)
"""
_CAMBIOS = """
SELECT
    entidad,
    i.anio,
    i.ambito,
    i.medida,
    sum(i.numerador) AS numerador,
    sum(i.denominador) AS denominador,
    sum(i.n_base) AS base
FROM ind_entidad_anual AS i
INNER JOIN entidades USING (entidad_key)
WHERE i.medida IN (
    'pct_contratos_con_adicion', 'pct_contratos_con_dias', 'razon_adiciones', 'razon_dias'
)
GROUP BY i.ambito, i.medida, CUBE (entidad, i.anio)
"""
_INDICADORES = """
SELECT entidad, ambito, medida, valor, n_base, nota
FROM ind_entidad_anual
INNER JOIN entidades USING (entidad_key)
WHERE anio = $anio
"""
_DE_TODOS = """
SELECT
    (SELECT count(*) FROM fct_contratos) AS contratos,
    (SELECT max(fecha_extraccion) FROM fct_contratos) AS corte,
    (SELECT min(fecha_firma) FROM contratos) AS primera,
    (SELECT count(*) FROM dq_resultados) AS revisiones,
    (SELECT count(*) FROM dq_resultados WHERE porcentaje > tope_porcentaje) AS pasan,
    (SELECT count(*) FROM dim_proveedor) AS proveedores,
    (SELECT count(*) FROM dim_proveedor WHERE NOT protegido) AS con_ficha
"""


class Filtros(NamedTuple):
    """Lo que está escogido en la página. Sin entidad son todas, y sin año, todos."""

    entidad: str | None
    anio: int | None
    opcion: str = "Incluida"  # La del filtro «Prestación de servicios».


class Cuentas(dict[tuple, dict[str, Any]]):
    """Las cuentas con cada juego de filtros. Si no hay ninguna fila, todo vale cero."""

    def __missing__(self, filtros: tuple) -> Counter:
        return Counter()


class Comparada(NamedTuple):
    """Una fila de la ficha: la cifra de la entidad y las de sus pares."""

    fila: Fila
    cifra: float | None
    base: int | None
    nota: str | None
    pares: int
    cuartiles: tuple[float, float, float] | None

    @property
    def distancia(self) -> float:
        """Cuántos anchos de la mitad central hay entre la cifra y el borde más cercano."""
        if self.cifra is None or self.cuartiles is None:
            return 0
        abajo, _, arriba = self.cuartiles
        # Nueve decimales: lo que sobra es ruido de la división. Sin ancho no hay con qué medir.
        ancho = round(arriba - abajo, 9)
        return round(max(abajo - self.cifra, self.cifra - arriba) / ancho, 9) if ancho else 0


@dataclass(frozen=True)
class Datos:
    anio: int  # El escogido. De ese son las fichas.
    entidades: list[str]
    anios: list[int]  # Del primero con alguna firma al último.
    ultimo: int  # El último completo. Cero si no hay ninguno.
    restriccion: tuple[int, int, int] | None  # El último año con ella, el último sin ella y el mes.
    firmas: Cuentas
    el_mes: Cuentas
    diez: Cuentas
    modificados: Cuentas
    procesos: Cuentas
    cambios: Cuentas
    grupos: dict[str, str]  # El grupo de pares de cada entidad con 30 contratos o más.
    fichas: dict[tuple[str, str], list[Comparada]]
    en_alta: dict[str, tuple[float | None, str | None]]  # La cifra, o por qué no está.
    de_todos: dict[str, Any]  # Lo que ningún filtro cambia.

    def cambio(self, medida: str, filtros: Filtros) -> float | None:
        """Cuánto cambiaron los contratos, con el ámbito que le toca a esa medida."""
        ambito = OPCIONES[filtros.opcion][medida == "razon_adiciones"]
        suma = self.cambios[filtros.entidad, filtros.anio, ambito, medida]
        return parte(suma["numerador"], suma["denominador"], suma["base"])

    def completos(self, falta: Callable[[int], bool]) -> list[int]:
        """Los años completos de los gráficos en los que falta algo."""
        return [anio for anio in self.anios if DESDE <= anio <= self.ultimo and falta(anio)]

    @property
    def sin_terminar(self) -> list[int]:
        return [anio for anio in self.anios if anio > self.ultimo]


def leer(con: duckdb.DuckDBPyConnection, carpeta: Path) -> None:
    """Deja en la conexión los archivos publicados y las tablas que usan las demás consultas."""
    for tabla in TABLAS:
        archivo = carpeta / f"{tabla}.parquet"
        if not archivo.is_file():
            raise TableroError(f"falta {archivo.name} en {carpeta}; corre make export")
        con.read_parquet(str(archivo)).create_view(tabla)
    con.execute(_PREPARAR)


def contar(con: duckdb.DuckDBPyConnection, anio: int) -> Datos:
    ultimo = ultimo_completo(con) or 0
    restriccion = _restriccion(con, ultimo)
    indicadores = {
        (fila["entidad"], fila["ambito"], fila["medida"]): fila
        for fila in consultar(con, _INDICADORES, anio=anio)
    }
    grupos = {
        entidad: "Régimen especial" if fila["valor"] >= 0.5 else "Los demás"
        for (entidad, ambito, medida), fila in indicadores.items()
        if (ambito, medida) == ("Todos", "pct_contratos_regimen_especial")
        and fila["valor"] is not None
    }
    entidades = [
        fila["entidad"] for fila in consultar(con, "SELECT entidad FROM entidades ORDER BY 1")
    ]
    (de_todos,) = consultar(con, _DE_TODOS)
    filtros = Filtros._fields
    mes_previo = restriccion[2] if restriccion else None
    return Datos(
        anio=anio,
        entidades=entidades,
        anios=[
            fila["anio"]
            for fila in consultar(con, "SELECT DISTINCT anio FROM periodo ORDER BY anio")
        ],
        ultimo=ultimo,
        restriccion=restriccion,
        firmas=por(filtros, consultar(con, _FIRMAS, mes_previo=mes_previo)),
        el_mes=por(filtros, consultar(con, _EL_MES_CON_MAS)),
        diez=por(filtros, consultar(con, _LOS_DIEZ_MAYORES)),
        modificados=por(filtros, consultar(con, _MODIFICADOS)),
        procesos=por(("entidad", "anio"), consultar(con, _PROCESOS)),
        cambios=por(("entidad", "anio", "ambito", "medida"), consultar(con, _CAMBIOS)),
        grupos=grupos,
        fichas={
            (entidad, opcion): _comparar_con_sus_pares(entidad, opcion, indicadores, grupos)
            for entidad in entidades
            for opcion in OPCIONES
        },
        en_alta={
            entidad: (fila["valor"], fila["nota"])
            for (entidad, _, medida), fila in indicadores.items()
            if medida == "pct_competitivos_alta"
        },
        de_todos=de_todos,
    )


def ultimo_completo(con: duckdb.DuckDBPyConnection) -> int | None:
    """El año con el que abre el tablero. Las firmas tardan en llegar: el que va no se compara."""
    (fila,) = consultar(con, "SELECT max(anio) AS anio FROM ind_entidad_anual WHERE anio_completo")
    return fila["anio"]


def _restriccion(con: duckdb.DuckDBPyConnection, ultimo: int) -> tuple[int, int, int] | None:
    """El último año completo con Ley de Garantías, el último sin ella y el mes que la antecede."""
    primeros = {
        fila["anio"]: fila["primero"]
        for fila in consultar(
            con,
            "SELECT anio, min(mes) FILTER (restringido) AS primero FROM periodo "
            "WHERE anio <= $ultimo GROUP BY anio",
            ultimo=ultimo,
        )
    }
    con_ella = max((anio for anio, primero in primeros.items() if primero), default=None)
    sin_ella = max((anio for anio, primero in primeros.items() if not primero), default=None)
    if con_ella is None or sin_ella is None:
        return None
    return con_ella, sin_ella, primeros[con_ella] - 1


def _comparar_con_sus_pares(
    entidad: str, opcion: str, indicadores: dict[tuple, dict[str, Any]], grupos: dict[str, str]
) -> list[Comparada]:
    """Sus pares son las otras del mismo grupo que tienen el dato. Con cuatro no hay mediana."""
    grupo = grupos.get(entidad)
    pares = [otra for otra, suyo in grupos.items() if suyo == grupo and otra != entidad]
    comparadas = []
    for fila in FILAS:
        ambito = fila.ambito if opcion == "Incluida" else fila.ambito_sin_ella
        if ambito is None:
            continue
        suya = indicadores.get((entidad, ambito, fila.medida), {})
        suyas = [indicadores.get((par, ambito, fila.medida), {}).get("valor") for par in pares]
        con_dato = [valor for valor in suyas if valor is not None]
        cuartiles = None
        if len(con_dato) >= MINIMO_DE_PARES:
            cuartiles = tuple(statistics.quantiles(con_dato, n=4, method="inclusive"))
        propio = (suya.get(columna) for columna in ("valor", "n_base", "nota"))
        comparadas.append(Comparada(fila, *propio, len(con_dato), cuartiles))
    return comparadas


def consultar(con: duckdb.DuckDBPyConnection, sql: str, **parametros: Any) -> list[dict[str, Any]]:
    resultado = con.execute(sql, parametros) if parametros else con.execute(sql)
    columnas = [columna[0] for columna in resultado.description]
    return [dict(zip(columnas, fila, strict=True)) for fila in resultado.fetchall()]


def por(claves: Sequence[str], filas: Iterable[dict[str, Any]]) -> Cuentas:
    return Cuentas({tuple(fila[clave] for clave in claves): fila for fila in filas})


def parte(numerador: Any, denominador: Any, base: int | None = None) -> float | None:
    """La división, si sale de 30 contratos o procesos, o más."""
    if (denominador if base is None else base) < MINIMO or not denominador:
        return None
    return float(numerador) / float(denominador)
