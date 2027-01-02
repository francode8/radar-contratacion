"""La hoja para revisar las alertas a mano: qué contratos trae, qué no dice y cómo se cuenta.

Las bases son inventadas y traen solo lo que lee la hoja. Que esas tablas y columnas existan en la
de verdad lo mira ``tests/test_alertas.py``.
"""

import csv
import io
from collections import Counter
from datetime import date
from pathlib import Path

import duckdb
import pytest

from radar import validacion

MINIMA, MENOR = "Mínima cuantía", "Selección Abreviada de Menor Cuantía"
DIRECTA = "Contratación directa"
GRUPOS = {MINIMA: "Competitiva", MENOR: "Competitiva", DIRECTA: "Directa"}
SECOP = "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC."
TABLAS = """
    CREATE TABLE dim_modalidad (modalidad_key VARCHAR, modalidad VARCHAR, grupo_modalidad VARCHAR);
    CREATE TABLE dim_regla (regla VARCHAR, peso INTEGER, vigente BOOLEAN);
    CREATE TABLE fct_contratos (
        id_contrato VARCHAR, url_proceso VARCHAR, modalidad_key VARCHAR, fecha_firma DATE,
        fecha_inicio DATE, fecha_fin DATE, dias_adicionados INTEGER, valor_contrato DECIMAL(18, 2),
        valor_inicial_estimado DECIMAL(18, 2), n_oferentes INTEGER, es_prestacion_servicios BOOLEAN,
        fecha_extraccion DATE
    );
    CREATE TABLE fct_modificaciones (id_contrato VARCHAR, cambio_valor DECIMAL(18, 2));
    CREATE TABLE stg_secop__contratos (id_contrato VARCHAR, justificacion_modalidad VARCHAR);
    CREATE TABLE int_contratos__firmados (
        id_contrato VARCHAR, id_del_proceso VARCHAR, protegido BOOLEAN,
        valor_de_pago_adelantado DECIMAL(18, 2)
    );
    CREATE TABLE ind_proceso (
        id_del_proceso VARCHAR, fecha_publicacion DATE, fecha_cierre_ofertas DATE
    );
    CREATE TABLE int_contratos__prioridad (
        id_contrato VARCHAR, prioridad VARCHAR, reglas_aplicables INTEGER, reglas_evaluadas INTEGER
    );
    CREATE TABLE int_reglas__evaluacion (id_contrato VARCHAR, regla VARCHAR, activa BOOLEAN);
"""
REGLAS = tuple(f"R{numero:02d}" for numero in range(1, 11))

# Reglas, modalidad, ¿servicios?, y de qué año es cada una. La mitad larga es de 2025, y de R09 hay
# tres: no alcanza para las cuatro rondas. R10 no suma puntaje, y por eso no se comprueba.
ALTAS = [
    (("R03", "R04"), MINIMA, False, [2017, 2018, 2019, 2020, 2025]),
    (("R01", "R09"), MENOR, True, [2021, 2025, 2025]),
    (("R02", "R06"), DIRECTA, False, [2022, 2023, 2025, 2025, 2025, 2025]),
    (("R05", "R07"), DIRECTA, False, [2018, 2024, 2025, 2025, 2025, 2025]),
    (("R03", "R08"), MENOR, False, [2019, 2020, 2025, 2025, 2025, 2025]),
    (("R01", "R03"), MINIMA, True, [*range(2017, 2027)] * 5 + [2025] * 60),
    (("R02", "R03", "R10"), MENOR, True, [2026] * 5 + [2025] * 40),
]


def _contrato(numero: int, prioridad: str, *reglas: str, **cambios) -> dict:
    """Uno de mínima cuantía por diez millones, del 5 de marzo al 2 de septiembre, sin cambios."""
    return {
        "id": f"CO1.PCCNTR.{1_000_000 + numero}",
        "url": f"{SECOP}{numero}&isFromPublicArea=True",
        "prioridad": prioridad,
        "reglas": reglas,
        "modalidad": MINIMA,
        "servicios": True,
        "anio": 2025,
        "inicio": date(2025, 3, 5),
        "fin": date(2025, 9, 2),
        "dias": 0,
        "valor": 10_000_000,
        "inicial": 10_000_000,
        "cambios": (),
        "oferentes": 3,
        "publicacion": date(2025, 2, 10),
        "cierre": date(2025, 2, 13),
        "causal": "Presupuesto inferior al 10% de la menor cuantía",
        "pago": 0,
        "protegido": False,
        "sin_evaluar": 0,
        **cambios,
    }


