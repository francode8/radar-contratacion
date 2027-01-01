"""Qué cambió entre dos fotos, y si la nueva se puede publicar.

Compara los Parquet del release anterior con los de la foto nueva, contrato por contrato. De ahí
salen dos cosas:

- **Las novedades de la semana** (``en_markdown``): contratos y modificaciones nuevos, cambios de
  estado, contratos que ya no aparecen y cuántos están en prioridad Alta. Solo conteos y valores
  totales: el texto va en un release público.
- **Lo que impide publicar** (``impedimentos``). Una foto puede pasar todas las pruebas de dbt y aun
  así estar mal: con otra sal, las claves de los proveedores no cruzan con las que ya se
  publicaron, y si la fuente respondió a medias, faltan contratos. Solo se nota al comparar.

El tope de cada control es el 1 % (``TOPES``), y no cero, porque una cesión cambia el proveedor de
un contrato. Entre 2015 y 2026, las cesiones nunca tocaron más de 28 contratos en una semana: el
0,014 %. Con otra sal cambia el 100 %. El detalle está en el ADR-006.

Si los contratos en prioridad Alta cambian más de 30 % (``CAMBIO_DE_ALTAS``), el texto lo avisa y
la foto se publica igual: pueden haber cambiado las reglas, y no los datos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import duckdb

from radar.extract.carga import miles

# Porcentaje de lo que ya estaba que puede cambiar de clave o faltar. Cada control tiene el suyo:
# aceptar que la fuente retiró contratos no debe aflojar el que vigila la sal.
TOPES = {"claves": 1, "contratos": 1, "modificaciones": 1}

# Porcentaje de los contratos en prioridad Alta que puede cambiar de una foto a otra sin avisar.
CAMBIO_DE_ALTAS = 30

# La clave de un contrato sin proveedor en la fuente: no depende de la sal.
SIN_INFORMACION = "-1"


class ErrorDeNovedades(RuntimeError):
    """No se pudieron comparar las dos fotos."""


@dataclass(frozen=True)
class Novedades:
    """Lo que cambió entre la foto ``desde`` y la foto ``hasta``. Solo conteos y valores totales.

    ``comunes`` son los contratos que están en las dos. ``otra_clave`` y ``otro_estado`` se cuentan
    entre ellos, y ``cambio_valor`` es lo que sumaron o restaron. ``estados`` trae cada cambio de
    estado como (antes, ahora, contratos), del más frecuente al menos frecuente. ``altas_antes`` y
    ``altas_ahora`` son los contratos que dicen prioridad Alta, o nada si esa foto no trae alertas.
    """

    desde: date
    hasta: date
    contratos: int
    nuevos: int
    comunes: int
    desaparecidos: int
    otra_clave: int
    otro_estado: int
    valor_nuevos: Decimal
    cambio_valor: Decimal
    estados: tuple[tuple[str, str, int], ...]
    modificaciones_antes: int
    modificaciones_nuevas: int
    modificaciones_desaparecidas: int
    altas_antes: int | None
    altas_ahora: int | None


_CONTRATOS = """
    SELECT
        count(ahora.id_contrato) AS contratos,
        count(*) FILTER (antes.id_contrato IS NULL) AS nuevos,
        count(*) FILTER (antes.id_contrato = ahora.id_contrato) AS comunes,
        count(*) FILTER (ahora.id_contrato IS NULL) AS desaparecidos,
        count(*) FILTER (
            antes.proveedor_key <> ahora.proveedor_key
            AND $sin_informacion NOT IN (antes.proveedor_key, ahora.proveedor_key)
        ) AS otra_clave,
        coalesce(sum(ahora.valor_contrato) FILTER (antes.id_contrato IS NULL), 0) AS valor_nuevos,
        coalesce(
            sum(ahora.valor_contrato - antes.valor_contrato)
                FILTER (antes.id_contrato = ahora.id_contrato),
            0
        ) AS cambio_valor
    FROM read_parquet($anterior) AS antes
    FULL JOIN read_parquet($nueva) AS ahora ON antes.id_contrato = ahora.id_contrato
