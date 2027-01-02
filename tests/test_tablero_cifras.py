"""Las cifras que el tablero tiene que mostrar, con tablas chicas calculadas a mano.

Cada prueba escribe los Parquet de un release con las pocas filas que necesita. Lo que no dice es
igual en todas: la entidad «a», la empresa «p», contratación directa y un millón de pesos.
"""

import csv
import itertools
from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pytest

from proyecto_pbip import filas_escritas, leer_modelo
from radar import tablero
from radar.cuentas import EN_LA_FRASE, FILAS
from radar.export.parquet import EXPORTABLES
from radar.tablero import Cifra, comparar, esperadas

MODELO = Path(__file__).parents[1] / "powerbi" / "Radar.SemanticModel"
RESTRINGIDOS = (
    (date(2022, 1, 29), date(2022, 6, 19)),
    (date(2026, 1, 31), date(2026, 6, 21)),
)
MESES = (
    *("enero", "febrero", "marzo", "abril", "mayo", "junio"),
    *("julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"),
)
MODALIDADES = (
    ("-1", "Sin información", "Sin información"),
    ("directa", "Contratación directa", "Directa"),
    ("minima", "Mínima cuantía", "Competitiva"),
    ("licitacion", "Licitación pública", "Competitiva"),
    ("especial", "Contratación régimen especial", "Régimen especial"),
)
REGLAS = (
    ("R01-1", "Adición cercana al tope", 3),
    ("R03-1", "Un solo oferente", 2),
    ("R10-1", "Firma en día no hábil", 0),
)
_numeros = itertools.count(1)


def _dice(texto: str) -> str:
    return texto.replace(" %", "\u00a0%")


# --- Cómo se arma un release chico ---------------------------------------------------------------


def _contratos(cuantos: int, dia: str = "2026-08-10", **otros) -> list[dict]:
    return [
        {
            "id_contrato": f"CO1.PCCNTR.{next(_numeros)}",
            "entidad_key": "a",
            "proveedor_key": "p",
            "modalidad_key": "directa",
            "categoria_key": "-1",
            "fecha_firma_key": int(dia.replace("-", "")),
            "fecha_firma": dia,
            "tipo_de_contrato": "Obra",
            "es_prestacion_servicios": False,
            "valor_contrato_constante": 1_000_000,
            "valor_extremo": False,
            "prioridad": "Solo en cifras",
            "fecha_extraccion": "2027-01-11",
        }
        | otros
        for _ in range(cuantos)
    ]


def _procesos(cuantos: int, dia: str = "2026-08-10", **otros) -> list[dict]:
    return [
        {
            "id_del_proceso": f"CO1.REQ.{next(_numeros)}",
            "entidad_key": "a",
            "modalidad_key": "minima",
            "fecha_publicacion_key": int(dia.replace("-", "")),
            "n_oferentes": 2,
        }
        | otros
        for _ in range(cuantos)
    ]


def _anual(
    medida: str,
    valor: float | None,
    entidad: str = "a",
    anio: int = 2026,
    ambito: str = "Todos",
    de: int = 40,
    **otros,
) -> dict:
    """Una fila de ``ind_entidad_anual``. ``de`` es la base y también el denominador."""
    return {
        "entidad_key": entidad,
        "anio": anio,
        "fecha_anio_key": anio * 10_000 + 101,
        "anio_completo": anio < 2027,
        "ambito": ambito,
        "medida": medida,
        "numerador": None if valor is None else valor * de,
        "denominador": de,
        "valor": valor,
        "n_base": de,
    } | otros


def _calendario() -> list[dict]:
    dias = [date(2020, 1, 1) + timedelta(dias) for dias in range(8 * 366)]
    return [
        {"fecha_key": -1, "nombre_mes": "Sin información"},
        *(
            {
                "fecha_key": int(dia.strftime("%Y%m%d")),
                "fecha": dia,
                "anio": dia.year,
                "mes": dia.month,
                "nombre_mes": MESES[dia.month - 1],
                "ley_garantias_directa": any(
                    desde <= dia <= hasta for desde, hasta in RESTRINGIDOS
                ),
            }
            for dia in dias
        ),
    ]


