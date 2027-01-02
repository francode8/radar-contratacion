"""Escribe la hoja para comprobar 80 contratos a mano en SECOP II y, ya llena, cuenta qué dio.

Uso: ``make validacion`` (o ``python -m radar.validacion``), después de ``make build``. La primera
vez escoge los contratos, la mitad en prioridad Alta y la mitad sin alertas, y deja dos archivos en
``data/validacion/``, que Git no sigue:

- ``hoja.csv``, para llenarla: el enlace, lo que dicen los datos y tres casillas vacías. No dice
  cuáles tienen alertas, porque quien lo sabe mira distinto.
- ``clave.csv``, con la prioridad y las reglas de cada uno. No se abre hasta terminar.

Las demás veces dice cuántos van y da los resultados de las rondas completas. Nunca escribe encima
de una hoja que ya está. Los resultados son conteos: no nombran ningún contrato.

La muestra no es un retrato de todas las alertas. Cada ronda trae una Alta de cada regla, si la hay,
y las demás se reparten por años. Cada una va con un contrato sin alertas parecido. Solo entran los
que son los únicos de su proceso: si hay varios, la página no deja saber cuál es cada uno.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import duckdb

from radar import rutas
from radar.calidad import RUTA_WAREHOUSE

_RAIZ = Path(__file__).resolve().parents[2]
CARPETA = _RAIZ / "data" / "validacion"
HOJA, CLAVE = "hoja.csv", "clave.csv"

SEMILLA = "radar-f8"
RONDAS, ALTAS_POR_RONDA = 4, 10
CUANTAS_ALTAS = RONDAS * ALTAS_POR_RONDA
POR_RONDA = 2 * ALTAS_POR_RONDA

# Lo que se compara con SECOP II. Son columnas de la hoja y, también, las palabras de sus casillas.
DATOS = ("valor", "plazo", "oferentes", "fechas", "modalidad", "pago")
CASILLAS = ("no_coincide", "no_se_ve", "explicacion")
COLUMNAS_DE_LA_HOJA = (
    *("ronda", "numero", "contrato", "enlace", "datos_del"),
    *DATOS,
    *CASILLAS,
)
COLUMNAS_DE_LA_CLAVE = ("numero", "contrato", "prioridad", "reglas", "se_lista", "se_compara")
NADA, NO_APLICA, SIN_DATO = "nada", "no aplica", "sin dato"

# Los datos con que se comprueba cada regla. R06 compara varios contratos, y eso no se ve en un
# expediente. De R07 y R08 se ve solo el valor.
SE_COMPRUEBA_CON: dict[str, frozenset[str]] = {
    "R01": frozenset({"valor"}),
    "R02": frozenset({"plazo"}),
    "R03": frozenset({"oferentes"}),
    "R04": frozenset({"fechas", "modalidad"}),
    "R05": frozenset({"valor", "modalidad"}),
    "R06": frozenset(),
    "R07": frozenset({"valor"}),
    "R08": frozenset({"valor"}),
    "R09": frozenset({"valor", "pago"}),
}

INSTRUCCIONES = """\
{hoja}: {contratos} contratos, en {rondas} rondas de {por_ronda}. Puedes parar en cualquiera.

En cada contrato:
1. Abre el enlace. «Ver contrato» abre la página del contrato encima de la del proceso.
2. Compara con SECOP II las seis columnas que van de valor a pago. No cuentan los centavos, un día
   de diferencia ni lo que cambió después de la fecha de datos_del.
3. En no_coincide escribe nada, o cuáles no: {datos}.
4. En no_se_ve, los que no encuentres. Si están todos, déjala vacía.
5. En explicacion, qué explicaría lo que veas raro, si el expediente lo dice.

