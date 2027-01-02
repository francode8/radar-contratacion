"""Seeds de referencia: las tablas pequeñas que se mantienen a mano en ``transform/seeds/``.

dbt carga lo que diga el CSV, esté bien o mal. Por eso cada prueba lo compara con algo que no
salió del mismo CSV: el aumento que fijó cada decreto, la variación que publica el DANE o la fecha
que se calcula desde la ley.
"""

import calendar
import csv
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import duckdb
import pytest

SEEDS = Path(__file__).resolve().parents[1] / "transform" / "seeds"
TIPOS = {
    "smmlv": {
        "anio": "INTEGER",
        "valor": "DECIMAL(18,2)",
        "norma": "VARCHAR",
        "fuente_url": "VARCHAR",
        "fecha_consulta": "DATE",
    },
    "ipc": {"mes": "DATE", "indice": "DECIMAL(9,2)"},
    "festivos": {"fecha": "DATE", "nombre": "VARCHAR"},
    "ley_garantias": {
        "eleccion": "VARCHAR",
        "restriccion": "VARCHAR",
        "fecha_inicio": "DATE",
        "fecha_fin": "DATE",
        "fuente_url": "VARCHAR",
        "fecha_consulta": "DATE",
        "nota": "VARCHAR",
    },
    "mapa_modalidades": {"modalidad": "VARCHAR", "grupo_modalidad": "VARCHAR"},
    "mapa_fases": {"fase_fuente": "VARCHAR", "fase": "VARCHAR"},
    "mapa_tipos_empresa": {
        "tipo_empresa": "VARCHAR",
        "tipo_proveedor": "VARCHAR",
        "muestra_nombre": "BOOLEAN",
    },
    "mapa_causales": {"causal": "VARCHAR", "sin_mercado": "BOOLEAN"},
    "plazos_minimos": {
        "modalidad": "VARCHAR",
        "desde": "DATE",
        "dias_habiles": "INTEGER",
        "norma": "VARCHAR",
        "fuente_url": "VARCHAR",
    },
    "reglas_alerta": {
        "regla": "VARCHAR",
        "version": "INTEGER",
        "vigente": "BOOLEAN",
        "nombre": "VARCHAR",
        "familia": "VARCHAR",
        "peso": "INTEGER",
        "umbral": "DOUBLE",
        "segundo_umbral": "DOUBLE",
        "unidad": "VARCHAR",
        "descripcion": "VARCHAR",
        "fuente": "VARCHAR",
        "fuente_url": "VARCHAR",
    },
    "reglas_calidad": {
        "regla": "VARCHAR",
        "tabla": "VARCHAR",
        "problema": "VARCHAR",
        "tratamiento": "VARCHAR",
        "tope_porcentaje": "DECIMAL(5,2)",
    },
    "unspsc": {
        "clase": "VARCHAR",
        "nombre_clase": "VARCHAR",
        "familia": "VARCHAR",
        "nombre_familia": "VARCHAR",
        "grupo": "VARCHAR",
        "nombre_grupo": "VARCHAR",
    },
}


def _leer(seed: str) -> list[dict[str, str]]:
    with (SEEDS / f"{seed}.csv").open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def test_los_seeds_cargan_con_sus_tipos(correr_dbt, tmp_path):
    warehouse = tmp_path / "radar.duckdb"
    resultado = correr_dbt(tmp_path / "raw", warehouse, "seed")
    assert resultado.success, resultado.exception
    with duckdb.connect(str(warehouse), read_only=True) as con:
        for seed, tipos in TIPOS.items():
            columnas = con.execute(f"DESCRIBE main.{seed}").fetchall()
            assert {nombre: tipo for nombre, tipo, *_ in columnas} == tipos, seed
            assert con.execute(f"SELECT count(*) FROM main.{seed}").fetchone()[0] > 0, seed


def test_smmlv_sube_lo_que_dice_cada_decreto():
    valores = {int(fila["anio"]): float(fila["valor"]) for fila in _leer("smmlv")}
    assert list(valores) == list(range(2015, 2028))
    subidas = {anio: (valores[anio] / valores[anio - 1] - 1) * 100 for anio in range(2016, 2028)}
    # En 2022 y 2024 se fijó una cifra redonda, un millón y 1.300.000 pesos, y el porcentaje sale de
    # ahí. Con esta tolerancia, un error de dos pesos ya se nota.
    decretadas = {
        2016: 7.0,
        2017: 7.0,
        2018: 5.9,
        2019: 6.0,
        2020: 6.0,
        2021: 3.5,
        2022: 10.0684,
        2023: 16.0,
        2024: 12.069,
        2025: 9.5,
        2026: 23.0,
        2027: 10.1,
    }
    assert subidas == pytest.approx(decretadas, abs=0.0001)