def _release(carpeta: Path, tablas: dict[str, Iterable[dict]]) -> Path:
    """Los trece Parquet, con las filas que se piden y las dimensiones que esas filas usan."""
    contratos = list(tablas.get("fct_contratos", ()))
    anuales = list(tablas.get("ind_entidad_anual", ()))
    entidades = {fila["entidad_key"] for fila in (*contratos, *anuales)}
    proveedores = {fila["proveedor_key"] for fila in contratos}
    filas = {
        "dim_entidad": [
            {
                "entidad_key": clave,
                "codigo_entidad": clave.upper(),
                "nombre_entidad": f"Entidad {clave}",
            }
            for clave in sorted(entidades)
        ],
        "dim_proveedor": [
            {
                "proveedor_key": clave,
                "proveedor_nombre_publico": f"Empresa {clave}",
                "protegido": False,
            }
            for clave in sorted(proveedores)
        ],
        "dim_modalidad": [
            {"modalidad_key": clave, "modalidad": modalidad, "grupo_modalidad": grupo}
            for clave, modalidad, grupo in MODALIDADES
        ],
        "dim_fecha": _calendario(),
        "dim_regla": [
            {"regla_key": clave, "regla": clave[:3], "nombre": nombre, "peso": peso}
            for clave, nombre, peso in REGLAS
        ],
        "dq_resultados": [
            {"regla": "Q01", "registros": 5, "total": 100, "porcentaje": 5, "tope_porcentaje": 10}
        ],
    } | tablas
    carpeta.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as con:
        for tabla in EXPORTABLES:
            columnas = ", ".join(f"{columna} {tipo}" for columna, tipo in tabla.columnas)
            con.execute(f"CREATE TABLE {tabla.tabla} ({columnas})")
            for dados in _por_columnas(filas.get(tabla.tabla, ())):
                con.executemany(
                    f"INSERT INTO {tabla.tabla} ({', '.join(dados[0])}) "
                    f"VALUES ({', '.join('?' * len(dados[0]))})",
                    [list(fila.values()) for fila in dados],
                )
            con.execute(f"COPY {tabla.tabla} TO '{carpeta / tabla.tabla}.parquet' (FORMAT parquet)")
    return carpeta


def _por_columnas(filas: Iterable[dict]) -> list[list[dict]]:
    grupos: dict[tuple[str, ...], list[dict]] = {}
    for fila in filas:
        grupos.setdefault(tuple(fila), []).append(fila)
    return list(grupos.values())


def _cifras(carpeta: Path, anio: int = 2026, **tablas: Iterable[dict]) -> dict[tuple, object]:
    """Por (corte, clave, medida). Lo que Power BI deja vacío no está."""
    todas = esperadas(_release(carpeta, tablas), anio)
    assert len({cifra[:3] for cifra in todas}) == len(todas), "una cifra está dos veces"
    return {cifra[:3]: cifra.valor for cifra in todas if cifra.valor is not None}


def _de(cifras: dict[tuple, object], consulta: str, medida: str) -> dict[str, object]:
    """Una medida en todas las claves de un corte."""
    return {
        clave: valor
        for (corte, clave, nombre), valor in cifras.items()
        if (corte, nombre) == (consulta, medida)
    }


# --- El año --------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def con_2027_empezado(tmp_path_factory) -> dict[tuple, object]:
    """Solo contratación directa. 2022 y 2026 tuvieron Ley de Garantías, y 2021 es el primer año."""
    firmas = (
        ("2021-05-10", 1),
        *(("2022-01-10", 10), ("2022-08-10", 30)),
        *(("2025-01-10", 4), ("2025-08-10", 36)),
        *(("2026-01-10", 20), ("2026-08-10", 20)),
        ("2027-01-08", 50),
    )
    return _cifras(
        tmp_path_factory.mktemp("2027"),
        fct_contratos=[fila for dia, cuantos in firmas for fila in _contratos(cuantos, dia)],
        ind_entidad_anual=[
            _anual("pct_contratos_con_adicion", 0.1, anio=anio) for anio in (2022, 2025, 2026, 2027)
        ],
    )


def test_un_ano_recien_empezado_no_se_compara(con_2027_empezado):
    """En enero de 2027 todas las firmas del año son de enero, y eso no dice nada."""
    cifras = con_2027_empezado
    assert cifras["general", "2026·Incluida", "Texto de la Ley de Garantías"] == _dice(
        "En 2026, el 50 % de los contratos directos del año se firmó en enero. En 2025, sin "
        "restricción, fue el 10 %."
    )
    assert set(_de(cifras, "periodo", "% que subió en el periodo")) == {
        f"{anio}·Incluida" for anio in (2022, 2025, 2026)
    }
    assert _de(cifras, "modalidad", "% de cada modalidad") == {
        f"{anio}·Directa·{opcion}": 1.0
        for anio in (2022, 2025, 2026)
        for opcion in ("Incluida", "Sin ella")
    }
    del_mapa = _de(cifras, "periodo", "% de los directos del año")
    assert del_mapa["2026·1·Incluida"] == 0.5
    assert "2027·1·Incluida" not in del_mapa


def test_un_ano_recien_empezado_si_se_cuenta_y_se_dice(con_2027_empezado):
    cifras = con_2027_empezado
    assert cifras["periodo", "2027·Incluida", "Firmados en el periodo"] == 50
    assert cifras["periodo", "2027·1·Incluida", "Firmados en el periodo"] == 50
    assert cifras["general", "2026·Incluida", "Años sin porcentaje"] == (
        "Sin 2021, 2023 y 2024: firmó menos de 30 contratos. 2027 todavía recibe firmas."
    )
    # El año con el que se compara a 2021 es el último completo.
    texto = cifras["general", "2026·Incluida", "Texto de los firmados cada mes"]
    assert "En 2021 firmaron 1 entidad y en 2026, 1:" in texto