def _poblacion() -> list[dict]:
    """Las de ``ALTAS`` y, por cada una, dos sin alertas parecidas y seis que no pueden entrar."""
    contratos, numero = [], 0

    def agregar(prioridad: str, *reglas: str, **cambios) -> None:
        nonlocal numero
        numero += 1
        contratos.append(_contrato(numero, prioridad, *reglas, **cambios))

    for reglas, modalidad, servicios, anios in ALTAS:
        for anio in anios:
            igual = {"modalidad": modalidad, "servicios": servicios, "anio": anio}
            agregar("Alta", *reglas, **igual)
            for _ in range(2):
                agregar("Sin alerta", **igual)
            # Con esta página no se sabe cuál de los contratos del proceso es.
            agregar("Alta", *reglas, **igual, url="una página para todos")
            agregar("Sin alerta", **igual, url="una página para todos")
            agregar("Sin alerta", **igual, sin_evaluar=1)
            agregar("Sin alerta", "R10", **igual)
            agregar("Media", "R01", **igual)
            agregar("Baja", "R03", **igual)
    return contratos


def _base(archivo: Path, contratos: list[dict]) -> Path:
    por_tabla: dict[str, list[tuple]] = {
        "dim_modalidad": [(nombre, nombre, grupo) for nombre, grupo in GRUPOS.items()],
        "dim_regla": [(regla, 0 if regla == "R10" else 2, True) for regla in REGLAS],
    }
    for c in contratos:
        proceso = c["id"].replace("PCCNTR", "REQ")
        filas = {
            "fct_contratos": (
                *(c["id"], c["url"], c["modalidad"], date(c["anio"], 3, 4), c["inicio"], c["fin"]),
                *(c["dias"], c["valor"], c["inicial"], c["oferentes"], c["servicios"]),
                date(2026, 12, 22),
            ),
            "stg_secop__contratos": (c["id"], c["causal"]),
            "int_contratos__firmados": (c["id"], proceso, c["protegido"], c["pago"]),
            "ind_proceso": (proceso, c["publicacion"], c["cierre"]),
            "int_contratos__prioridad": (c["id"], c["prioridad"], 8, 8 - c["sin_evaluar"]),
        }
        for tabla, fila in filas.items():
            por_tabla.setdefault(tabla, []).append(fila)
        por_tabla.setdefault("int_reglas__evaluacion", []).extend(
            (c["id"], regla, regla in c["reglas"]) for regla in REGLAS
        )
        for cambio in c["cambios"]:
            por_tabla.setdefault("fct_modificaciones", []).append((c["id"], cambio))
    with duckdb.connect(str(archivo)) as con:
        con.execute(TABLAS)
        for tabla, filas in por_tabla.items():
            # Una lista por columna: de a una fila, DuckDB tarda veinte veces más.
            columnas = [list(columna) for columna in zip(*filas, strict=True)]
            unidas = ", ".join("unnest(?)" for _ in columnas)
            con.execute(f"INSERT INTO {tabla} SELECT {unidas}", columnas)
    return archivo


@pytest.fixture(scope="module")
def base(tmp_path_factory) -> Path:
    return _base(tmp_path_factory.mktemp("validacion") / "radar.duckdb", _poblacion())


@pytest.fixture(scope="module")
def casos(base) -> list[validacion.Caso]:
    return validacion.elegir(base)


def _rondas(casos: list[validacion.Caso]) -> list[list[validacion.Caso]]:
    return [casos[desde : desde + 20] for desde in range(0, 80, 20)]


def _altas(casos: list[validacion.Caso]) -> list[validacion.Caso]:
    return [caso for caso in casos if caso.alta]


# --- Qué contratos se escogen ---


def test_la_misma_semilla_da_la_misma_hoja(casos, tmp_path):
    """Aunque la base traiga las filas en otro orden. Con otra semilla son otros contratos."""
    al_reves = _base(tmp_path / "radar.duckdb", _poblacion()[::-1])
    assert validacion.elegir(al_reves) == casos
    otros = validacion.elegir(al_reves, "otra semilla")
    assert {caso.contrato for caso in otros} != {caso.contrato for caso in casos}