def test_ipc_da_las_variaciones_que_publica_el_dane():
    """Las variaciones salen de los boletines del DANE; el seed solo trae el índice."""
    indice = {date.fromisoformat(fila["mes"]): float(fila["indice"]) for fila in _leer("ipc")}
    # Un mes tras otro, sin huecos. Eran 143 en noviembre de 2026, y cada boletín agrega uno.
    assert len(indice) >= 143
    assert list(indice) == [date(2015 + i // 12, i % 12 + 1, 1) for i in range(len(indice))]
    assert indice[date(2018, 12, 1)] == 100

    def variacion(hasta: tuple[int, int], desde: tuple[int, int]) -> float:
        return (indice[date(*hasta, 1)] / indice[date(*desde, 1)] - 1) * 100

    diciembre = {
        2016: 5.75,
        2017: 4.09,
        2018: 3.18,
        2019: 3.80,
        2020: 1.61,
        2021: 5.62,
        2022: 13.12,
        2023: 9.28,
        2024: 5.20,
    }
    for anio, anual in diciembre.items():
        assert variacion((anio, 12), (anio - 1, 12)) == pytest.approx(anual, abs=0.01), anio

    assert variacion((2026, 11), (2026, 10)) == pytest.approx(0.37, abs=0.01)
    assert variacion((2026, 11), (2025, 12)) == pytest.approx(6.33, abs=0.01)
    assert variacion((2026, 11), (2025, 11)) == pytest.approx(6.62, abs=0.01)
    assert variacion((2025, 11), (2024, 11)) == pytest.approx(5.30, abs=0.01)
    assert variacion((2026, 9), (2025, 9)) == pytest.approx(6.29, abs=0.01)


def test_ipc_mensual_se_mantiene_en_el_rango_esperado():
    for anterior, actual in pairwise(_leer("ipc")):
        variacion = (Decimal(actual["indice"]) / Decimal(anterior["indice"]) - 1) * 100
        assert -0.5 <= variacion <= 2, actual["mes"]


def _pascua(anio: int) -> date:
    """El domingo de Pascua (algoritmo gregoriano de Meeus)."""
    a, (b, c) = anio % 19, divmod(anio, 100)
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    mes, dia = divmod(h + m - 7 * n + 114, 31)
    return date(anio, mes, dia + 1)


def _al_lunes(dia: date) -> date:
    return dia + timedelta((7 - dia.weekday()) % 7)


def _festivos(anio: int) -> set[date]:
    """Ley 51 de 1983: unos caen en su fecha, otros pasan al lunes y otros dependen de la Pascua."""
    en_su_fecha = [(1, 1), (5, 1), (7, 20), (8, 7), (12, 8), (12, 25)]
    al_lunes = [(1, 6), (3, 19), (6, 29), (8, 15), (10, 12), (11, 1), (11, 11)]
    if anio >= 2026:
        al_lunes.append((7, 9))  # Ley 2578 de 2026, art. 6
    # Jueves y Viernes Santo; la Ascensión, el Corpus Christi y el Sagrado Corazón, ya en lunes.
    desde_la_pascua = [-3, -2, 43, 64, 71]
    return (
        {date(anio, mes, dia) for mes, dia in en_su_fecha}
        | {_al_lunes(date(anio, mes, dia)) for mes, dia in al_lunes}
        | {_pascua(anio) + timedelta(dias) for dias in desde_la_pascua}
    )


def test_festivos_son_los_que_manda_la_ley():
    filas = _leer("festivos")
    fechas = [date.fromisoformat(fila["fecha"]) for fila in filas]
    assert fechas == sorted(set().union(*(_festivos(anio) for anio in range(2015, 2028))))
    assert len(fechas) == 234
    nombres = {fila["fecha"]: fila["nombre"] for fila in filas}
    assert all(nombre == nombre.strip() != "" for nombre in nombres.values())
    # San Pedro y el Sagrado Corazón cayeron el mismo lunes: un día, dos nombres.
    dobles = {fecha for fecha, nombre in nombres.items() if "; " in nombre}
    assert dobles == {"2019-07-01", "2025-06-30"}


def _ultimo_domingo(anio: int, mes: int) -> date:
    ultimo = date(anio, mes, calendar.monthrange(anio, mes)[1])
    return ultimo - timedelta((ultimo.weekday() + 1) % 7)


def _segundo_domingo(anio: int, mes: int) -> date:
    primero = date(anio, mes, 1)
    return primero + timedelta(6 - primero.weekday() + 7)


def _cuatro_meses_antes(dia: date) -> date:
    anio, mes = (dia.year, dia.month - 4) if dia.month > 4 else (dia.year - 1, dia.month + 8)
    return date(anio, mes, min(dia.day, calendar.monthrange(anio, mes)[1]))


def test_ley_de_garantias_empieza_cuatro_meses_antes():
    """Las fechas de cada elección se calculan desde la ley, no se copian del seed.

    Territoriales: último domingo de octubre (Ley 163 de 1994, art. 1). Congreso: segundo domingo
    de marzo. Presidente: último domingo de mayo (Código Electoral, art. 207) y, en segunda
    vuelta, tres semanas después (Constitución, art. 190). Las tres últimas tuvieron segunda vuelta.
    """
    convenios, directa = "Convenios interadministrativos", "Contratación directa"
    esperadas = set()
    for anio in (2015, 2019, 2023, 2027):
        eleccion = _ultimo_domingo(anio, 10)
        inicio = _cuatro_meses_antes(eleccion)
        esperadas.add((f"Territoriales {anio}", convenios, inicio, eleccion))
    for anio in (2018, 2022, 2026):
        presidente = _ultimo_domingo(anio, 5)
        segunda_vuelta = presidente + timedelta(weeks=3)
        congreso = _cuatro_meses_antes(_segundo_domingo(anio, 3))
        esperadas.add((f"Nacionales {anio}", convenios, congreso, segunda_vuelta))
        inicio = _cuatro_meses_antes(presidente)
        esperadas.add((f"Nacionales {anio}", directa, inicio, segunda_vuelta))
    filas = _leer("ley_garantias")
    periodos = [
        (
            fila["eleccion"],
            fila["restriccion"],
            date.fromisoformat(fila["fecha_inicio"]),
            date.fromisoformat(fila["fecha_fin"]),
        )
        for fila in filas
    ]
    assert len(periodos) == len(esperadas) == 10
    assert set(periodos) == esperadas
    # Dos periodos de la misma restricción no se cruzan: un contrato cae en uno solo.
    for restriccion in (convenios, directa):
        fechas = sorted((inicio, fin) for _, r, inicio, fin in periodos if r == restriccion)
        assert all(fin < inicio for (_, fin), (inicio, _) in pairwise(fechas))


def test_mapa_de_modalidades():
    grupos = {
        "Competitiva": {
            "Licitación pública",
            "Licitación pública Obra Publica",
            "Selección Abreviada de Menor Cuantía",
            "Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes",
            "Selección abreviada subasta inversa",
            "Concurso de méritos abierto",
            "Mínima cuantía",
        },
        "Directa": {"Contratación directa", "Contratación Directa (con ofertas)"},
        "Régimen especial": {
            "Contratación régimen especial",
            "Contratación régimen especial (con ofertas)",
        },
        "Otra": {
            "Enajenación de bienes con subasta",
            "Enajenación de bienes con sobre cerrado",
        },
    }
    filas = _leer("mapa_modalidades")
    assert len(filas) == 13
    por_grupo: dict[str, set[str]] = {}
    for fila in filas:
        por_grupo.setdefault(fila["grupo_modalidad"], set()).add(fila["modalidad"])
    assert por_grupo == grupos


def test_mapa_de_causales():
    """En seis no hay con quién competir: la otra parte es otra entidad, un inmueble o un banco."""
    filas = {fila["causal"]: fila["sin_mercado"] for fila in _leer("mapa_causales")}
    assert set(filas.values()) == {"true", "false"}
    assert {causal for causal, sin_mercado in filas.items() if sin_mercado == "true"} == {
        "Contratos o convenios Interadministrativos (valor cero)",
        "Contratos o convenios Interadministrativos (con valor)",
        "Arrendamiento de inmuebles",
        "Adquisición de inmuebles",
        "Prestamo de uso",
        "Operaciones de Crédito Público",
    }
    assert "Servicios profesionales y apoyo a la gestión" in filas
    assert len(filas) == len(_leer("mapa_causales")) == 16


def test_cada_regla_tiene_una_version_vigente():
    """Los pesos y los umbrales que se aprobaron. Cambiar uno pide una versión nueva y un PR."""
    filas = _leer("reglas_alerta")
    vigentes = {fila["regla"]: fila for fila in filas if fila["vigente"] == "true"}
    assert {
        regla: (f["familia"], f["peso"], f["umbral"], f["segundo_umbral"], f["unidad"])
        for regla, f in vigentes.items()
    } == {
        "R01": ("Cambios", "3", "0.4", "", "razón"),
        "R02": ("Cambios", "2", "0.5", "30", "razón"),
        "R03": ("Competencia", "2", "1", "", "oferentes"),
        "R04": ("Competencia", "3", "", "", "días hábiles"),
        "R05": ("Competencia", "3", "1000", "", "salarios mínimos"),
        "R06": ("Competencia", "3", "3", "30", "procesos"),
        "R07": ("Proveedor", "2", "30", "1000", "días"),
        "R08": ("Valor", "2", "3.5", "30", "z robusto"),
        "R09": ("Pago", "2", "0.4", "", "razón"),
        "R10": ("Calendario", "0", "", "", "día"),
    }
    versiones: dict[str, list[int]] = {}
    for fila in filas:
        versiones.setdefault(fila["regla"], []).append(int(fila["version"]))
    for regla, numeros in versiones.items():
        assert numeros == list(range(1, len(numeros) + 1)), regla
        assert int(vigentes[regla]["version"]) == max(numeros), regla
        assert sum(f["vigente"] == "true" for f in filas if f["regla"] == regla) == 1, regla


def test_los_plazos_minimos_son_los_de_la_norma():
    """Decreto 1082 de 2015, Ley 1474 de 2011 y Decreto 1860 de 2021, que rige tres meses después de
    su expedición."""
    filas = _leer("plazos_minimos")
    plazos = {(f["modalidad"], f["desde"]): int(f["dias_habiles"]) for f in filas}
    assert len(plazos) == len(filas)
    assert plazos == {
        ("Licitación pública", "2015-01-01"): 10,
        ("Licitación pública Obra Publica", "2015-01-01"): 10,
        ("Selección Abreviada de Menor Cuantía", "2015-01-01"): 5,
        ("Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes", "2015-01-01"): 5,
        ("Selección abreviada subasta inversa", "2015-01-01"): 5,
        ("Concurso de méritos abierto", "2015-01-01"): 5,
        ("Mínima cuantía", "2015-01-01"): 1,
        ("Mínima cuantía", "2022-03-24"): 2,
    }
    # Una modalidad competitiva sin plazo dejaría a todos sus contratos sin evaluar.
    competitivas = {
        f["modalidad"] for f in _leer("mapa_modalidades") if f["grupo_modalidad"] == "Competitiva"
    }
    assert {modalidad for modalidad, _ in plazos} == competitivas


def test_mapa_de_fases_no_junta_fases_distintas():
    """Solo se juntan las dos formas de escribir «Presentación de observaciones»."""
    filas = _leer("mapa_fases")
    assert len(filas) == 10
    assert {fila["fase_fuente"]: fila["fase"] for fila in filas} == {
        "Presentación de oferta": "Presentación de oferta",
        "Fase de ofertas": "Fase de ofertas",
        "Presentación de observaciones": "Presentación de observaciones",
        "Presentación de Observaciones": "Presentación de observaciones",
        "Manifestación de interés (Menor Cuantía)": "Manifestación de interés (menor cuantía)",
        "Clarification submission": "Presentación de aclaraciones",
        "Fase de Selección (Presentación de ofertas)": (
            "Fase de selección (presentación de ofertas)"
        ),
        "Pré-Calificación de competidores": "Precalificación de competidores",
        "Selección de ofertas (borrador)": "Selección de ofertas (borrador)",
        "Proceso de ofertas": "Proceso de ofertas",
    }


def test_solo_los_tipos_de_la_lista_muestran_su_nombre():
    """Un tipo que suele llevar el nombre de una persona no entra (ADR-005)."""
    filas = _leer("mapa_tipos_empresa")
    assert len(filas) == 31
    protegidos = {f["tipo_empresa"]: f for f in filas if f["muestra_nombre"] == "false"}
    assert {tipo: fila["tipo_proveedor"] for tipo, fila in protegidos.items()} == {
        "Persona Natural colombiana": "Persona natural",
        "Persona Natural Extranjera": "Persona natural",
        "Consorcio": "Consorcio o unión temporal",
        "Unión Temporal": "Consorcio o unión temporal",
        "Promesa de Sociedad Futura": "Consorcio o unión temporal",
        "Empresa unipersonal colombiana": "Sin clasificar",
        "Otro": "Sin clasificar",
        "Veeduria Ciudadana": "Sin clasificar",
    }
    mostrados = [f for f in filas if f["tipo_empresa"] not in protegidos]
    assert {f["muestra_nombre"] for f in mostrados} == {"true"}
    assert {f["tipo_proveedor"] for f in mostrados} == {"Persona jurídica"}


def test_unspsc_cumple_la_jerarquia_del_codigo():
    """El código ya dice la familia y el segmento: los nombres no lo pueden contradecir."""
    filas = _leer("unspsc")
    clases = [fila["clase"] for fila in filas]
    assert clases == sorted(set(clases))
    assert all(len(clase) == 6 and clase.isdecimal() for clase in clases)
    assert all(fila["familia"] == fila["clase"][:4] for fila in filas)
    assert all(all(fila.values()) for fila in filas)
    # Una familia tiene un solo nombre, y todo un segmento (los dos primeros dígitos), un grupo.
    familias = {(fila["familia"], fila["nombre_familia"]) for fila in filas}
    assert len(familias) == len({familia for familia, _ in familias})
    grupos = {(fila["clase"][:2], fila["grupo"], fila["nombre_grupo"]) for fila in filas}
    assert len(grupos) == len({segmento for segmento, *_ in grupos})