def test_los_primeros_dias_de_enero_hay_dos_anos_sin_terminar(tmp_path):
    """Un año se da por completo diez días después. Ninguno de los dos se calla sin decirlo."""
    cifras = _cifras(
        tmp_path,
        fct_contratos=[
            fila for anio in range(2021, 2028) for fila in _contratos(30, f"{anio}-01-02")
        ],
        ind_entidad_anual=[
            _anual("pct_contratos_con_adicion", 0.1, anio=anio, anio_completo=anio < 2026)
            for anio in range(2021, 2028)
        ],
    )
    sin_terminar = "2026 y 2027 todavía reciben firmas."
    assert cifras["general", "2026·Incluida", "Años sin terminar"] == sin_terminar
    assert cifras["general", "2026·Incluida", "Años sin porcentaje"] == sin_terminar
    con_porcentaje = _de(cifras, "modalidad", "% de cada modalidad")
    assert {clave[:4] for clave in con_porcentaje} == {str(anio) for anio in range(2021, 2026)}


def test_el_ano_escogido_no_mueve_los_graficos_por_ano(con_2027_empezado):
    """Su eje es otra tabla: con el filtro en 2026 también se ven los demás."""
    firmados = _de(con_2027_empezado, "periodo", "Firmados en el periodo")
    assert {clave: n for clave, n in firmados.items() if clave.count("·") == 1} == {
        f"{anio}·{opcion}": n
        for anio, n in ((2021, 1), (2022, 40), (2025, 40), (2026, 40), (2027, 50))
        for opcion in ("Incluida", "Sin ella")
    }


def test_la_sombra_llega_hasta_la_columna_mas_alta(con_2027_empezado):
    sombra = _de(con_2027_empezado, "periodo", "Mes con restricción")
    assert sombra == {
        f"{anio}·{mes}·{opcion}": 50
        for anio in (2022, 2026)
        for mes in range(2, 7)
        for opcion in ("Incluida", "Sin ella")
    }


# --- Los filtros y el mínimo ---------------------------------------------------------------------


def test_el_filtro_de_servicios_mueve_contratos_e_indicadores(tmp_path):
    cifras = _cifras(
        tmp_path,
        fct_contratos=[
            *_contratos(40, es_prestacion_servicios=True),
            *_contratos(10),
            *_contratos(20, modalidad_key="minima"),
        ],
        ind_proceso=[*_procesos(10, n_oferentes=1), *_procesos(30)],
        ind_entidad_anual=[
            _anual("pct_contratos_con_adicion", 0.1, de=70),
            _anual("pct_contratos_con_adicion", 0.2, de=30, ambito="Sin prestación de servicios"),
        ],
    )
    for corte, clave in (("general", "2026"), ("entidad", "Entidad a")):
        medida = {
            opcion: {
                nombre: valor
                for (consulta, otra, nombre), valor in cifras.items()
                if (consulta, otra) == (corte, f"{clave}·{opcion}")
            }
            for opcion in ("Incluida", "Sin ella")
        }
        assert medida["Incluida"]["Contratos firmados"] == 70
        assert medida["Sin ella"]["Contratos firmados"] == 30
        assert medida["Incluida"]["% de contratos directos"] == pytest.approx(50 / 70)
        assert medida["Sin ella"]["% de contratos directos"] == pytest.approx(10 / 30)
        assert medida["Incluida"]["% que subió de valor"] == pytest.approx(0.1)
        assert medida["Sin ella"]["% que subió de valor"] == pytest.approx(0.2)
        # Los procesos no dicen de qué tipo son, y esa frase ya trae las dos cifras.
        for igual in ("% con un solo oferente", "Oferentes por proceso", "Frase de Cómo contratan"):
            assert medida["Incluida"][igual] == medida["Sin ella"][igual]
        assert medida["Incluida"]["% con un solo oferente"] == 0.25


def test_con_menos_de_treinta_no_hay_porcentaje(tmp_path):
    """Cada uno mira su propia base. Cero de treinta sí es un porcentaje: el 0 %."""
    cifras = _cifras(
        tmp_path,
        fct_contratos=[
            *_contratos(29, entidad_key="a"),
            *_contratos(30, entidad_key="b", modalidad_key="minima"),
        ],
        ind_proceso=[
            *_procesos(29, entidad_key="a", n_oferentes=1),
            *_procesos(30, entidad_key="b"),
            *_procesos(5, entidad_key="b", n_oferentes=None),
        ],
    )
    directos = _de(cifras, "entidad", "% de contratos directos")
    assert directos == {"Entidad b·Incluida": 0, "Entidad b·Sin ella": 0}
    un_oferente = _de(cifras, "entidad", "% con un solo oferente")
    assert un_oferente == {"Entidad b·Incluida": 0, "Entidad b·Sin ella": 0}
    assert cifras["entidad", "Entidad a·Incluida", "Con un solo oferente"] == 29
    assert cifras["entidad", "Entidad b·Incluida", "Procesos competitivos"] == 35
    assert cifras["entidad", "Entidad a·Incluida", "Frase de Resumen"] == (
        "En 2026, esta entidad firmó 29 contratos. Con menos de 30 no se sacan porcentajes."
    )