def test_no_entra_un_contrato_que_no_sirve(casos):
    """Ni el que comparte la página de su proceso, ni un «sin alerta» al que le faltó una regla o
    que se firmó un sábado, ni los de prioridad Media o Baja. En la base son la mayoría."""
    sirven = {
        c["id"]
        for c in _poblacion()
        if c["url"].startswith(SECOP)
        and (c["prioridad"] == "Alta" or (c["prioridad"] == "Sin alerta" and not c["reglas"]))
        and not c["sin_evaluar"]
    }
    assert {caso.contrato for caso in casos} <= sirven
    assert len({caso.contrato for caso in casos}) == 80


def test_cada_ronda_trae_diez_y_diez(casos):
    assert [len(_altas(ronda)) for ronda in _rondas(casos)] == [10, 10, 10, 10]


def test_cada_regla_tiene_cuatro_altas_o_todas(casos):
    """Una en cada ronda: quien pare antes de terminar ya vio todas las reglas. De R09 hay tres."""
    en_cada_ronda = [
        {regla for caso in _altas(ronda) for regla in caso.reglas} for ronda in _rondas(casos)
    ]
    con_ella = Counter(regla for ronda in en_cada_ronda for regla in ronda)
    assert con_ella == {f"R{numero:02d}": 3 if numero == 9 else 4 for numero in range(1, 10)}


def test_las_demas_altas_se_reparten_por_anios(casos):
    """De 2025 son 120 de las 181 que sirven: al azar serían unas 27 de las 40."""
    por_anio = Counter(caso.anio for caso in _altas(casos))
    assert set(por_anio) == set(range(2017, 2027))
    assert max(por_anio.values()) <= 8


def test_cada_control_se_parece_a_su_alta(casos):
    """Si las Altas fueran de una modalidad y los demás de otra, se distinguirían a simple vista."""
    for ronda in _rondas(casos):
        altas = Counter((c.modalidad, c.servicios, c.anio) for c in ronda if c.alta)
        controles = Counter((c.modalidad, c.servicios, c.anio) for c in ronda if not c.alta)
        assert controles == altas


@pytest.mark.parametrize(
    ("hay", "va"),
    [
        # El año más cercano, hacia cualquier lado.
        ([(DIRECTA, False, 2014), (DIRECTA, False, 2019), (DIRECTA, False, 2025)], 1),
        # Que los dos sean de servicios, o ninguno, pesa más que el año.
        ([(DIRECTA, False, 2025), (DIRECTA, True, 2017)], 0),
        # Y la modalidad, más que las dos cosas.
        ([(MINIMA, False, 2017), (DIRECTA, True, 2025)], 1),
    ],
)
def test_si_no_hay_uno_igual_va_el_mas_parecido(tmp_path, hay, va):
    distinta = {"modalidad": DIRECTA, "servicios": False, "anio": 2017}
    altas = [_contrato(n, "Alta", "R01", "R03") for n in range(1, 40)]
    altas.append(_contrato(40, "Alta", "R05", "R07", **distinta))
    controles = [_contrato(n, "Sin alerta") for n in range(41, 80)]
    parecidos = [
        _contrato(n, "Sin alerta", modalidad=modalidad, servicios=servicios, anio=anio)
        for n, (modalidad, servicios, anio) in enumerate(hay, start=80)
    ]
    casos = validacion.elegir(_base(tmp_path / "radar.duckdb", [*altas, *controles, *parecidos]))
    iguales = {c["id"] for c in controles}
    (otro,) = {c.contrato for c in casos if not c.alta} - iguales
    assert otro == parecidos[va]["id"]


@pytest.mark.parametrize(
    ("altas", "controles", "dice"),
    [(39, 40, "39 contratos en prioridad Alta"), (40, 39, "39 contratos sin alertas")],
)
def test_sin_contratos_suficientes_lo_dice(tmp_path, altas, controles, dice):
    contratos = [_contrato(n, "Alta", "R01", "R03") for n in range(altas)]
    contratos += [_contrato(100 + n, "Sin alerta") for n in range(controles)]
    base = _base(tmp_path / "radar.duckdb", contratos)
    with pytest.raises(validacion.HojaError, match=dice):
        validacion.elegir(base)


# --- Lo que dice la hoja ---