No abras {clave} hasta terminar: dice cuáles tienen alertas. Cuando guardes la hoja, make validacion
dice cuántos llevas, y da los resultados de cada ronda completa."""

_CANDIDATOS = """
    WITH solos AS (
        SELECT url_proceso
        FROM main.fct_contratos
        GROUP BY url_proceso
        HAVING count(*) = 1
    ),
    reglas AS (
        SELECT
            evaluacion.id_contrato,
            coalesce(bool_or(evaluacion.activa), false) AS alguna,
            list(evaluacion.regla ORDER BY evaluacion.regla)
                FILTER (evaluacion.activa AND dim_regla.peso > 0) AS que_suman
        FROM main.int_reglas__evaluacion AS evaluacion
        INNER JOIN main.dim_regla
            ON evaluacion.regla = dim_regla.regla AND dim_regla.vigente
        GROUP BY evaluacion.id_contrato
    ),
    aumentos AS (
        SELECT id_contrato, sum(greatest(cambio_valor, 0)) AS aumentos
        FROM main.fct_modificaciones
        GROUP BY id_contrato
    )
    SELECT
        contratos.id_contrato,
        contratos.url_proceso,
        prioridad.prioridad = 'Alta' AS alta,
        reglas.que_suman,
        firmados.protegido,
        modalidad.modalidad,
        contratos.es_prestacion_servicios,
        year(contratos.fecha_firma),
        contratos.fecha_extraccion,
        contratos.valor_contrato,
        contratos.valor_inicial_estimado,
        aumentos.aumentos,
        contratos.fecha_inicio,
        contratos.fecha_fin,
        contratos.dias_adicionados,
        modalidad.grupo_modalidad = 'Competitiva' AS con_ofertas,
        contratos.n_oferentes,
        proceso.fecha_publicacion,
        proceso.fecha_cierre_ofertas,
        fuente.justificacion_modalidad,
        firmados.valor_de_pago_adelantado
    FROM main.fct_contratos AS contratos
    INNER JOIN solos USING (url_proceso)
    INNER JOIN main.int_contratos__prioridad AS prioridad USING (id_contrato)
    INNER JOIN reglas USING (id_contrato)
    INNER JOIN main.int_contratos__firmados AS firmados USING (id_contrato)
    INNER JOIN main.stg_secop__contratos AS fuente USING (id_contrato)
    INNER JOIN main.dim_modalidad AS modalidad USING (modalidad_key)
    LEFT JOIN aumentos USING (id_contrato)
    LEFT JOIN main.ind_proceso AS proceso USING (id_del_proceso)
    WHERE
        prioridad.prioridad = 'Alta'
        OR (NOT reglas.alguna AND prioridad.reglas_evaluadas = prioridad.reglas_aplicables)
    ORDER BY md5(? || contratos.id_contrato)