"""

_ESTADOS = """
    SELECT
        coalesce(antes.estado_contrato, 'Sin información') AS era,
        coalesce(ahora.estado_contrato, 'Sin información') AS es,
        count(*) AS contratos
    FROM read_parquet($anterior) AS antes
    INNER JOIN read_parquet($nueva) AS ahora ON antes.id_contrato = ahora.id_contrato
    WHERE antes.estado_contrato IS DISTINCT FROM ahora.estado_contrato
    GROUP BY era, es
    ORDER BY contratos DESC, era, es
"""

_MODIFICACIONES = """
    SELECT
        count(antes.identificador_modificacion) AS antes,
        count(*) FILTER (antes.identificador_modificacion IS NULL) AS nuevas,
        count(*) FILTER (ahora.identificador_modificacion IS NULL) AS desaparecidas
    FROM read_parquet($anterior) AS antes
    FULL JOIN read_parquet($nueva) AS ahora
        ON antes.identificador_modificacion = ahora.identificador_modificacion
"""


def comparar(anterior: Path, nueva: Path) -> Novedades:
    """Compara ``fct_contratos.parquet`` y ``fct_modificaciones.parquet`` de dos carpetas."""

    def fotos(tabla: str) -> dict[str, str]:
        archivo = f"{tabla}.parquet"
        return {"anterior": str(anterior / archivo), "nueva": str(nueva / archivo)}

    try:
        with duckdb.connect() as con:
            fechas = [
                con.execute("SELECT max(fecha_extraccion) FROM read_parquet(?)", [foto]).fetchone()
                for foto in fotos("fct_contratos").values()
            ]
            contratos = con.execute(
                _CONTRATOS, {**fotos("fct_contratos"), "sin_informacion": SIN_INFORMACION}
            ).fetchone()
            estados = con.execute(_ESTADOS, fotos("fct_contratos")).fetchall()
            modificaciones = con.execute(_MODIFICACIONES, fotos("fct_modificaciones")).fetchone()
            altas = [_altas(con, foto) for foto in fotos("fct_contratos").values()]
    except duckdb.Error as error:
        # El texto de DuckDB puede traer el valor que no pudo leer, y el registro es público.
        raise ErrorDeNovedades(
            f"no se pudieron comparar las dos fotos ({type(error).__name__})"
        ) from None
    (desde,), (hasta,) = fechas
    total, nuevos, comunes, desaparecidos, otra_clave, valor_nuevos, cambio_valor = contratos
    antes, nuevas, ya_no_estan = modificaciones
    altas_antes, altas_ahora = altas
    return Novedades(
        desde=desde,
        hasta=hasta,
        contratos=total,
        nuevos=nuevos,
        comunes=comunes,
        desaparecidos=desaparecidos,
        otra_clave=otra_clave,
        otro_estado=sum(cuantos for *_, cuantos in estados),
        valor_nuevos=valor_nuevos,
        cambio_valor=cambio_valor,
        estados=tuple(estados),
        modificaciones_antes=antes,
        modificaciones_nuevas=nuevas,
        modificaciones_desaparecidas=ya_no_estan,
        altas_antes=altas_antes,
        altas_ahora=altas_ahora,
    )


def _altas(con: duckdb.DuckDBPyConnection, foto: str) -> int | None:
    """Los contratos que dicen prioridad Alta. Las fotos de antes de las alertas no la traen."""
    columnas = con.execute("SELECT name FROM parquet_schema(?)", [foto]).fetchall()
    if ("prioridad",) not in columnas:
        return None
    (altas,) = con.execute(
        "SELECT count(*) FROM read_parquet(?) WHERE prioridad = 'Alta'", [foto]
    ).fetchone()
    return altas


def impedimentos(novedades: Novedades) -> list[str]:
    """Por qué no se puede publicar la foto nueva, y qué hacer. Vacía si se puede."""
    n = novedades
    motivos = []
    if _pasa_el_tope("claves", n.otra_clave, n.comunes):
        motivos.append(
            f"Cambió la clave del proveedor en {_parte('claves', n.otra_clave, n.comunes)} "
            "contratos. Eso pasa cuando la sal es otra: el secret SAL_SEUDONIMOS debe ser la misma "
            "con la que se publicó la foto anterior."
        )
    for que, faltan, habia in (
        ("contratos", n.desaparecidos, n.comunes + n.desaparecidos),
        ("modificaciones", n.modificaciones_desaparecidas, n.modificaciones_antes),
    ):
        if _pasa_el_tope(que, faltan, habia):
            motivos.append(
                f"Ya no están {_parte(que, faltan, habia)} {que} de la foto anterior. La fuente "
                "pudo responder a medias: vuelve a correr en unas horas. Si siguen faltando, "
                "docs/operacion.md dice qué hacer."
            )
    return motivos


def en_markdown(novedades: Novedades) -> str:
    """Las novedades, para el release y para la página de la corrida."""
    n = novedades
    filas = [
        ("Contratos nuevos en la fuente", miles(n.nuevos), _pesos(n.valor_nuevos)),
        ("Contratos que ya estaban", miles(n.comunes), f"cambió en {_pesos(n.cambio_valor)}"),
        ("Contratos que cambiaron de estado", miles(n.otro_estado), ""),
        ("Contratos con otra clave de proveedor", miles(n.otra_clave), ""),
        ("Contratos que ya no aparecen", miles(n.desaparecidos), ""),
        ("Modificaciones nuevas", miles(n.modificaciones_nuevas), ""),
        (
            "Modificaciones que ya no figuran como publicadas",
            miles(n.modificaciones_desaparecidas),
            "",
        ),
    ]
    de_las_alertas = []
    if n.altas_ahora is not None:
        eran = "la foto anterior no la traía"
        if n.altas_antes is not None:
            eran = f"eran {miles(n.altas_antes)}"
        filas.append(("Contratos en prioridad Alta", miles(n.altas_ahora), eran))
        de_las_alertas = [
            "",
            "La prioridad dice por dónde empezar a revisar, y no que haya algo mal. No cuenta los "
            "contratos con personas ni con otros proveedores protegidos: solo salen en las cifras "
            "de su entidad.",
        ]
        if _cambiaron_mucho(n.altas_antes, n.altas_ahora):
            de_las_alertas += [
                "",
                f"**Los contratos en prioridad Alta pasaron de {miles(n.altas_antes)} a "
                f"{miles(n.altas_ahora)}: cambiaron más del {CAMBIO_DE_ALTAS} %.** Puede ser la "
                "fuente, una regla o un umbral: docs/operacion.md dice qué mirar antes de usarlos.",
            ]
    lineas = [
        "## Novedades desde la foto anterior",
        "",
        f"La foto del {n.hasta} trae {miles(n.contratos)} contratos. Se compara con la del "
        f"{n.desde}.",
        "",
        "| Qué | Cuántos | Valor |",
        "|---|---:|---:|",
        *(f"| {' | '.join(fila)} |" for fila in filas),
        "",
        "«Nuevo» quiere decir que no estaba en la foto anterior, no que se haya firmado esta "
        "semana. Los valores son los que publica la fuente, sin depurar. Una novedad no es una "
        "alerta.",
        *de_las_alertas,
    ]
    if n.estados:
        lineas += [
            "",
            "<details>",
            "<summary>Cambios de estado</summary>",
            "",
            "| Antes | Ahora | Contratos |",
            "|---|---|---:|",
            *(f"| {antes} | {ahora} | {miles(cuantos)} |" for antes, ahora, cuantos in n.estados),
            "",
            "</details>",
        ]
    return "\n".join(lineas)


def _pasa_el_tope(control: str, parte: int, total: int) -> bool:
    """Con enteros: el 1 % justo no lo pasa, y sin total no hay nada que comparar."""
    return parte * 100 > total * TOPES[control]


def _cambiaron_mucho(antes: int | None, ahora: int) -> bool:
    """También hacia abajo, y de ninguno a alguno."""
    return antes is not None and abs(ahora - antes) * 100 > antes * CAMBIO_DE_ALTAS


def _parte(control: str, parte: int, total: int) -> str:
    """``101 de 10.000 (1,01 %; el tope es el 1 %)``."""
    porcentaje = f"{100 * parte / total:.2f}".replace(".", ",")
    return f"{miles(parte)} de {miles(total)} ({porcentaje} %; el tope es el {TOPES[control]} %)"


def _pesos(valor: Decimal) -> str:
    """Pesos enteros, con el signo antes: ``-$1.051``."""
    signo = "-" if valor < 0 else ""
    return f"{signo}${miles(int(abs(valor).to_integral_value(ROUND_HALF_UP)))}"