COLUMNAS = [
    *("ronda", "numero", "contrato", "enlace", "datos_del", "valor", "plazo", "oferentes"),
    *("fechas", "modalidad", "pago", "no_coincide", "no_se_ve", "explicacion"),
]
# Cada uno cambia lo que quiere mostrar. Van con otras Altas hasta completar 40, y así entran todos.
A_MANO = {
    1: {},
    2: {"valor": 15_000_000, "cambios": (5_000_000,), "dias": 90, "fin": date(2025, 12, 1)},
    # Subió y bajó: el aumento, que es lo que mira R01, no se ve en la diferencia.
    3: {"valor": 12_000_000, "cambios": (5_000_000, -3_000_000)},
    4: {"cambios": (5_000_000, -5_000_000), "dias": -30, "fin": date(2025, 8, 3)},
    5: {"valor": 15_000_000.5, "inicial": None, "cambios": (None,), "dias": None},
    6: {"oferentes": 1, "pago": 4_000_000, "cierre": None},
    7: {"modalidad": DIRECTA, "causal": "Contratos de arrendamiento", "oferentes": 2},
    8: {"valor": None, "inicio": None, "oferentes": None, "pago": None, "causal": None},
    9: {"fin": None, "publicacion": None, "cierre": None},
}


def _leer(archivo: Path) -> list[dict[str, str]]:
    with archivo.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


@pytest.fixture(scope="module")
def a_mano(tmp_path_factory) -> dict[int, dict[str, str]]:
    """La fila de cada contrato de ``A_MANO``."""
    carpeta = tmp_path_factory.mktemp("a_mano")
    contratos = [_contrato(n, "Alta", "R01", "R03", **A_MANO.get(n, {})) for n in range(1, 41)]
    contratos += [_contrato(n, "Sin alerta") for n in range(41, 81)]
    validacion.escribir(validacion.elegir(_base(carpeta / "radar.duckdb", contratos)), carpeta)
    numeros = {c["id"]: numero for numero, c in enumerate(contratos, start=1)}
    return {numeros[fila["contrato"]]: fila for fila in _leer(carpeta / "hoja.csv")}


def _dicen(a_mano: dict[int, dict[str, str]], columna: str, *numeros: int) -> list[str]:
    return [a_mano[numero][columna] for numero in numeros]


def test_la_hoja_dice_cuanto_vale_y_cuanto_valia(a_mano):
    assert _dicen(a_mano, "valor", 1, 2, 3, 4, 5, 8) == [
        "$10.000.000, igual que al firmarse",
        "$15.000.000; al firmarse, $10.000.000",
        "$12.000.000; al firmarse, $10.000.000; aumentos por $5.000.000",
        "$10.000.000, igual que al firmarse; aumentos por $5.000.000",
        "$15.000.000; al firmarse, sin dato",
        "sin dato",
    ]


def test_la_hoja_dice_cuando_termina_y_cuando_terminaba(a_mano):
    assert _dicen(a_mano, "plazo", 1, 2, 4, 5, 8, 9) == [
        "del 05/03/2025 al 02/09/2025; días adicionados: 0",
        "del 05/03/2025 al 01/12/2025; días adicionados: 90 (terminaba el 02/09/2025)",
        "del 05/03/2025 al 03/08/2025; días adicionados: -30 (terminaba el 02/09/2025)",
        "del 05/03/2025 al 02/09/2025; días adicionados: sin dato",
        "sin dato",
        "sin dato",
    ]


def test_la_hoja_dice_como_se_contrato(a_mano):
    """En la contratación directa no hay ofertas ni un plazo para presentarlas."""
    assert _dicen(a_mano, "oferentes", 1, 6, 7, 8) == ["3", "1", "no aplica", "sin dato"]
    assert _dicen(a_mano, "fechas", 1, 6, 7, 9) == [
        "publicado el 10/02/2025; cierre el 13/02/2025",
        "publicado el 10/02/2025; cierre, sin dato",
        "no aplica",
        "sin dato",
    ]
    assert _dicen(a_mano, "modalidad", 1, 7, 8) == [
        "Mínima cuantía: Presupuesto inferior al 10% de la menor cuantía",
        "Contratación directa: Contratos de arrendamiento",
        "Mínima cuantía",
    ]
    assert _dicen(a_mano, "pago", 1, 6, 8) == ["no tiene", "$4.000.000", "sin dato"]


def test_la_hoja_trae_el_enlace_y_de_que_dia_son_los_datos(a_mano):
    fila = a_mano[1]
    assert fila["contrato"] == "CO1.PCCNTR.1000001"
    assert fila["enlace"] == f"{SECOP}1&isFromPublicArea=True"
    assert fila["datos_del"] == "22/12/2026"


