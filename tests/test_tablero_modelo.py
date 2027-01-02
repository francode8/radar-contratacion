"""El modelo del tablero, mirado sin Power BI.

Aquí se revisa lo que está escrito: que estén las tablas que se publican, con las relaciones de la
guía, y que ninguna fórmula use algo que no existe. Si cada fórmula da la cifra que debe se sabe
con Power BI abierto.
"""

import csv
import re
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
import sidemantic_dax as dax
import yaml

from proyecto_pbip import (
    Columna,
    Modelo,
    Tabla,
    filas_escritas,
    formulas,
    leer_modelo,
    lo_que_hay,
)
from radar.export.parquet import EXPORTABLES, FORMAS

RAIZ = Path(__file__).resolve().parents[1]
POWERBI = RAIZ / "powerbi"
MODELOS = RAIZ / "transform" / "models"
SEEDS = RAIZ / "transform" / "seeds"

# Todas menos el mart mensual: la estrella ya trae lo mismo, contrato por contrato.
DEL_RELEASE = [e for e in EXPORTABLES if e.tabla != "mart_contratos_mensual"]
SUELTAS = {"Periodo", "Servicios", "Mayores", "Tipos", "Comparación", "Corrida", "Medidas"}
TIPOS = {
    "VARCHAR": "string",
    "INTEGER": "int64",
    "BIGINT": "int64",
    "DECIMAL(18,2)": "double",
    "DECIMAL(5,2)": "double",
    "DOUBLE": "double",
    "BOOLEAN": "boolean",
    "DATE": "dateTime",
}


@pytest.fixture(scope="module")
def modelo() -> Modelo:
    return leer_modelo(POWERBI / "Radar.SemanticModel")


def _columnas(modelo: Modelo) -> Iterator[tuple[Tabla, Columna]]:
    for tabla in modelo.tablas.values():
        for columna in tabla.columnas.values():
            yield tabla, columna


# --- Lo que sale del release ---


def test_las_tablas_son_las_que_se_publican(modelo):
    assert modelo.tablas.keys() == {e.tabla for e in DEL_RELEASE} | SUELTAS
    for exportable in DEL_RELEASE:
        tabla = modelo.tablas[exportable.tabla]
        leidas = {c.origen: (c.nombre, c.tipo) for c in tabla.columnas.values() if c.origen}
        publicadas = {nombre: (nombre, TIPOS[tipo]) for nombre, tipo in exportable.columnas}
        agregadas = {"orden_prioridad": ("orden_prioridad", "int64")}
        if exportable.tabla == "fct_contratos":
            publicadas |= agregadas
        assert leidas == publicadas, exportable.tabla


def test_las_relaciones_son_las_de_la_guia(modelo):
    """La sección 5 de la guía dice cuáles van activas. Las de la 6 y la 7 van todas."""
    guia = (POWERBI / "README.md").read_text(encoding="utf-8")
    extremo = r"`(\w+\[\w+\])`"
    filas = re.findall(rf"^\| {extremo} \| {extremo} \|(?: (Sí|No) \|)?$", guia, re.MULTILINE)
    esperadas = {(desde, hacia): activa != "No" for desde, hacia, activa in filas}
    assert (len(filas), list(esperadas.values()).count(False)) == (16, 3)
    assert {(r.desde, r.hacia): r.activa for r in modelo.relaciones} == esperadas
    assert len(modelo.relaciones) == 16
    assert all(r.varios_a_uno and r.en_una_direccion for r in modelo.relaciones)


def test_dim_fecha_es_la_tabla_de_fechas(modelo):
    """Power BI la pide sin nulos ni días faltantes, y las filas -1 y -2 no son un día."""
    fechas = modelo.tablas["dim_fecha"]
    assert fechas.de_fechas
    assert [c.nombre for c in fechas.columnas.values() if c.unica] == ["fecha"]
    assert fechas.origen == 'Table.SelectRows(LeerTabla("dim_fecha"), each [fecha_key] > 0)'