def test_los_contratos_sin_firma_no_cuentan(tmp_path):
    """No tienen año. Solo entran en el total de la página de calidad."""
    sin_firma = {"fecha_firma_key": -1, "fecha_firma": None, "prioridad": "Sin firma"}
    cifras = _cifras(tmp_path, fct_contratos=[*_contratos(30), *_contratos(4, **sin_firma)])
    assert cifras["general", "2026·Incluida", "Contratos firmados"] == 30
    assert cifras["general", "Todos·Incluida", "Contratos firmados"] == 30
    assert cifras["general", "Todos·Incluida", "Frase de Calidad"].startswith(
        "Salen de 34 contratos"
    )


def test_dos_entidades_con_el_mismo_nombre_no_se_juntan(tmp_path):
    """Power BI no distingue mayúsculas: «ALCALDÍA» y «Alcaldía» serían la misma."""
    cifras = _cifras(
        tmp_path,
        fct_contratos=[*_contratos(1, entidad_key="a"), *_contratos(2, entidad_key="b")],
        dim_entidad=[
            {"entidad_key": "a", "codigo_entidad": "701", "nombre_entidad": "Alcaldía"},
            {"entidad_key": "b", "codigo_entidad": "702", "nombre_entidad": "ALCALDÍA"},
        ],
    )
    assert _de(cifras, "entidad", "Contratos firmados") == {
        "Alcaldía (701)·Incluida": 1,
        "Alcaldía (701)·Sin ella": 1,
        "ALCALDÍA (702)·Incluida": 2,
        "ALCALDÍA (702)·Sin ella": 2,
    }


# --- El valor, los tipos y los proveedores -------------------------------------------------------


def test_los_extremos_solo_salen_donde_se_dice(tmp_path):
    gigante = {"proveedor_key": "q", "valor_contrato_constante": 900_000_000_000}
    cifras = _cifras(
        tmp_path,
        fct_contratos=[*_contratos(30), *_contratos(1, valor_extremo=True, **gigante)],
    )
    general = {
        medida: valor for (c, clave, medida), valor in cifras.items() if clave == "2026·Incluida"
    }
    assert general["Contratos firmados"] == 31
    assert general["Valor"] == 30_000_000
    assert general["Valor con extremos"] == 900_030_000_000
    assert general["Extremos por fuera"] == 1
    assert general["Proveedores con contrato"] == 1
    assert general["Texto del valor"] == "Por $900.030 millones"
    assert general["Texto del valor sin extremos"] == "$30 millones sin 1 valor extremo"
    assert cifras["periodo", "2026·Incluida", "Valor en el periodo"] == 30_000_000
    assert cifras["tipo", "Obra·Incluida", "Valor del tipo"] == 30_000_000
    assert _de(cifras, "mayores", "% del valor total") == {
        "Empresa p·Incluida": 1.0,
        "Empresa p·Sin ella": 1.0,
    }


def test_los_tipos_que_no_caben_van_juntos(tmp_path):
    """Los siete de más valor, y los demás en una sola barra."""
    nombres = ("Obra", "Otro", "Decreto 092 de 2017", "Seguros", "Comodato", "Consultoría")
    nombres += ("Suministros", "Compraventa", None)
    cifras = _cifras(
        tmp_path,
        fct_contratos=[
            fila
            for puesto, nombre in enumerate(nombres)
            for fila in _contratos(
                1, tipo_de_contrato=nombre, valor_contrato_constante=(9 - puesto) * 1_000
            )
        ],
    )
    assert {
        clave: valor
        for clave, valor in _de(cifras, "tipo", "Valor del tipo").items()
        if clave.endswith("Incluida")
    } == {
        "Obra·Incluida": 9_000,
        "Otro tipo·Incluida": 8_000,
        "Sin ánimo de lucro (Decreto 092)·Incluida": 7_000,
        "Seguros·Incluida": 6_000,
        "Comodato·Incluida": 5_000,
        "Consultoría·Incluida": 4_000,
        "Suministros·Incluida": 3_000,
        "Los demás tipos·Incluida": 2_000 + 1_000,
    }


def test_los_mayores_desempatan_siempre_igual(tmp_path):
    """Doce empresas con el mismo valor: las diez primeras son diez, y siempre las mismas."""
    claves = [f"p{numero:02}" for numero in range(1, 13)]
    cifras = _cifras(
        tmp_path,
        fct_contratos=[
            fila for clave in reversed(claves) for fila in _contratos(3, proveedor_key=clave)
        ],
    )
    suman = _de(cifras, "mayores", "% de los mayores")
    assert suman["10·Incluida"] == pytest.approx(10 / 12)
    assert suman["50·Incluida"] == suman["Todos·Incluida"] == 1
    acumulado = _de(cifras, "mayores", "% acumulado")
    assert {clave: round(valor * 12, 6) for clave, valor in acumulado.items()} == {
        f"Empresa {clave}·{opcion}": puesto
        for puesto, clave in enumerate(claves[:10], start=1)
        for opcion in ("Incluida", "Sin ella")
    }