def test_la_hoja_no_dice_cual_es_cual(casos, tmp_path):
    validacion.escribir(casos, tmp_path)
    filas = _leer(tmp_path / "hoja.csv")
    assert list(filas[0]) == COLUMNAS
    assert [(fila["ronda"], fila["numero"]) for fila in filas] == [
        (str((numero - 1) // 20 + 1), str(numero)) for numero in range(1, 81)
    ]
    assert {fila[casilla] for fila in filas for casilla in COLUMNAS[-3:]} == {""}
    texto = (tmp_path / "hoja.csv").read_text(encoding="utf-8-sig")
    assert not [palabra for palabra in ("R0", "Alta", "lerta", "rioridad") if palabra in texto]
    # Tampoco lo dice el orden: van mezclados, y distinto en cada ronda.
    orden = {tuple(caso.alta for caso in ronda) for ronda in _rondas(casos)}
    assert len(orden) == 4
    assert all(0 < sum(ronda[:10]) < 10 for ronda in orden)


def test_la_clave_dice_cual_es_cual(casos, tmp_path):
    validacion.escribir(casos, tmp_path)
    claves = _leer(tmp_path / "clave.csv")
    assert [fila["contrato"] for fila in claves] == [caso.contrato for caso in casos]
    assert [(fila["prioridad"], fila["reglas"]) for fila in claves] == [
        ("Alta" if caso.alta else "Sin alerta", " ".join(caso.reglas)) for caso in casos
    ]


# --- Las respuestas ---


def _caso(numero: int, *reglas: str, protegido: bool = False, **datos: str) -> validacion.Caso:
    """Un contrato de la hoja. Los de R05 y R06 son de contratación directa: no tienen ofertas."""
    directa = not {"R05", "R06"}.isdisjoint(reglas)
    ofertas = "no aplica" if directa else "dato"
    return validacion.Caso(
        contrato=f"CO1.PCCNTR.{numero}",
        enlace=f"{SECOP}{numero}",
        alta=bool(reglas),
        reglas=reglas,
        protegido=protegido,
        modalidad=DIRECTA if directa else MINIMA,
        servicios=True,
        anio=2025,
        datos_del="22/12/2026",
        datos={
            **dict.fromkeys(("valor", "plazo", "modalidad", "pago"), "dato"),
            **{"oferentes": ofertas, "fechas": ofertas},
            **datos,
        },
    )


def _llenar(
    carpeta: Path,
    respuestas: dict[int, dict[str, str]],
    separador: str = ";",
    codificacion: str = "utf-8-sig",
    fin: str = "\r\n",
    al_final: str = "",
) -> None:
    """Llena la hoja como lo haría una persona. Lo que no se diga queda en «nada»."""
    filas = _leer(carpeta / "hoja.csv")
    for fila in filas:
        if int(fila["numero"]) in respuestas:
            fila |= {"no_coincide": "nada", **respuestas[int(fila["numero"])]}
    texto = io.StringIO()
    escritor = csv.DictWriter(texto, COLUMNAS, delimiter=separador, lineterminator=fin)
    escritor.writeheader()
    escritor.writerows(filas)
    (carpeta / "hoja.csv").write_bytes((texto.getvalue() + al_final).encode(codificacion))


def test_los_resultados_a_mano(tmp_path):
    """Una ronda completa, con la cuenta hecha a mano."""
    casos = [
        _caso(1, "R01", "R03"),
        _caso(2, "R01", "R03"),
        _caso(3, "R02", "R03"),
        _caso(4, "R02", "R03", protegido=True),
        _caso(5, "R05", "R07"),
        _caso(6, "R06", "R07"),
        _caso(7, "R06", "R08", protegido=True),
        _caso(8, "R01", "R04", protegido=True),
        _caso(9, "R05", "R09"),
        _caso(10, "R03", "R08"),
        # Lo que falta en los datos no se compara.
        _caso(11, plazo="sin dato"),
        *(_caso(numero, protegido=True) for numero in range(12, 21)),
    ]
    respuestas = {numero: {} for numero in range(1, 21)} | {
        2: {"no_coincide": "valor"},
        # Sin el plazo no se puede comprobar R02, y R03 sí.
        3: {"no_se_ve": "plazo", "explicacion": "Lluvias"},
        # Un dato que sus reglas no usan no cambia lo que dicen.
        4: {"no_coincide": "pago"},
        # No aplica, y por eso no cuenta que no se vea. Si SECOP II dice otra cosa, sí cuenta.
        5: {"no_se_ve": "oferentes", "explicacion": "Era el único dueño del local"},
        6: {"no_coincide": "fechas"},
        7: {"no_se_ve": "valor"},
        8: {"no_coincide": "fechas"},
        9: {"no_coincide": "modalidad"},
        10: {"no_se_ve": "modalidad, pago"},
        19: {"no_coincide": "oferentes"},
        20: {"no_se_ve": "valor", "explicacion": "Un contrato sin alertas también puede traerla"},
    }
    validacion.escribir(casos, tmp_path)
    _llenar(tmp_path, respuestas)
    assert (
        validacion.resumir(tmp_path)
        == """\
Revisados: 20 de 20 contratos. Rondas completas: 1 de 1.

### Los datos

| Dato | Comparados | Iguales en SECOP II | No se ven |
|---|---:|---:|---:|
| `valor` | 18 | 17 | 2 |
| `plazo` | 18 | 18 | 1 |
| `oferentes` | 16 | 15 | 0 |
| `fechas` | 17 | 15 | 0 |
| `modalidad` | 19 | 18 | 1 |
| `pago` | 19 | 18 | 1 |

### Cada regla

| Regla | Altas | Se pueden comprobar | Con los mismos datos |
|---|---:|---:|---:|
| R01 | 3 | 3 | 2 |
| R02 | 2 | 1 | 1 |
| R03 | 5 | 5 | 5 |
| R04 | 1 | 1 | 0 |
| R05 | 2 | 2 | 1 |
| R06 | 2 | — | — |
| R07 | 2 | 2 | 2 |
| R08 | 2 | 1 | 1 |
| R09 | 1 | 1 | 1 |

### Las Altas

| Cómo salen | Altas | Se pueden comprobar | Con los mismos datos | Con una explicación a la vista |
|---|---:|---:|---:|---:|
| Una por una | 7 | 6 | 4 | 2 |
| Solo en cifras | 3 | 2 | 1 | 0 |
| Todas | 10 | 8 | 5 | 2 |

Criterio: 9 de cada 10 Altas que se puedan comprobar. Van 5 de 8: no se cumple.

Sin alertas se revisaron 10, y en 9 es igual todo lo que se ve."""
    )


def _una_ronda(carpeta: Path, *reglas: str) -> None:
    """Diez Altas, de R01 y R03 si no se dice otra cosa, y diez contratos sin alertas."""
    altas = [_caso(numero, *(reglas or ("R01", "R03"))) for numero in range(1, 11)]
    validacion.escribir([*altas, *(_caso(numero) for numero in range(11, 21))], carpeta)


@pytest.mark.parametrize(
    ("dato", "la_usan"),
    [
        ("valor", {"R01", "R05", "R07", "R08", "R09"}),
        ("plazo", {"R02"}),
        ("oferentes", {"R03"}),
        ("fechas", {"R04"}),
        ("modalidad", {"R04", "R05"}),
        ("pago", {"R09"}),
    ],
)
def test_cada_regla_se_comprueba_con_sus_datos(tmp_path, dato, la_usan):
    """Una Alta de cada regla, todas con el mismo dato distinto: solo falla la que lo usa."""
    altas = [_caso(numero, f"R{numero:02d}") for numero in range(1, 10)]
    validacion.escribir([*altas, *(_caso(numero) for numero in range(10, 21))], tmp_path)
    _llenar(tmp_path, {numero: {"no_coincide": dato} for numero in range(1, 21)})
    resumen = validacion.resumir(tmp_path)
    falla = {
        f"R{numero:02d}" for numero in range(1, 10) if f"| R{numero:02d} | 1 | 1 | 0 |" in resumen
    }
    assert falla == la_usan


def test_lo_que_no_se_ve_en_un_expediente_no_se_comprueba(tmp_path):
    """R06 compara varios contratos. Una alerta solo suya no puede contar como confirmada."""
    _una_ronda(tmp_path, "R06")
    _llenar(tmp_path, {numero: {} for numero in range(1, 21)})
    resumen = validacion.resumir(tmp_path)
    assert "| R06 | 10 | — | — |" in resumen
    assert "No se pudo comprobar ninguna." in resumen


@pytest.mark.parametrize(
    ("distintas", "sin_ver", "dice"),
    [
        (0, 0, "Van 10 de 10: se cumple."),
        (1, 0, "Van 9 de 10: se cumple."),
        (2, 0, "Van 8 de 10: no se cumple."),
        # 8 de 9 es el 88,9 %.
        (1, 1, "Van 8 de 9: no se cumple."),
        (0, 10, "No se pudo comprobar ninguna."),
    ],
)
def test_el_criterio_en_su_limite(tmp_path, distintas, sin_ver, dice):
    _una_ronda(tmp_path)
    respuestas = {numero: {} for numero in range(1, 21)}
    respuestas |= {numero: {"no_coincide": "valor"} for numero in range(1, 1 + distintas)}
    respuestas |= {numero: {"no_se_ve": "valor"} for numero in range(11 - sin_ver, 11)}
    _llenar(tmp_path, respuestas)
    assert dice in validacion.resumir(tmp_path)


def test_solo_da_resultados_de_rondas_completas(tmp_path):
    """Lo de una ronda a medias no cuenta: ver cómo va cambiaría lo que falta."""
    altas = [_caso(numero, "R01", "R03") for numero in (*range(1, 11), *range(21, 31))]
    otros = [_caso(numero) for numero in (*range(11, 21), *range(31, 41))]
    casos = sorted([*altas, *otros], key=lambda caso: int(caso.contrato.rpartition(".")[2]))
    validacion.escribir(casos, tmp_path)
    assert validacion.resumir(tmp_path).startswith(
        "Revisados: 0 de 40 contratos. Rondas completas: 0 de 2."
    )
    # La explicación sola no cuenta: falta decir si los datos coinciden.
    _llenar(tmp_path, {n: {} for n in range(1, 18)} | {19: {"no_coincide": "", "explicacion": "x"}})
    assert validacion.resumir(tmp_path) == (
        "Revisados: 17 de 40 contratos. Rondas completas: 0 de 2.\n"
        "Para los resultados de la ronda 1 faltan 3: 18, 19, 20."
    )
    _llenar(tmp_path, {n: {} for n in range(1, 21)} | {21: {"no_coincide": "valor"}})
    resumen = validacion.resumir(tmp_path)
    assert resumen.startswith(
        "Revisados: 21 de 40 contratos. Rondas completas: 1 de 2.\n"
        "Para los resultados de la ronda 2 faltan 19: 22, 23, 24,"
    )
    assert "Van 10 de 10: se cumple." in resumen


@pytest.mark.parametrize(
    "formato",
    [
        {"separador": ";"},
        {"separador": ","},
        {"separador": ",", "codificacion": "utf-8"},
        # «CSV (Macintosh)»: otra codificación, y otro fin de línea.
        {"separador": ";", "codificacion": "mac_roman", "fin": "\r"},
        {"separador": ";", "codificacion": "cp1252"},
        # Excel guarda también las filas vacías que alguien tocó.
        {"separador": ";", "al_final": ";" * 13 + "\r\n"},
    ],
)
def test_lee_la_hoja_como_la_guarda_excel(tmp_path, formato):
    _una_ronda(tmp_path)
    respuestas = {
        numero: {"explicacion": "Amplió el plazo,\nsegún el acta; ñ"} for numero in range(1, 21)
    }
    _llenar(tmp_path, respuestas | {3: {"no_coincide": "valor"}}, **formato)
    resumen = validacion.resumir(tmp_path)
    assert resumen.startswith("Revisados: 20 de 20 contratos.")
    assert "| Todas | 10 | 10 | 9 | 9 |" in resumen


@pytest.mark.parametrize(
    "escrito", ["valor, plazo", "Valor y plazo", "valor;plazo", " PLAZO valor."]
)
def test_acepta_las_palabras_como_las_escribe_una_persona(tmp_path, escrito):
    _una_ronda(tmp_path)
    _llenar(
        tmp_path,
        {n: {"no_coincide": " Nada."} for n in range(1, 21)} | {1: {"no_coincide": escrito}},
    )
    resumen = validacion.resumir(tmp_path)
    assert "| `valor` | 20 | 19 | 0 |" in resumen
    assert "| `plazo` | 20 | 19 | 0 |" in resumen
    assert "| `pago` | 20 | 20 | 0 |" in resumen


@pytest.mark.parametrize(
    ("respuesta", "dice"),
    [
        ({"no_coincide": "valor, pazo"}, "n.º 12.*no_coincide.*«pazo».*valor, plazo, oferentes"),
        ({"no_se_ve": "nada"}, "n.º 12.*no_se_ve.*«nada».*valor, plazo, oferentes"),
        ({"no_coincide": "nada, valor"}, "n.º 12.*«nada».*sola"),
        ({"no_coincide": "valor", "no_se_ve": "pago, valor"}, "n.º 12.*«valor».*las dos"),
    ],
)
def test_una_palabra_que_no_existe_dice_en_que_fila(tmp_path, respuesta, dice):
    """Y se dice de una vez, aunque la ronda no esté completa."""
    _una_ronda(tmp_path)
    _llenar(tmp_path, {12: respuesta})
    with pytest.raises(validacion.HojaError, match=dice):
        validacion.resumir(tmp_path)


def test_una_hoja_danada_lo_dice(tmp_path):
    _una_ronda(tmp_path)
    _llenar(tmp_path, {12: {}})
    hoja = tmp_path / "hoja.csv"
    buena = hoja.read_text(encoding="utf-8-sig")
    fila = next(linea for linea in buena.splitlines() if linea.startswith("1;12;"))
    for danada, dice in (
        (buena.replace("no_se_ve", "nose"), "le falta la columna no_se_ve"),
        (buena.replace("CO1.PCCNTR.12;", "CO1.PCCNTR.99;"), "n.º 12.*no es de esta hoja"),
        (buena + fila, "n.º 12.*dos veces"),
    ):
        hoja.write_text(danada, encoding="utf-8")
        with pytest.raises(validacion.HojaError, match=dice):
            validacion.resumir(tmp_path)


def test_una_fila_borrada_se_echa_de_menos(tmp_path):
    _una_ronda(tmp_path)
    _llenar(tmp_path, {numero: {} for numero in range(1, 21)})
    hoja = tmp_path / "hoja.csv"
    lineas = hoja.read_text(encoding="utf-8-sig").splitlines()
    quedan = [linea for linea in lineas if not linea.startswith("1;7;")]
    hoja.write_text("\n".join(quedan), encoding="utf-8")
    assert "Para los resultados de la ronda 1 falta 1: 7." in validacion.resumir(tmp_path)


def test_el_resumen_solo_trae_conteos(casos, tmp_path):
    validacion.escribir(casos, tmp_path)
    explicacion = {"explicacion": "La empresa Ficticia S.A.S. pidió más plazo"}
    _llenar(tmp_path, {numero: explicacion for numero in range(1, 81)})
    resumen = validacion.resumir(tmp_path)
    assert resumen.startswith("Revisados: 80 de 80 contratos. Rondas completas: 4 de 4.")
    assert not [texto for texto in ("CO1.", "http", "Ficticia", "2025") if texto in resumen]


# --- make validacion ---


@pytest.mark.parametrize("queda", ["hoja.csv", "clave.csv"])
def test_una_hoja_empezada_no_se_pisa(casos, tmp_path, queda):
    (tmp_path / queda).write_text("lo que ya estaba", encoding="utf-8")
    with pytest.raises(validacion.HojaError, match=queda):
        validacion.escribir(casos, tmp_path)
    assert {archivo.name: archivo.read_text() for archivo in tmp_path.iterdir()} == {
        queda: "lo que ya estaba"
    }


def test_make_validacion_escribe_una_vez_y_despues_cuenta(base, tmp_path, capsys):
    carpeta = tmp_path / "validacion"
    argumentos = ["--base", str(base), "--carpeta", str(carpeta)]
    assert validacion.main(argumentos) == 0
    instrucciones = capsys.readouterr().out
    assert "80 contratos" in instrucciones
    assert all(casilla in instrucciones for casilla in ("no_coincide", "no_se_ve", "explicacion"))
    _llenar(carpeta, {numero: {} for numero in range(1, 8)})
    empezada = (carpeta / "hoja.csv").read_bytes()
    # Ya no hace falta la base.
    assert validacion.main(["--base", str(tmp_path / "ninguna"), "--carpeta", str(carpeta)]) == 0
    assert capsys.readouterr().out.startswith("Revisados: 7 de 80 contratos.")
    assert (carpeta / "hoja.csv").read_bytes() == empezada


def test_make_validacion_dice_que_hacer_si_falla(base, tmp_path, capsys):
    vacia = tmp_path / "vacia.duckdb"
    duckdb.connect(str(vacia)).close()
    for otra in (tmp_path / "ninguna.duckdb", vacia):
        assert validacion.main(["--base", str(otra), "--carpeta", str(tmp_path / "nueva")]) == 1
        assert "make build" in capsys.readouterr().err
    assert not (tmp_path / "nueva").exists()
    (tmp_path / "clave.csv").write_text("sola", encoding="utf-8")
    assert validacion.main(["--base", str(base), "--carpeta", str(tmp_path)]) == 1
    assert "clave.csv" in capsys.readouterr().err
