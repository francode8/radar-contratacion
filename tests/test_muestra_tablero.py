"""Los datos inventados con los que se mira el tablero.

dbt corre una sola vez sobre ellos, porque es lo que más tarda. Las pruebas que quitan un caso lo
quitan de una copia de lo exportado.
"""

import shutil
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import escribir_raw
from muestra_tablero import FOTO, generar, que_falta
from proyecto_pbip import leer_cortes
from radar.export.parquet import EXPORTABLES, exportar
from radar.tablero import esperadas

RAIZ = Path(__file__).resolve().parents[1]
CIFRAS = RAIZ / "powerbi" / "Radar.SemanticModel" / "DAXQueries" / "cifras.dax"
# El último año completo de la foto: con él abre el tablero.
ANIO = 2026
FIRMADOS = "SELECT id_contrato FROM fct_contratos WHERE fecha_firma_key > 0"
DE_2026 = "fecha_firma_key BETWEEN 20260101 AND 20261231"
EMPRESAS = "(SELECT proveedor_key FROM dim_proveedor WHERE NOT protegido)"


@pytest.fixture(scope="module")
def inventados() -> dict[str, list[dict[str, str]]]:
    return generar()


@pytest.fixture(scope="module")
def exportado(inventados, correr_dbt, tmp_path_factory) -> Path:
    """Lo que se publicaría si esos datos fueran los de la semana."""
    carpeta = tmp_path_factory.mktemp("tablero")
    escribir_raw(carpeta / "raw", inventados, dia=FOTO)
    base = carpeta / "radar.duckdb"
    # Sin las pruebas de dbt, que tardan más que los modelos: esas corren en `make datos-tablero`.
    resultado = correr_dbt(carpeta / "raw", base, "build", "--exclude-resource-type", "test")
    assert resultado.success, resultado.exception
    exportar(base, carpeta / "export")
    return carpeta / "export"


def test_la_misma_semilla_da_los_mismos_datos(inventados):
    assert generar() == inventados
    assert generar(semilla=10) != inventados


def test_son_48_entidades_400_proveedores_y_6000_contratos_firmados(inventados):
    contratos = inventados["contratos"]
    assert len({fila["codigo_entidad"] for fila in contratos}) == 48
    assert len({fila["codigo_proveedor"] for fila in contratos}) == 400
    assert sum(fila["fecha_de_firma"] is not None for fila in contratos) == 6_000


def test_todo_nombre_dice_ejemplo(inventados):
    nombres = {fila["nombre_entidad"] for fila in inventados["contratos"]}
    nombres |= {fila["entidad"] for fila in inventados["procesos"]}
    nombres |= {fila["proveedor_adjudicado"] for fila in inventados["contratos"]}
    assert [nombre for nombre in nombres if "Ejemplo" not in nombre] == []


def test_ningun_numero_es_de_un_contrato_ni_de_alguien_de_verdad(inventados):
    """SECOP II va por el contrato 10 millones y el aviso 11 millones; las cédulas, por 1.200
    millones, y los NIT, por 902 millones."""
    for fila in inventados["contratos"]:
        assert int(fila["id_contrato"].removeprefix("CO1.PCCNTR.")) > 90_000_000
        assert int(fila["urlproceso"].split("CO1.NTC.")[1].split("&")[0]) > 90_000_000
        assert int(fila["nit_entidad"]) > 990_000_000
        documento = fila["documento_proveedor"]
        if documento.isdigit():
            minimo = 990_000_000 if fila["tipodocproveedor"] == "NIT" else 1_900_000_000
            assert int(documento) > minimo


def test_traen_todo_lo_que_el_tablero_tiene_que_mostrar(exportado):
    assert que_falta(exportado) == []


def test_ninguna_medida_del_tablero_sale_siempre_en_blanco(exportado):
    """Si lo estuviera, que Power BI también la dé en blanco no probaría nada."""
    con_valor: dict[str, bool] = {}
    for cifra in esperadas(exportado, ANIO):
        con_valor[cifra.medida] = con_valor.get(cifra.medida, False) or cifra.valor is not None
    assert [medida for medida, tiene in con_valor.items() if not tiene] == []


def test_la_consulta_pide_todo_lo_esperado(exportado):
    """Una medida que Power BI no dé en alguno de los cortes quedaría sin comparar ahí."""
    pide = {
        (corte.nombre, medida)
        for corte in leer_cortes(CIFRAS.read_text(encoding="utf-8"))
        for medida in corte.medidas
    }
    assert pide == {(cifra.consulta, cifra.medida) for cifra in esperadas(exportado, ANIO)}