# --- Los cambios ---------------------------------------------------------------------------------


def test_los_aumentos_incluyen_su_limite_de_arriba(tmp_path):
    """Sobre $100.000, así que $1 es el 0,001 %."""
    agregados = (1, 10_000, 10_001, 50_000, 50_001, 100_000, 101_000, 0, -500, None)
    cifras = _cifras(
        tmp_path,
        fct_contratos=[
            fila
            for agregado in agregados
            for fila in _contratos(1, valor_inicial_estimado=100_000, valor_adicionado=agregado)
        ],
    )
    por_grupo = _de(cifras, "aumento", "Subieron de valor")
    assert {clave: n for clave, n in por_grupo.items() if clave.endswith("Incluida")} == {
        "0 a 10·Incluida": 2,
        "10 a 20·Incluida": 1,
        "40 a 50·Incluida": 1,
        "50 a 60·Incluida": 1,
        "90 a 100·Incluida": 1,
        "más de 100·Incluida": 1,
    }
    assert cifras["general", "2026·Incluida", "Subieron de valor"] == 7


def test_los_dias_van_en_su_grupo(tmp_path):
    dias = (1, 30, 31, 60, 61, 90, 91, 180, 181, 0, -5, None)
    cifras = _cifras(
        tmp_path,
        fct_contratos=[fila for n in dias for fila in _contratos(1, dias_adicionados=n)],
    )
    por_grupo = _de(cifras, "días", "Se alargaron")
    assert {clave: n for clave, n in por_grupo.items() if clave.endswith("Incluida")} == {
        "1 a 30·Incluida": 2,
        "31 a 60·Incluida": 2,
        "61 a 90·Incluida": 2,
        "91 a 180·Incluida": 2,
        "Más de 180·Incluida": 1,
    }
    assert cifras["general", "2026·Incluida", "Se alargaron"] == 9


def test_los_cambios_se_suman_y_despues_se_dividen(tmp_path):
    """El promedio de dos porcentajes no es el porcentaje de los dos juntos."""
    cifras = _cifras(
        tmp_path,
        fct_contratos=[*_contratos(1, entidad_key="a"), *_contratos(1, entidad_key="b")],
        ind_entidad_anual=[
            _anual("pct_contratos_con_dias", 0.5, "a", de=20),
            _anual("pct_contratos_con_dias", 0.1, "b", de=80),
            # Del aumento total, la base son contratos, y el denominador, pesos.
            _anual("razon_adiciones", 0.2, "a", ambito="Sin extremos", de=1_000, n_base=29),
            _anual("razon_adiciones", 0.4, "b", ambito="Sin extremos", de=3_000, n_base=1),
        ],
    )
    assert cifras["general", "2026·Incluida", "% que se alargó"] == pytest.approx(18 / 100)
    assert cifras["general", "2026·Incluida", "Aumento total del valor"] == pytest.approx(0.35)
    assert ("entidad", "Entidad a·Incluida", "% que se alargó") not in cifras
    assert ("entidad", "Entidad a·Incluida", "Aumento total del valor") not in cifras


def test_un_contrato_con_dos_cesiones_se_cuenta_una_vez(tmp_path):
    uno, otro = _contratos(2)
    cambios = (
        (uno, "Cesion"),
        (uno, "Cesion"),
        (otro, "Suspensión"),
        (otro, "Adicion en el valor"),
    )
    cifras = _cifras(
        tmp_path,
        fct_contratos=[uno, otro],
        fct_modificaciones=[
            {
                "identificador_modificacion": f"m{i}",
                "id_contrato": fila["id_contrato"],
                "tipo": tipo,
            }
            for i, (fila, tipo) in enumerate(cambios)
        ],
    )
    assert cifras["general", "2026·Incluida", "Texto de cesiones y suspensiones"] == (
        "De los de 2026, además, 1 se cedió a otro proveedor y 1 se suspendió."
    )


# --- Las alertas ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def con_alertas(tmp_path_factory) -> dict[tuple, object]:
    """Dos en Alta, uno en Baja y treinta sin alerta. Solo el primero sigue en plazo."""
    alta = {"prioridad": "Alta", "reglas_aplicables": 8, "reglas_evaluadas": 8, "puntaje_alerta": 5}
    en_plazo = alta | {"id_contrato": "CO1.PCCNTR.1", "fecha_fin": "2027-01-11"}
    vencido = alta | {"id_contrato": "CO1.PCCNTR.2", "fecha_fin": "2027-01-10"}
    baja = {"prioridad": "Baja", "reglas_aplicables": 7, "reglas_evaluadas": 6, "puntaje_alerta": 2}
    baja |= {"id_contrato": "CO1.PCCNTR.3", "fecha_fin": "2025-12-31"}
    activadas = (
        ("CO1.PCCNTR.1", "R03-1", "Solo se presentó un proveedor."),
        ("CO1.PCCNTR.1", "R01-1", "Sus aumentos suman el 46 %."),
        ("CO1.PCCNTR.2", "R01-1", "Sus aumentos suman el 50 %."),
        ("CO1.PCCNTR.3", "R03-1", "Solo se presentó un proveedor."),
    )
    return _cifras(
        tmp_path_factory.mktemp("alertas"),
        fct_contratos=[
            *_contratos(1, "2026-08-10", **en_plazo),
            *_contratos(1, "2025-08-10", **vencido),
            *_contratos(1, "2025-08-10", **baja),
            *_contratos(30, prioridad="Sin alerta"),
        ],
        fct_alertas=[
            {"id_contrato": contrato, "regla_key": regla, "explicacion": explicacion}
            for contrato, regla, explicacion in activadas
        ],
    )