"""


class HojaError(RuntimeError):
    """La hoja no se puede escribir o no se puede leer. El mensaje dice qué hacer."""


@dataclass(frozen=True)
class Caso:
    """Un contrato para revisar, con lo que dicen de él los datos."""

    contrato: str
    enlace: str
    alta: bool
    reglas: tuple[str, ...]
    protegido: bool
    modalidad: str
    servicios: bool
    anio: int
    datos_del: str
    datos: dict[str, str]


@dataclass(frozen=True)
class _Respuesta:
    no_coincide: frozenset[str]
    no_se_ve: frozenset[str]
    explicada: bool


# --- Escoger los contratos ---


def elegir(base: Path, semilla: str = SEMILLA) -> list[Caso]:
    """Los de la hoja, en su orden: cada tramo de veinte trae diez Altas y diez sin alertas."""
    posibles = candidatos(base, semilla)
    altas = [caso for caso in posibles if caso.alta]
    controles = [caso for caso in posibles if not caso.alta]
    for hay, cuales in ((altas, "en prioridad Alta"), (controles, "sin alertas")):
        if len(hay) < CUANTAS_ALTAS:
            raise HojaError(
                f"en la base hay {len(hay)} contratos {cuales} que sirvan, y la hoja lleva "
                f"{CUANTAS_ALTAS}"
            )
    lugar = {caso.contrato: puesto for puesto, caso in enumerate(posibles)}
    casos: list[Caso] = []
    for ronda in _repartir(altas):
        ronda += [_sacar_parecido(alta, controles) for alta in tuple(ronda)]
        casos += sorted(ronda, key=lambda caso: lugar[caso.contrato])
    return casos


def candidatos(base: Path, semilla: str) -> list[Caso]:
    """Los contratos que pueden ir en la hoja, al azar. La semilla decide el orden, y no la base."""
    try:
        with duckdb.connect(str(base), read_only=True) as con:
            filas = con.execute(_CANDIDATOS, [semilla]).fetchall()
    except duckdb.CatalogException as error:
        raise HojaError(f"a {base} le faltan tablas; corre make build") from error
    return [_caso(*fila) for fila in filas]


def _repartir(altas: Iterable[Caso]) -> list[list[Caso]]:
    """Las Altas de cada ronda: una de cada regla, empezando por la más escasa, y otras hasta diez.

    Cada una es del año que menos veces va en la hoja.
    """
    libres = list(altas)
    rondas: list[list[Caso]] = [[] for _ in range(RONDAS)]

    def agregar(ronda: list[Caso], posibles: Iterable[Caso]) -> None:
        por_anio = Counter(caso.anio for otra in rondas for caso in otra)
        caso = min(posibles, key=lambda caso: por_anio[caso.anio])
        libres.remove(caso)
        ronda.append(caso)

    cuantas = Counter(regla for caso in libres for regla in caso.reglas)
    for regla in sorted(cuantas, key=lambda regla: (cuantas[regla], regla)):
        for ronda in rondas:
            con_ella = [caso for caso in libres if regla in caso.reglas]
            if con_ella and not any(regla in caso.reglas for caso in ronda):
                agregar(ronda, con_ella)
    for ronda in rondas:
        while len(ronda) < ALTAS_POR_RONDA:
            agregar(ronda, libres)
    return rondas


def _sacar_parecido(alta: Caso, controles: list[Caso]) -> Caso:
    """Saca de ``controles`` el que más se parece: modalidad, si es de servicios y año."""
    parecido = min(
        controles,
        key=lambda caso: (
            caso.modalidad != alta.modalidad,
            caso.servicios != alta.servicios,
            abs(caso.anio - alta.anio),
        ),
    )
    controles.remove(parecido)
    return parecido


# --- Lo que dice la hoja ---


def _caso(
    contrato: str,
    enlace: str,
    alta: bool,
    reglas: list[str] | None,
    protegido: bool,
    modalidad: str,
    servicios: bool,
    anio: int,
    foto: date,
    valor: Decimal | None,
    inicial: Decimal | None,
    aumentos: Decimal | None,
    inicio: date | None,
    fin: date | None,
    dias: int | None,
    con_ofertas: bool,
    oferentes: int | None,
    publicacion: date | None,
    cierre: date | None,
    causal: str | None,
    pago: Decimal | None,
) -> Caso:
    """Una fila de ``_CANDIDATOS``, con sus datos escritos para compararlos con SECOP II."""
    return Caso(
        contrato=contrato,
        enlace=enlace,
        alta=alta,
        reglas=tuple(reglas or ()),
        protegido=protegido,
        modalidad=modalidad,
        servicios=servicios,
        anio=anio,
        datos_del=_dia(foto),
        datos={
            "valor": _valor(valor, inicial, aumentos),
            "plazo": _plazo(inicio, fin, dias),
            "oferentes": _oferentes(oferentes) if con_ofertas else NO_APLICA,
            "fechas": _fechas(publicacion, cierre) if con_ofertas else NO_APLICA,
            "modalidad": f"{modalidad}: {causal}" if causal else modalidad,
            "pago": _pago(pago),
        },
    )


def _valor(hoy: Decimal | None, inicial: Decimal | None, aumentos: Decimal | None) -> str:
    if hoy is None:
        return SIN_DATO
    if inicial == hoy:
        texto = f"{_pesos(hoy)}, igual que al firmarse"
    else:
        al_firmarse = SIN_DATO if inicial is None else _pesos(inicial)
        texto = f"{_pesos(hoy)}; al firmarse, {al_firmarse}"
    # R01 suma los aumentos. Si después hubo una reducción, no se ven en la diferencia.
    if aumentos and (inicial is None or aumentos != hoy - inicial):
        texto += f"; aumentos por {_pesos(aumentos)}"
    return texto


def _plazo(inicio: date | None, fin: date | None, dias: int | None) -> str:
    if inicio is None or fin is None:
        return SIN_DATO
    texto = f"del {_dia(inicio)} al {_dia(fin)}; días adicionados: "
    if dias is None:
        return texto + SIN_DATO
    terminaba = f" (terminaba el {_dia(fin - timedelta(days=dias))})" if dias else ""
    return f"{texto}{dias}{terminaba}"


def _oferentes(oferentes: int | None) -> str:
    return SIN_DATO if oferentes is None else str(oferentes)


def _fechas(publicacion: date | None, cierre: date | None) -> str:
    if publicacion is None and cierre is None:
        return SIN_DATO
    return "; ".join(
        f"{que}, {SIN_DATO}" if dia is None else f"{que} el {_dia(dia)}"
        for que, dia in (("publicado", publicacion), ("cierre", cierre))
    )


def _pago(pago: Decimal | None) -> str:
    if pago is None:
        return SIN_DATO
    return _pesos(pago) if pago else "no tiene"


def _pesos(valor: Decimal) -> str:
    return f"${valor:,.0f}".replace(",", ".")


def _dia(dia: date) -> str:
    """Como las escribe SECOP II: día, mes y año."""
    return f"{dia:%d/%m/%Y}"


def escribir(casos: Sequence[Caso], carpeta: Path) -> None:
    """Escribe la hoja y su clave. Si ya hay una de las dos, no toca nada."""
    for nombre in (HOJA, CLAVE):
        if (carpeta / nombre).exists():
            raise HojaError(
                f"ya existe {carpeta / nombre}, y la hoja y su clave van juntas: guarda en otra "
                "parte lo que haya ahí y vuelve a correr make validacion"
            )
    carpeta.mkdir(parents=True, exist_ok=True)
    numerados = list(enumerate(casos, start=1))
    _guardar(
        carpeta / CLAVE,
        COLUMNAS_DE_LA_CLAVE,
        (
            {
                "numero": numero,
                "contrato": caso.contrato,
                "prioridad": "Alta" if caso.alta else "Sin alerta",
                "reglas": " ".join(caso.reglas),
                "se_lista": "no" if caso.protegido else "sí",
                "se_compara": " ".join(
                    dato for dato in DATOS if caso.datos[dato] not in {NO_APLICA, SIN_DATO}
                ),
            }
            for numero, caso in numerados
        ),
    )
    _guardar(
        carpeta / HOJA,
        COLUMNAS_DE_LA_HOJA,
        (
            {
                "ronda": (numero - 1) // POR_RONDA + 1,
                "numero": numero,
                "contrato": caso.contrato,
                "enlace": caso.enlace,
                "datos_del": caso.datos_del,
                **caso.datos,
            }
            for numero, caso in numerados
        ),
    )


def _guardar(archivo: Path, columnas: Sequence[str], filas: Iterable[dict[str, object]]) -> None:
    """Con punto y coma y BOM: así Excel en español separa las columnas y no daña las tildes."""
    with archivo.open("x", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, columnas, delimiter=";", restval="")
        escritor.writeheader()
        escritor.writerows(filas)


# --- Leer las respuestas y contar ---


def resumir(carpeta: Path) -> str:
    """Cuántos van y, de las rondas completas, los resultados. Son conteos, en Markdown."""
    claves = _leer(carpeta / CLAVE, COLUMNAS_DE_LA_CLAVE)
    respuestas = _respuestas(_leer(carpeta / HOJA, ("contrato", *CASILLAS)), claves)
    rondas = [claves[desde : desde + POR_RONDA] for desde in range(0, len(claves), POR_RONDA)]
    faltan = [
        [clave["numero"] for clave in ronda if clave["contrato"] not in respuestas]
        for ronda in rondas
    ]
    completas = [ronda for ronda, pendientes in zip(rondas, faltan, strict=True) if not pendientes]
    texto = (
        f"Revisados: {len(respuestas)} de {len(claves)} contratos. "
        f"Rondas completas: {len(completas)} de {len(rondas)}."
    )
    siguiente = next(((n, p) for n, p in enumerate(faltan, start=1) if p), None)
    if siguiente:
        ronda, pendientes = siguiente
        verbo = "falta" if len(pendientes) == 1 else "faltan"
        texto += (
            f"\nPara los resultados de la ronda {ronda} {verbo} {len(pendientes)}: "
            f"{', '.join(pendientes)}."
        )
    if completas:
        revisados = [(clave, respuestas[clave["contrato"]]) for r in completas for clave in r]
        texto += f"\n\n{_resultados(revisados)}"
    return texto


def _resultados(revisados: Sequence[tuple[dict[str, str], _Respuesta]]) -> str:
    altas = [(clave, dicho) for clave, dicho in revisados if clave["prioridad"] == "Alta"]
    demas = [dicho for clave, dicho in revisados if clave["prioridad"] != "Alta"]
    se_comprueban = [
        (clave, dicho) for clave, dicho in altas if _se_comprueba(clave["reglas"], dicho)
    ]
    iguales = [
        (clave, dicho) for clave, dicho in se_comprueban if _coincide(clave["reglas"], dicho)
    ]
    por_salida = [
        [
            como,
            *(
                sum(clave["se_lista"] in salen for clave, _ in cuales)
                for cuales in (altas, se_comprueban, iguales)
            ),
            sum(clave["se_lista"] in salen and dicho.explicada for clave, dicho in altas),
        ]
        for como, salen in (
            ("Una por una", {"sí"}),
            ("Solo en cifras", {"no"}),
            ("Todas", {"sí", "no"}),
        )
    ]
    if se_comprueban:
        cumple = "se cumple" if len(iguales) * 10 >= len(se_comprueban) * 9 else "no se cumple"
        van = f"Van {len(iguales)} de {len(se_comprueban)}: {cumple}."
    else:
        van = "No se pudo comprobar ninguna."
    return "\n\n".join(
        (
            "### Los datos",
            _tabla(
                ("Dato", "Comparados", "Iguales en SECOP II", "No se ven"),
                (_cuenta_del_dato(dato, revisados) for dato in DATOS),
            ),
            "### Cada regla",
            _tabla(
                ("Regla", "Altas", "Se pueden comprobar", "Con los mismos datos"),
                (_cuenta_de_la_regla(regla, altas) for regla in SE_COMPRUEBA_CON),
            ),
            "### Las Altas",
            _tabla(
                (
                    *("Cómo salen", "Altas", "Se pueden comprobar", "Con los mismos datos"),
                    "Con una explicación a la vista",
                ),
                por_salida,
            ),
            f"Criterio: 9 de cada 10 Altas que se puedan comprobar. {van}",
            f"Sin alertas se revisaron {len(demas)}, y en "
            f"{sum(not dicho.no_coincide for dicho in demas)} es igual todo lo que se ve.",
        )
    )


def _se_comprueba(reglas: str, dicho: _Respuesta) -> bool:
    """Si se ven en SECOP II todos los datos que usan esas reglas, y usan alguno."""
    datos = _datos_de(reglas)
    return bool(datos) and datos.isdisjoint(dicho.no_se_ve)


def _coincide(reglas: str, dicho: _Respuesta) -> bool:
    return _datos_de(reglas).isdisjoint(dicho.no_coincide)


def _datos_de(reglas: str) -> frozenset[str]:
    return frozenset().union(*(SE_COMPRUEBA_CON[regla] for regla in reglas.split()))


def _cuenta_del_dato(
    dato: str, revisados: Iterable[tuple[dict[str, str], _Respuesta]]
) -> list[object]:
    """Uno que «no aplica» no se compara, salvo que SECOP II diga otra cosa."""
    comparados = distintos = sin_ver = 0
    for clave, dicho in revisados:
        es_distinto = dato in dicho.no_coincide
        if dato not in clave["se_compara"].split() and not es_distinto:
            continue
        sin_ver += dato in dicho.no_se_ve
        comparados += dato not in dicho.no_se_ve
        distintos += es_distinto
    return [f"`{dato}`", comparados, comparados - distintos, sin_ver]


def _cuenta_de_la_regla(
    regla: str, altas: Iterable[tuple[dict[str, str], _Respuesta]]
) -> list[object]:
    dichos = [dicho for clave, dicho in altas if regla in clave["reglas"].split()]
    if not SE_COMPRUEBA_CON[regla]:
        return [regla, len(dichos), "—", "—"]
    se_comprueban = [dicho for dicho in dichos if _se_comprueba(regla, dicho)]
    iguales = sum(_coincide(regla, dicho) for dicho in se_comprueban)
    return [regla, len(dichos), len(se_comprueban), iguales]


def _tabla(encabezado: Sequence[str], filas: Iterable[Sequence[object]]) -> str:
    lineas = [f"| {' | '.join(encabezado)} |", f"|---|{'---:|' * (len(encabezado) - 1)}"]
    lineas += [f"| {' | '.join(map(str, fila))} |" for fila in filas]
    return "\n".join(lineas)


def _respuestas(
    filas: Iterable[dict[str, str]], claves: Iterable[dict[str, str]]
) -> dict[str, _Respuesta]:
    """Las de cada contrato ya revisado, que es el que tiene algo en ``no_coincide``."""
    numeros = {clave["contrato"]: clave["numero"] for clave in claves}
    leidos: set[str] = set()
    respuestas = {}
    for fila in filas:
        contrato = fila["contrato"].strip()
        if contrato not in numeros:
            if any(fila[casilla].strip() for casilla in CASILLAS):
                raise HojaError(
                    f"en la fila n.º {fila.get('numero') or '?'} de la hoja, el contrato no es de "
                    "esta hoja: vuelve a escribirlo como estaba"
                )
            continue
        numero = numeros[contrato]
        if contrato in leidos:
            raise HojaError(f"el contrato n.º {numero} está dos veces en la hoja: borra una fila")
        leidos.add(contrato)
        no_coincide = _palabras(fila, numero, "no_coincide", {*DATOS, NADA})
        no_se_ve = _palabras(fila, numero, "no_se_ve", {*DATOS})
        if NADA in no_coincide and len(no_coincide) > 1:
            raise HojaError(f"en el contrato n.º {numero}, «{NADA}» va sola en no_coincide")
        for dato in DATOS:
            if dato in no_coincide and dato in no_se_ve:
                raise HojaError(
                    f"en el contrato n.º {numero}, «{dato}» está en las dos casillas: o no "
                    "coincide, o no se ve"
                )
        if no_coincide:
            respuestas[contrato] = _Respuesta(
                no_coincide - {NADA}, no_se_ve, bool(fila["explicacion"].strip())
            )
    return respuestas


def _palabras(fila: dict[str, str], numero: str, casilla: str, validas: set[str]) -> frozenset[str]:
    """Las de una casilla, separadas como sea: con comas, con espacios o con «y»."""
    palabras = frozenset(re.findall(r"\w+", fila[casilla].casefold())) - {"y"}
    for palabra in sorted(palabras - validas):
        raise HojaError(
            f"en el contrato n.º {numero}, columna {casilla}, no se entiende «{palabra}»: las "
            f"palabras son {', '.join(DATOS)}"
            + (f", o {NADA} si todo coincide" if NADA in validas else "")
        )
    return palabras


def _leer(archivo: Path, columnas: Iterable[str]) -> list[dict[str, str]]:
    """Las filas de un CSV como sea que Excel lo haya guardado: con coma o con punto y coma, con BOM
    o sin él, y en otra codificación. Ahí se dañan las tildes, y ninguna hace falta para contar.
    """
    texto = archivo.read_bytes().decode("utf-8-sig", errors="replace")
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    encabezado = texto.partition("\n")[0]
    separador = ";" if encabezado.count(";") > encabezado.count(",") else ","
    filas = csv.DictReader(io.StringIO(texto), delimiter=separador, restval="")
    for columna in columnas:
        if columna not in (filas.fieldnames or ()):
            raise HojaError(f"a {archivo.name} le falta la columna {columna}")
    return list(filas)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m radar.validacion",
        description="Escribe la hoja para validar las alertas a mano o, si ya está, dice cómo va.",
    )
    parser.add_argument(
        "--base",
        type=Path,
        default=rutas.desde_entorno("RADAR_WAREHOUSE", RUTA_WAREHOUSE),
        help="base DuckDB de dbt (por defecto, RADAR_WAREHOUSE o data/warehouse/radar.duckdb)",
    )
    parser.add_argument(
        "--carpeta",
        type=Path,
        default=CARPETA,
        help="dónde van la hoja y su clave (por defecto, data/validacion/)",
    )
    args = parser.parse_args(argv)
    try:
        if (args.carpeta / HOJA).exists() and (args.carpeta / CLAVE).exists():
            print(resumir(args.carpeta))
            return 0
        if not args.base.is_file():
            raise HojaError(f"no existe {args.base}; corre make build")
        casos = elegir(args.base)
        escribir(casos, args.carpeta)
    except HojaError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(
        INSTRUCCIONES.format(
            hoja=args.carpeta / HOJA,
            clave=CLAVE,
            contratos=len(casos),
            rondas=RONDAS,
            por_ronda=POR_RONDA,
            datos=", ".join(DATOS),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