# Cómo quitar cada caso de lo exportado, y qué se tiene que decir que falta.
MODALIDADES = (
    "Licitación pública",
    "Licitación pública Obra Publica",
    "Selección Abreviada de Menor Cuantía",
    "Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes",
    "Selección abreviada subasta inversa",
    "Concurso de méritos abierto",
    "Mínima cuantía",
    "Contratación directa",
    "Contratación Directa (con ofertas)",
    "Contratación régimen especial",
    "Contratación régimen especial (con ofertas)",
    "Enajenación de bienes con subasta",
    "Enajenación de bienes con sobre cerrado",
)
NOTAS = (
    "Por privacidad",
    "Año sin restricción",
    "Año incompleto",
    "Menos de 30 contratos",
    "Menos de 30 procesos",
    "El denominador es cero",
    "IPC provisional",
)
AUMENTO = "100 * valor_adicionado / valor_inicial_estimado"
DIAS = {"de 1 a 30": (1, 30), "de 31 a 60": (31, 60), "de 61 a 90": (61, 90)}
DIAS |= {"de 91 a 180": (91, 180), "de más de 180": (181, 99_999)}


def _dejar_cinco(regimen: str) -> str:
    """Deja solo cinco entidades en un grupo de pares: la sexta es la que se mira."""
    del_grupo = f"""
        medida = 'pct_contratos_regimen_especial' AND ambito = 'Todos' AND anio = {ANIO}
        AND valor {regimen}"""
    return f"""
        UPDATE ind_entidad_anual SET valor = NULL WHERE {del_grupo} AND entidad_key NOT IN (
            SELECT entidad_key FROM ind_entidad_anual WHERE {del_grupo} ORDER BY 1 LIMIT 5
        )"""