def test_todas_las_consultas_leen_la_misma_etiqueta(modelo):
    """Si cada una buscara el último release, uno que saliera a mitad de la actualización dejaría
    unas tablas de una semana y otras de la siguiente."""
    for exportable in DEL_RELEASE:
        origen = modelo.tablas[exportable.tabla].origen
        assert re.findall(r'LeerTabla\("(\w+)"\)', origen) == [exportable.tabla]
    consultas = modelo.expresiones | {t.nombre: t.origen for t in modelo.tablas.values()}
    que_abren = [n for n, c in consultas.items() if "Web.Contents" in c or "File.Contents" in c]
    assert que_abren == ["LeerTabla"]
    assert '/releases/download/" & Etiqueta & "/"' in modelo.expresiones["LeerTabla"]
    assert [nombre for nombre, consulta in consultas.items() if "latest" in consulta] == []


def test_el_repo_no_trae_rutas_ni_correos(modelo):
    """Quien prueba el tablero con una carpeta suya no la puede dejar guardada."""
    assert modelo.expresiones["Origen"].startswith('"release" meta [')
    assert re.match(r'"datos-\d{4}-\d{2}-\d{2}" meta \[', modelo.expresiones["Etiqueta"])
    en_git = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "powerbi"]
    salida = subprocess.run(en_git, cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    archivos = salida.rstrip("\0").split("\0")
    # «C:\Users\<tu usuario>» es un ejemplo de la guía.
    personal = re.compile(r"(Users|home)(\\{1,2}|/)(?![<\\/])|[\w.+-]+@[A-Za-z][\w-]*\.\w")
    con_algo_personal = [
        archivo
        for archivo in archivos
        if personal.search((RAIZ / archivo).read_text(encoding="utf-8"))
    ]
    assert con_algo_personal == []


# --- Cómo se ve cada columna ---


def test_las_claves_van_ocultas_y_nada_se_suma_solo(modelo):
    """Una clave solo sirve para relacionar. Y Power BI suma lo que se arrastra a un gráfico,
    aunque la columna mezcle pesos con porcentajes."""
    para_relacionar = {lado for r in modelo.relaciones for lado in (r.desde, r.hacia)}
    # Con este se busca el contrato en SECOP II.
    para_relacionar.remove("fct_contratos[id_contrato]")
    for tabla, columna in _columnas(modelo):
        nombre = f"{tabla.nombre}[{columna.nombre}]"
        es_clave = columna.nombre.endswith("_key") or nombre in para_relacionar
        assert columna.oculta or not es_clave, nombre
        assert columna.resumir == "none", nombre


def test_cada_grupo_va_en_su_orden(modelo):
    """Por orden alfabético, «10 a 20» iría antes que «5 a 10», y «Baja», antes que «Media»."""
    ordenadas = {
        f"{tabla.nombre}[{columna.nombre}]": columna.ordenada_por
        for tabla, columna in _columnas(modelo)
        if columna.ordenada_por
    }
    assert ordenadas == {
        "Comparación[fila]": "orden",
        "Mayores[etiqueta]": "orden",
        "Periodo[nombre_mes]": "mes",
        "dim_fecha[nombre_dia]": "dia_semana",
        "dim_fecha[nombre_mes]": "mes",
        "dim_modalidad[Grupo]": "orden_grupo",
        "fct_contratos[Días que se alargó]": "orden_dias",
        "fct_contratos[Tamaño del aumento]": "orden_aumento",
        "fct_contratos[prioridad]": "orden_prioridad",
        "ind_proceso[Oferentes]": "orden_oferentes",
    }
    for columna, orden in ordenadas.items():
        tabla = modelo.tablas[columna.split("[")[0]]
        assert tabla.columnas[orden].oculta or orden in ("mes", "dia_semana"), columna


def test_cada_tabla_y_columna_visible_se_explica(modelo):
    """Las del release, con las mismas palabras que en dbt: si allá cambian, aquí también."""
    en_dbt = {}
    for archivo in MODELOS.rglob("*__models.yml"):
        for tabla in yaml.safe_load(archivo.read_text(encoding="utf-8"))["models"]:
            en_dbt[tabla["name"], ""] = tabla["description"]
            for columna in tabla.get("columns", []):
                en_dbt[tabla["name"], columna["name"]] = columna.get("description", "")
    for tabla in modelo.tablas.values():
        visibles = [c for c in tabla.columnas.values() if not c.oculta]
        for nombre, objeto in [("", tabla), *((c.nombre, c) for c in visibles)]:
            assert objeto.descripcion, (tabla.nombre, nombre)
            if (tabla.nombre, nombre) in en_dbt:
                esperada = " ".join(en_dbt[tabla.nombre, nombre].split())
                assert objeto.descripcion == esperada, (tabla.nombre, nombre)


# --- Las tablas sueltas y las columnas calculadas ---


def test_el_boton_de_servicios_mueve_las_dos_cosas(modelo):
    """En los contratos es una columna, y en los indicadores, el ámbito."""
    filas = filas_escritas(modelo.tablas["Servicios"].origen)
    sin, sin_ni = "Sin prestación de servicios", "Sin prestación de servicios ni extremos"
    assert filas == [
        ["Incluida", True, "Todos", "Sin extremos"],
        ["Incluida", False, "Todos", "Sin extremos"],
        ["Sin ella", False, sin, sin_ni],
    ]
    assert {ambito for fila in filas for ambito in fila[2:]} == set(FORMAS["ambito"].split("|"))


def test_la_comparacion_usa_medidas_y_ambitos_que_existen(modelo):
    filas = filas_escritas(modelo.tablas["Comparación"].origen)
    nombres = list(modelo.tablas["Comparación"].columnas)
    filas = [dict(zip(nombres, fila, strict=True)) for fila in filas]
    assert [fila["orden"] for fila in filas] == list(range(1, 14))
    assert {fila["medida"] for fila in filas} <= set(FORMAS["medida"].split("|"))
    ambitos = {fila[a] for fila in filas for a in ("ambito_incluida", "ambito_sin_ella")}
    assert ambitos - {None} == set(FORMAS["ambito"].split("|"))
    # I04 cuenta procesos, y solo va en «Todos».
    de_procesos = [f for f in filas if f["medida"] in ("pct_un_oferente", "oferentes_promedio")]
    assert {f["ambito_sin_ella"] for f in de_procesos} == {"Todos"}
    assert sum(fila["en_el_grafico"] for fila in filas) == 11
    assert sum(fila["en_la_frase"] is not None for fila in filas) == 9


def test_los_mayores_van_de_diez_a_todos(modelo):
    filas = filas_escritas(modelo.tablas["Mayores"].origen)
    assert [etiqueta for _, etiqueta, _ in filas] == [
        "10", "50", "100", "500", "1.000", "5.000", "Todos",
    ]  # fmt: skip
    assert [cuantos for *_, cuantos in filas[:-1]] == [10, 50, 100, 500, 1_000, 5_000]
    assert filas[-1][-1] > 1_000_000


def test_los_nombres_cortos_son_de_modalidades_que_existen(modelo):
    corto = modelo.tablas["dim_modalidad"].columnas["Nombre corto"].expresion
    cambiadas = [largo for largo, _ in re.findall(r'"([^"]+)", "([^"]+)"', corto)]
    with (SEEDS / "mapa_modalidades.csv").open(encoding="utf-8") as seed:
        conocidas = {fila["modalidad"] for fila in csv.DictReader(seed)}
    assert cambiadas
    assert set(cambiadas) <= conocidas


def test_las_prioridades_van_de_la_mas_alta_a_las_que_no_se_evaluan(modelo):
    consulta = modelo.tablas["fct_contratos"].origen
    lista = re.search(r"List\.PositionOf\(\s*(\{.+?\}), \[prioridad\]", consulta)
    en_orden = ["Alta", "Media", "Baja", "Sin alerta", "Solo en cifras", "Sin firma"]
    assert filas_escritas(lista[1]) == en_orden
    assert set(en_orden) == set(FORMAS["prioridad"].split("|"))


# --- Las fórmulas ---


def test_las_formulas_de_las_tablas_se_leen_y_usan_lo_que_existe(modelo):
    """Las de las medidas se miran en test_tablero_medidas.py."""
    conocido = lo_que_hay(modelo)
    de_tablas = {n: f for n, f in formulas(modelo).items() if not n.startswith("Medidas[")}
    assert {"Periodo", "dim_entidad[Entidad]", "fct_contratos[orden_dias]"} <= de_tablas.keys()
    problemas = {
        nombre: [
            *dax.validate_expression(formula, report_unrecognized_functions=True),
            *dax.validate_expression_against_model(formula, conocido),
        ]
        for nombre, formula in de_tablas.items()
    }
    assert {nombre: p for nombre, p in problemas.items() if p} == {}


def test_las_formulas_siguen_las_reglas_de_nombres_de_power_bi(modelo):
    """El lector no las conoce: una variable solo lleva letras sin tilde y números, y no se llama
    como una tabla. Una tabla con tilde va entre comillas."""
    tablas = {nombre.casefold() for nombre in modelo.tablas}
    for nombre, formula in formulas(modelo).items():
        variables = re.findall(r"\bVAR\s+(\S+)", formula)
        assert [v for v in variables if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", v)] == [], nombre
        assert [v for v in variables if v.casefold() in tablas] == [], nombre
        sin_nombres = re.sub(r'//.*|"[^"]*"|\'[^\']*\'|\[[^\]]*\]', "", formula)
        assert sin_nombres.isascii(), nombre


# --- El lector de estas pruebas ---


def _escribir(carpeta: Path, texto: str) -> Path:
    (carpeta / "definition").mkdir()
    (carpeta / "definition" / "todo.tmdl").write_text(texto, encoding="utf-8")
    return carpeta


def test_el_lector_entiende_lo_que_escribe_power_bi(tmp_path):
    carpeta = _escribir(
        tmp_path,
        """\
/// Una carpeta
expression Origen = "" meta [IsParameterQuery=true]

ref table Ventas

/// Lo que se vende,
/// en dos líneas.
table Ventas
	dataCategory: Time

	/// Cuántas son
	measure 'Número de ventas' =
			VAR Todas = COUNTROWS ( Ventas )

			RETURN
			    Todas
		formatString: #,0
		displayFolder: Base

		formatStringDefinition =
				IF ( [Número de ventas] > 9, "#,0", "0.0" )

	column dia
		dataType: dateTime
		isHidden
		isKey
		summarizeBy: none
		sourceColumn: dia
		sortByColumn: 'El orden'

		annotation SummarizationSetBy = Automatic

	column 'El orden' = YEAR ( [dia] ) * 2
		dataType: int64

	partition Ventas = m
		mode: import
		source = LeerTabla("ventas")

relationship una
	isActive: false
	crossFilteringBehavior: bothDirections
	fromColumn: Ventas.dia
	toColumn: 'Otra tabla'.'El día'
""",  # noqa: E101
    )
    modelo = leer_modelo(carpeta)
    assert modelo.expresiones == {"Origen": '"" meta [IsParameterQuery=true]'}
    ventas = modelo.tablas["Ventas"]
    assert (ventas.descripcion, ventas.de_fechas) == ("Lo que se vende, en dos líneas.", True)
    assert (ventas.origen, ventas.calculada) == ('LeerTabla("ventas")', False)
    medida = ventas.medidas["Número de ventas"]
    assert medida.expresion == "VAR Todas = COUNTROWS ( Ventas )\n\nRETURN\n    Todas"
    assert (medida.formato, medida.carpeta, medida.descripcion) == ("#,0", "Base", "Cuántas son")
    assert medida.formato_calculado == 'IF ( [Número de ventas] > 9, "#,0", "0.0" )'
    dia, orden = ventas.columnas.values()
    assert (dia.oculta, dia.unica, dia.origen, dia.ordenada_por) == (True, True, "dia", "El orden")
    assert (orden.expresion, orden.tipo) == ("YEAR ( [dia] ) * 2", "int64")
    (relacion,) = modelo.relaciones
    assert (relacion.desde, relacion.hacia) == ("Ventas[dia]", "Otra tabla[El día]")
    assert (relacion.activa, relacion.varios_a_uno, relacion.en_una_direccion) == (
        False, True, False,
    )  # fmt: skip


@pytest.mark.parametrize(
    "texto",
    [
        "table Ventas\n\t\tisHidden\n",  # un tabulador de más
        "table Ventas\n\tlo que sea, sin forma\n",
        "table Ventas\n\tpartition v = m\n\tcolumn uno\n\tcolumn Uno\n",
    ],
)
def test_el_lector_no_deja_pasar_lo_que_no_entiende(tmp_path, texto):
    with pytest.raises(ValueError, match=r"no se entiende|dos veces"):
        leer_modelo(_escribir(tmp_path, texto))