def test_la_frase_de_alertas_cuenta_las_altas(con_alertas):
    frase = {
        clave: con_alertas["general", clave, "Frase de Alertas"] for clave in _claves("general")
    }
    assert frase["Todos·Incluida"] == (
        "2 contratos están en prioridad Alta, y 1 sigue en plazo: conviene empezar por ese."
    )
    assert frase["2026·Incluida"] == (
        "1 contrato está en prioridad Alta, y sigue en plazo: conviene empezar por ese."
    )


def test_cada_prioridad_dice_cuantos_siguen_en_plazo(con_alertas):
    assert _de(con_alertas, "prioridad", "Para revisar") == {"Alta": 2, "Baja": 1}
    assert _de(con_alertas, "prioridad", "Texto de la prioridad") == {
        "Alta": "1 en plazo",
        "Baja": "0 en plazo",
    }


def test_un_contrato_con_dos_reglas_sale_en_las_dos(con_alertas):
    assert _de(con_alertas, "regla", "Contratos con la regla") == {
        "Adición cercana al tope·Alta": 2,
        "Un solo oferente·Alta": 1,
        "Un solo oferente·Baja": 1,
    }


def test_cada_contrato_dice_por_que_salio(con_alertas):
    """Las reglas van por su número, no en el orden en que llegaron."""
    primero = {
        medida: valor
        for (consulta, clave, medida), valor in con_alertas.items()
        if (consulta, clave) == ("contrato", "CO1.PCCNTR.1")
    }
    assert primero == {
        "Por qué salió": "Adición cercana al tope + Un solo oferente",
        "Explicación": "Sus aumentos suman el 46 %.\n\nSolo se presentó un proveedor.",
        "Título de por qué salió": "Por qué salió el contrato CO1.PCCNTR.1",
        "Texto de las reglas evaluadas": (
            "Es un contrato de obra. Se pudieron evaluar las 8 reglas que le aplican."
        ),
    }
    assert len(_de(con_alertas, "contrato", "Por qué salió")) == 3


def _claves(consulta: str) -> tuple[str, ...]:
    assert consulta == "general"
    return tuple(
        f"{anio}·{opcion}" for anio in ("2026", "Todos") for opcion in ("Incluida", "Sin ella")
    )


# --- La ficha de entidad -------------------------------------------------------------------------


def _pares(valores: Sequence[float], medida: str = "pct_contratos_directa", **otros) -> list[dict]:
    """Otras entidades, con esa cifra y sin régimen especial."""
    return [
        fila
        for numero, valor in enumerate(valores, start=1)
        for fila in (
            _anual("pct_contratos_regimen_especial", 0.0, f"par{numero}"),
            _anual(medida, valor, f"par{numero}", **otros),
        )
    ]


def _ficha(carpeta: Path, anuales: Iterable[dict], contratos: int = 40) -> dict[tuple, object]:
    return _cifras(
        carpeta,
        fct_contratos=_contratos(contratos),
        ind_entidad_anual=[_anual("pct_contratos_regimen_especial", 0.0), *anuales],
    )


DIRECTA = "Entidad a·Incluida·Contratación directa"


def test_los_pares_no_cuentan_a_la_entidad(tmp_path):
    cifras = _ficha(
        tmp_path,
        [
            _anual("pct_contratos_directa", 0.99),
            *_pares([0.1, 0.2, 0.3, 0.4, 0.5]),
            # Con menos de 30 contratos no hay porcentaje, así que no es par de nadie.
            _anual("pct_contratos_regimen_especial", None, "chica", nota="Menos de 30 contratos"),
            _anual("pct_contratos_directa", None, "chica", nota="Menos de 30 contratos"),
            # La mitad exacta va con las de régimen especial.
            _anual("pct_contratos_regimen_especial", 0.5, "mitad"),
            _anual("pct_contratos_directa", 0.9, "mitad"),
        ],
    )
    assert cifras["comparación", DIRECTA, "Cifra de la entidad"] == 0.99
    assert cifras["comparación", DIRECTA, "Pares con el dato"] == 5
    assert cifras["comparación", DIRECTA, "Cuartil de abajo"] == pytest.approx(0.2)
    assert cifras["comparación", DIRECTA, "Mediana de los pares"] == pytest.approx(0.3)
    assert cifras["comparación", DIRECTA, "Cuartil de arriba"] == pytest.approx(0.4)
    grupo = _de(cifras, "entidad", "Grupo de pares")
    assert grupo["Entidad mitad·Incluida"] == "Régimen especial"
    assert grupo["Entidad a·Incluida"] == grupo["Entidad par1·Incluida"] == "Los demás"
    assert "Entidad chica·Incluida" not in grupo
    assert cifras[
        "comparación", DIRECTA.replace("Entidad a", "Entidad chica"), "Nota de la cifra"
    ] == ("Menos de 30 contratos")