QUITAR: dict[str, str] = {
    "seis entidades con 30 contratos o más, la mitad o más por régimen especial": _dejar_cinco(
        ">= 0.5"
    ),
    "seis entidades con 30 contratos o más, menos de la mitad por régimen especial": _dejar_cinco(
        "< 0.5"
    ),
    "una entidad con un solo contrato": """
        UPDATE ind_entidad_anual SET n_total = 2 WHERE n_total = 1""",
    "una entidad con 12 contratos": "UPDATE ind_entidad_anual SET n_total = 13 WHERE n_total = 12",
    "una entidad con años de menos de 30 contratos y años de 30 o más": """
        UPDATE ind_entidad_anual SET n_total = 29 WHERE n_total >= 30""",
    "dos entidades con el mismo nombre": """
        UPDATE dim_entidad SET nombre_entidad = nombre_entidad || codigo_entidad""",
    **{
        f"la modalidad «{modalidad}»": f"""
            UPDATE fct_contratos SET modalidad_key = '-1' WHERE modalidad_key = (
                SELECT modalidad_key FROM dim_modalidad WHERE modalidad = '{modalidad}'
            )"""
        for modalidad in MODALIDADES
    },
    "un contrato sin tipo": """
        UPDATE fct_contratos SET tipo_de_contrato = 'Otro' WHERE tipo_de_contrato IS NULL""",
    "un contrato sin firma": "DELETE FROM fct_contratos WHERE fecha_firma_key < 0",
    "un valor extremo": f"""
        UPDATE fct_contratos SET valor_extremo = false WHERE valor_extremo AND {DE_2026}""",
    **{
        f"un aumento de {desde} a {desde + 10} %": f"""
            UPDATE fct_contratos SET valor_adicionado = 0
            WHERE {DE_2026} AND {AUMENTO} > {desde} AND {AUMENTO} <= {desde + 10}"""
        for desde in range(0, 100, 10)
    },
    "un aumento de más de 100 %": f"""
        UPDATE fct_contratos SET valor_adicionado = 0 WHERE {DE_2026} AND {AUMENTO} > 100""",
    **{
        f"un plazo que se alargó {dias} días": f"""
            UPDATE fct_contratos SET dias_adicionados = 0
            WHERE {DE_2026} AND dias_adicionados BETWEEN {desde} AND {hasta}"""
        for dias, (desde, hasta) in DIAS.items()
    },
    "un contrato cedido": "UPDATE fct_modificaciones SET tipo = NULL WHERE tipo = 'Cesion'",
    "un contrato suspendido": """
        UPDATE fct_modificaciones SET tipo = NULL WHERE tipo = 'Suspensión'""",
    **{
        f"un proceso con {cuantos}": f"""
            UPDATE ind_proceso SET n_oferentes = NULL WHERE n_oferentes {condicion}"""
        for cuantos, condicion in {
            "1 oferente": "= 1",
            **{f"{n} oferentes": f"= {n}" for n in range(2, 10)},
            "10 oferentes o más": ">= 10",
        }.items()
    },
    "una modalidad con menos de 30 procesos": f"""
        UPDATE ind_proceso SET fecha_publicacion_key = 20250601, fecha_publicacion = '2025-06-01'
        WHERE year(fecha_publicacion) = {ANIO} AND modalidad_key IN (
            SELECT modalidad_key FROM ind_proceso WHERE year(fecha_publicacion) = {ANIO}
            GROUP BY 1 HAVING count(*) < 30
        )""",
    **{
        f"la regla R{n:02d} en una empresa": f"""
            DELETE FROM fct_alertas WHERE regla_key IN (
                SELECT regla_key FROM dim_regla WHERE regla = 'R{n:02d}'
            )"""
        for n in range(1, 10)
    },
    "una Alta que ya se venció": """
        UPDATE fct_contratos SET prioridad = 'Media'
        WHERE prioridad = 'Alta' AND fecha_fin < fecha_extraccion""",
    "una Alta que sigue en plazo": """
        UPDATE fct_contratos SET prioridad = 'Media'
        WHERE prioridad = 'Alta' AND fecha_fin >= fecha_extraccion""",
    "una empresa con tres entidades o más": f"""
        UPDATE fct_contratos SET proveedor_key = '-1' WHERE proveedor_key IN (
            SELECT proveedor_key FROM fct_contratos
            WHERE fecha_firma_key > 0 AND proveedor_key IN {EMPRESAS}
            GROUP BY 1 HAVING count(DISTINCT entidad_key) >= 3
        )""",
    "una empresa con una sola entidad": f"""
        UPDATE fct_contratos SET proveedor_key = '-1' WHERE proveedor_key IN (
            SELECT proveedor_key FROM fct_contratos
            WHERE fecha_firma_key > 0 AND proveedor_key IN {EMPRESAS}
            GROUP BY 1 HAVING count(DISTINCT entidad_key) = 1
        )""",
    "una empresa sin contratos firmados": f"""
        DELETE FROM dim_proveedor WHERE NOT protegido AND proveedor_key NOT IN (
            SELECT proveedor_key FROM fct_contratos WHERE id_contrato IN ({FIRMADOS})
        )""",
    "una empresa con contratos que suman cero": f"""
        UPDATE fct_contratos SET valor_contrato_constante = 1
        WHERE valor_contrato_constante = 0 AND proveedor_key IN {EMPRESAS}""",
    "una persona entre los 10 mayores proveedores": """
        UPDATE dim_proveedor SET tipo_proveedor = 'Sin clasificar'
        WHERE tipo_proveedor = 'Persona natural'""",
    **{
        f"la nota «{nota}»": f"UPDATE ind_entidad_anual SET nota = NULL WHERE nota = '{nota}'"
        for nota in NOTAS
    },
}


@pytest.mark.parametrize("caso", QUITAR)
def test_que_falta_lo_dice(exportado, tmp_path, caso):
    copia = tmp_path / "export"
    shutil.copytree(exportado, copia)
    cambio = QUITAR[caso].split()
    tabla = cambio[cambio.index("FROM") + 1 if cambio[0] == "DELETE" else 1]
    with duckdb.connect() as con:
        for archivo in exportado.glob("*.parquet"):
            con.execute(f"CREATE TABLE {archivo.stem} AS FROM read_parquet(?)", [str(archivo)])
        (filas,) = con.execute(QUITAR[caso]).fetchone()
        assert filas > 0
        con.execute(f"COPY {tabla} TO '{copia / tabla}.parquet' (FORMAT parquet)")
    assert que_falta(copia) == [caso]


def test_sin_una_sola_fila_falta_todo(exportado, tmp_path):
    """Un caso nuevo en la lista también tiene que decir aquí cómo se quita."""
    with duckdb.connect() as con:
        for tabla in EXPORTABLES:
            con.execute(
                f"COPY (FROM read_parquet(?) LIMIT 0) TO '{tmp_path / tabla.tabla}.parquet'",
                [str(exportado / f"{tabla.tabla}.parquet")],
            )
    assert que_falta(tmp_path) == list(QUITAR)
