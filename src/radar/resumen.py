"""Qué pasó en la corrida: pruebas, frescura y calidad, para la página de GitHub Actions.

Esa página y el registro los ve cualquiera, y un error de dbt puede traer el valor que no pudo
convertir: el nombre de una persona, por ejemplo. Por eso aquí solo salen nombres de pruebas y de
modelos, conteos y la clase del error. Para ver las filas hay que repetir la corrida en un
computador.

Uso: ``make resumen``, después de ``make build``, haya terminado bien o no. dbt no se entera de lo
que falla después: el flujo de GitHub lo dice en ``ESTADO_DEL_JOB``.
"""

from __future__ import annotations

import json
import os
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

import duckdb

from radar import rutas
from radar.calidad import RUTA_WAREHOUSE, tabla_de_resultados
from radar.extract.carga import miles

_RAIZ = Path(__file__).resolve().parents[2]
TARGET = _RAIZ / "transform" / "target"

# Qué hacer con las pruebas que piden un arreglo a mano, según cómo empieza su nombre.
AYUDAS = {
    "mart_modalidad_conocida": "La fuente trae una modalidad nueva: agrégala, con su grupo, a "
    "`transform/seeds/mapa_modalidades.csv`.",
    "ind_proceso_esta_completo": "Falta o sobra un proceso en los indicadores. Casi siempre es una "
    "modalidad nueva: si también avisa «procesos_modalidad_conocida», agrégala, con su grupo, a "
    "`transform/seeds/mapa_modalidades.csv`.",
    "mart_departamento_de_la_region": "Salió un departamento que no es de la región: revisa "
    "`config/alcance.yml`.",
    "dq_resultados_bajo_su_tope": "Mira en la tabla de calidad qué regla pasó su tope. Si es un "
    "error pasajero de la fuente, espera. Si es permanente, sube su tope en "
    "`transform/seeds/reglas_calidad.csv` y explica por qué.",
    "ipc_al_dia": "Falta el índice de algún mes: agrega su línea a `transform/seeds/ipc.csv`. Está "
    "en el boletín del IPC, en www.dane.gov.co. Mientras tanto, los pesos constantes de ese mes "
    "son provisionales.",
    "smmlv_al_dia": "Falta el salario mínimo de un año: agrega su línea a "
    "`transform/seeds/smmlv.csv`, con el decreto que lo fija. Mientras tanto, las reglas de alerta "
    "miden los contratos de ese año con el último que haya.",
    "umbrales_valor_al_dia": "Los umbrales de la regla R08 ya son viejos: corre `make umbrales` y "
    "sube la versión de la regla, como dice `docs/operacion.md`. Mientras tanto, R08 compara con "
    "los de antes.",
    "umbrales_valor_con_su_base": "Cambió el mes de los pesos constantes, y los umbrales de la "
    "regla R08 siguen en los de antes: corre `make umbrales`, sube la versión de la regla y repite "
    "`make build`.",
    "source_convierte_": "La fuente cambió el formato de una columna: ajusta su macro en "
    "`transform/macros/limpieza.sql`.",
}
OTRA = "Corre `make pipeline` en tu computador y mira la prueba: ahí sí se ven las filas."

# Las clases de error de DuckDB. Lo que siga en el mensaje puede ser un dato.
_CLASE = re.compile(
    r"^\s*((?:Binder|Catalog|Constraint|Conversion|IO|Internal|Invalid Input|Out of Memory"
    r"|Out of Range|Parser|Type Mismatch) Error):",
    re.MULTILINE,
)


def resumen(target: Path, base: Path, *, fallo: bool = False) -> str:
    """La página de la corrida, en Markdown: ``target`` es la carpeta de dbt, y ``base`` la suya.
    ``fallo`` dice si algo ya detuvo la corrida, aunque no haya sido dbt."""
    return "\n\n".join(filter(None, (_build(target, fallo), _frescura(target), _calidad(base))))


def main() -> int:
    base = rutas.desde_entorno("RADAR_WAREHOUSE", RUTA_WAREHOUSE)
    print(resumen(TARGET, base, fallo=os.environ.get("ESTADO_DEL_JOB") == "failure"))
    return 0