def test_con_cuatro_pares_no_hay_mediana(tmp_path):
    cifras = _ficha(
        tmp_path, [_anual("pct_contratos_directa", 0.99), *_pares([0.1, 0.2, 0.3, 0.4])]
    )
    assert cifras["comparación", DIRECTA, "Pares con el dato"] == 4
    for medida in ("Cuartil de abajo", "Mediana de los pares", "Cuartil de arriba"):
        assert ("comparación", DIRECTA, medida) not in cifras
    assert cifras["entidad", "Entidad a·Incluida", "Frase de Ficha de entidad"] == (
        "Firmó 40 contratos en 2026, por $40 millones. No hay cinco entidades parecidas para "
        "compararla."
    )


@pytest.mark.parametrize(
    ("cifra", "segunda"),
    [
        # La mitad central va de 0,2 a 0,4: el borde queda en 0,4 + 1,5 × 0,2.
        (0.70, "Está dentro de lo usual entre sus pares."),
        (0.71, "Se aparta de sus pares en la contratación directa: el 71 %, frente al 30 %."),
        (0.0, "Está dentro de lo usual entre sus pares."),
    ],
)
def test_se_aparta_en_su_limite(tmp_path, cifra, segunda):
    cifras = _ficha(
        tmp_path, [_anual("pct_contratos_directa", cifra), *_pares([0.1, 0.2, 0.3, 0.4, 0.5])]
    )
    frase = cifras["entidad", "Entidad a·Incluida", "Frase de Ficha de entidad"]
    assert frase == _dice(f"Firmó 40 contratos en 2026, por $40 millones. {segunda}")


def test_si_todos_los_pares_son_iguales_no_se_aparta(tmp_path):
    """Sin ancho no hay con qué medir la distancia: cualquiera quedaría infinitamente lejos."""
    cifras = _ficha(tmp_path, [_anual("pct_contratos_directa", 0.9), *_pares([0.3] * 5)])
    frase = cifras["entidad", "Entidad a·Incluida", "Frase de Ficha de entidad"]
    assert frase.endswith("Está dentro de lo usual entre sus pares.")


def test_de_dos_que_se_apartan_se_nombra_la_mas_lejana(tmp_path):
    valores = [0.1, 0.2, 0.3, 0.4, 0.5]
    cifras = _ficha(
        tmp_path,
        [
            _anual("pct_contratos_directa", 0.8),  # A 2 anchos del borde.
            *_pares(valores),
            _anual("pct_contratos_con_dias", 0.9),  # A 2,5 anchos.
            *_pares(valores, "pct_contratos_con_dias"),
        ],
    )
    frase = cifras["entidad", "Entidad a·Incluida", "Frase de Ficha de entidad"]
    assert "Se aparta de sus pares en los contratos que se alargaron:" in frase


def test_las_filas_de_la_ficha_son_las_del_modelo():
    """Aquí están escritas aparte: si una cambia en Power BI, esta lista lo dice."""
    del_modelo = filas_escritas(leer_modelo(MODELO).tablas["Comparación"].origen)
    assert [(*fila, EN_LA_FRASE.get(fila.fila)) for fila in FILAS] == [
        (orden, fila, medida, incluida, sin_ella, en_la_frase)
        for orden, fila, medida, incluida, sin_ella, _, en_la_frase in del_modelo
    ]


# --- La ficha de proveedor -----------------------------------------------------------------------


def test_la_ficha_de_proveedor_reparte_su_valor(tmp_path):
    una, otra = (
        {"entidad_key": "a", "proveedor_key": "p"},
        {"entidad_key": "b", "proveedor_key": "p"},
    )
    cifras = _cifras(
        tmp_path,
        fct_contratos=[
            *_contratos(3, "2024-03-10", **una),
            *_contratos(1, "2026-03-10", **otra),
            *_contratos(1, proveedor_key="persona"),
        ],
        dim_proveedor=[
            {"proveedor_key": "p", "proveedor_nombre_publico": "Empresa p", "protegido": False},
            {
                "proveedor_key": "persona",
                "proveedor_nombre_publico": "Persona 1",
                "protegido": True,
            },
        ],
    )
    assert cifras["proveedor", "Empresa p", "Frase de Ficha de proveedor"] == _dice(
        "Tuvo 4 contratos con 2 entidades entre 2024 y 2026, por $4.000.000. El 75 % de ese valor "
        "viene de una sola."
    )
    assert cifras["proveedor", "Persona 1", "Frase de Ficha de proveedor"] == (
        "No tiene ficha: es una persona, un consorcio o un caso con duda."
    )
    assert cifras["proveedor", "Empresa p·Entidad a", "% del valor del proveedor"] == 0.75
    assert cifras["proveedor", "Empresa p·Entidad b", "% del valor del proveedor"] == 0.25


# --- Comparar con lo que dio Power BI ------------------------------------------------------------

UNAS = [
    Cifra("general", "2026", "Contratos firmados", 40_038),
    Cifra("entidad", "Alcaldía de Ejemplo", "Valor", 3_521_000_000_000.0),
    Cifra("general", "2026", "Frase de Resumen", "En 2026, …"),
    Cifra("general", "2026", "Años sin porcentaje", None),
]


def test_comparar_no_dice_nada_si_coinciden():
    """Power BI suma en otro orden, y eso mueve la última cifra. Un vacío es una fila que no "
    "está."""
    leidas = [fila._replace(valor=_apenas_distinto(fila.valor)) for fila in reversed(UNAS[:3])]
    assert comparar(UNAS, leidas) == []


def _apenas_distinto(valor: object) -> object:
    return valor * (1 + 1e-12) if isinstance(valor, float) else valor


@pytest.mark.parametrize(
    ("leidas", "que_dice"),
    [
        ([UNAS[0]._replace(valor=40_039), *UNAS[1:]], "Contratos firmados: no coincide 1 de 1"),
        ([*UNAS[:2], UNAS[2]._replace(valor="En 2025, …")], "Frase de Resumen: no coincide 1 de 1"),
        ([UNAS[0], *UNAS[2:]], "Valor: falta 1 de 1"),
        ([*UNAS, UNAS[1]._replace(clave="Otra de Ejemplo")], "Valor: sobra 1"),
        ([*UNAS[:3], UNAS[3]._replace(valor="Sin 2021")], "Años sin porcentaje: sobra 1"),
    ],
)
def test_comparar_dice_que_no_coincide(leidas, que_dice):
    """Dice la medida y cuántas filas. Nunca una entidad: la salida puede quedar en un registro."""
    (dice,) = comparar(UNAS, leidas)
    assert que_dice in dice
    assert "Ejemplo" not in dice


def test_escribe_las_esperadas_y_las_compara(tmp_path, capsys):
    datos = _release(tmp_path / "export", {"fct_contratos": _contratos(30)})
    salida = tmp_path / "tablero" / "esperadas.csv"
    argumentos = ["--datos", str(datos), "--anio", "2026", "--salida", str(salida)]
    assert tablero.main(argumentos) == 0
    with salida.open(encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    assert list(filas[0]) == ["consulta", "clave", "medida", "valor"]
    assert "Entidad a" not in capsys.readouterr().out

    assert tablero.main([*argumentos, "--leidas", str(salida)]) == 0
    assert "coinciden" in capsys.readouterr().out

    leidas = tmp_path / "leidas.csv"
    leidas.write_text("consulta,clave,medida,valor\ngeneral,x,Valor,3\n", encoding="utf-8")
    assert tablero.main([*argumentos, "--leidas", str(leidas)]) == 1
    assert "Valor: " in capsys.readouterr().err


def test_sin_decir_el_ano_usa_el_ultimo_completo(tmp_path, capsys):
    """Es con el que abre el tablero. El de 2027 apenas empieza."""
    datos = _release(
        tmp_path / "export",
        {
            "fct_contratos": [*_contratos(30), *_contratos(2, "2027-01-04")],
            "ind_entidad_anual": [
                _anual("pct_contratos_directa", 1.0, anio=anio) for anio in (2025, 2026, 2027)
            ],
        },
    )
    salida = tmp_path / "esperadas.csv"
    assert tablero.main(["--datos", str(datos), "--salida", str(salida)]) == 0
    assert "con 2026 en el filtro de año" in capsys.readouterr().out


def test_si_ningun_ano_ha_terminado_hay_que_decir_cual(tmp_path, capsys):
    datos = _release(tmp_path / "export", {"fct_contratos": _contratos(30)})
    salida = tmp_path / "esperadas.csv"
    assert tablero.main(["--datos", str(datos), "--salida", str(salida)]) == 1
    assert "--anio" in capsys.readouterr().err
    assert not salida.exists()


def test_un_archivo_sin_las_columnas_no_se_compara(tmp_path, capsys):
    datos = _release(tmp_path / "export", {"fct_contratos": _contratos(30)})
    leidas = tmp_path / "leidas.csv"
    leidas.write_text("consulta,clave,medida\ngeneral,x,Valor\n", encoding="utf-8")
    argumentos = ["--datos", str(datos), "--anio", "2026", "--salida", str(tmp_path / "e.csv")]
    assert tablero.main([*argumentos, "--leidas", str(leidas)]) == 1
    assert "le falta la columna 'valor'" in capsys.readouterr().err


def test_sin_los_datos_dice_que_falta(tmp_path, capsys):
    assert tablero.main(["--datos", str(tmp_path), "--anio", "2026"]) == 1
    assert "falta fct_contratos.parquet" in capsys.readouterr().err