def _build(target: Path, fallo: bool) -> str:
    """Cuántas pruebas pasaron y, si algo detuvo la corrida, qué fue y qué hacer."""
    titulo = "## Las pruebas de los datos\n\n"
    corrida = _leer(target / "run_results.json")
    if corrida is None or corrida["args"]["which"] != "build":
        return (
            f"{titulo}**dbt no llegó a correr: no se publica nada.** El paso en rojo dice dónde se "
            "detuvo la corrida."
        )
    resultados = corrida["results"]
    pruebas = Counter(r["status"] for r in resultados if r["unique_id"].startswith("test."))
    detuvieron = [r for r in resultados if r["status"] in ("fail", "error")]
    avisaron = [r for r in resultados if r["status"] == "warn"]
    piden_algo = [r for r in avisaron if _ayuda(r) != OTRA]
    los_demas = [r for r in avisaron if _ayuda(r) == OTRA]
    if detuvieron:
        como = "**El build se detuvo: no se publica nada.**"
    elif fallo:
        como = (
            "**El build pasó, pero la corrida falló después: no se publica nada.** El motivo está "
            "en esta misma página: en *Annotations* o en las novedades."
        )
    else:
        como = "El build terminó bien."
    partes = [f"{titulo}{como} De las pruebas, {_conteo(pruebas)}."]
    if detuvieron:
        partes.append(
            _tabla(
                ("Qué lo detuvo", "Filas", "Qué hacer"),
                ((_que(r), _cuantas(r), _ayuda(r)) for r in detuvieron),
            )
        )
    if piden_algo:
        partes.append(
            _tabla(
                ("Avisó", "Filas", "Qué hacer"),
                ((_que(r), _cuantas(r), _ayuda(r)) for r in piden_algo),
            )
        )
    if los_demas:
        partes.append(
            _plegada(
                "Las que avisaron: no detienen, pero conviene mirarlas",
                _tabla(("Prueba", "Filas"), ((_que(r), _cuantas(r)) for r in los_demas)),
            )
        )
    return "\n\n".join(partes)


def _frescura(target: Path) -> str:
    """El último dato de cada fuente, según ``make frescura``."""
    corrida = _leer(target / "sources.json")
    if corrida is None:
        return ""
    filas, atrasadas = [], []
    for fuente in sorted(corrida["results"], key=lambda f: f["unique_id"]):
        tabla = fuente["unique_id"].rsplit(".", 1)[1]
        if fuente["status"] != "pass":
            atrasadas.append(tabla)
        if "max_loaded_at" in fuente:
            dias = int(fuente["max_loaded_at_time_ago_in_s"] // 86_400)
            filas.append((tabla, fuente["max_loaded_at"][:10], miles(dias)))
        else:
            filas.append((tabla, "—", "—"))
    tabla = _plegada(
        "El último dato de cada fuente", _tabla(("Fuente", "Último dato", "Días"), filas)
    )
    if not atrasadas:
        return tabla
    return (
        f"**Sin datos nuevos en más de diez días, o sin poder mirarlos: {', '.join(atrasadas)}.** "
        f"Puede que la fuente haya dejado de actualizarse.\n\n{tabla}"
    )


def _calidad(base: Path) -> str:
    """La tabla de ``make calidad``. Si el build no alcanzó a armarla, no sale."""
    try:
        return _plegada("Cuántos registros toca cada regla de calidad", tabla_de_resultados(base))
    except duckdb.Error:
        return ""


def _leer(archivo: Path) -> dict | None:
    return json.loads(archivo.read_text(encoding="utf-8")) if archivo.is_file() else None


def _conteo(pruebas: Counter[str]) -> str:
    """``230 pasaron, 14 avisaron, 1 detuvo el build y 3 no alcanzaron a correr``."""
    detuvieron = pruebas["fail"] + pruebas["error"]
    partes = [
        _cuantos(pruebas["pass"], "pasó", "pasaron"),
        _cuantos(pruebas["warn"], "avisó", "avisaron"),
        _cuantos(detuvieron, "detuvo el build", "detuvieron el build"),
    ]
    sin_correr = _cuantos(pruebas["skipped"], "no alcanzó a correr", "no alcanzaron a correr")
    return f"{', '.join(partes)} y {sin_correr}"


def _cuantos(numero: int, uno: str, varios: str) -> str:
    return f"{miles(numero)} {uno if numero == 1 else varios}"


def _que(resultado: dict) -> str:
    """El nombre de la prueba o del modelo y, si fue un error, su clase. Nunca el mensaje."""
    nombre = f"`{_nombre(resultado)}`"
    if resultado["status"] != "error":
        return nombre
    clase = _CLASE.search(resultado["message"] or "")
    return f"{nombre} ({clase[1] if clase else 'error'})"


def _nombre(resultado: dict) -> str:
    """De ``test.radar.mart_modalidad_conocida.b2b0400f93``, el tercer pedazo."""
    return resultado["unique_id"].split(".")[2]


def _cuantas(resultado: dict) -> str:
    return "—" if resultado["failures"] is None else miles(resultado["failures"])


def _ayuda(resultado: dict) -> str:
    nombre = _nombre(resultado)
    return next((ayuda for comienzo, ayuda in AYUDAS.items() if nombre.startswith(comienzo)), OTRA)


def _tabla(columnas: Sequence[str], filas: Iterable[Sequence[str]]) -> str:
    lineas = [columnas, ["---"] * len(columnas), *filas]
    return "\n".join(f"| {' | '.join(linea)} |" for linea in lineas)


def _plegada(titulo: str, contenido: str) -> str:
    return f"<details>\n<summary>{titulo}</summary>\n\n{contenido}\n\n</details>"


if __name__ == "__main__":
    raise SystemExit(main())
