"""Pruebas del exportador de marts a Parquet, con bases DuckDB armadas en ``tmp_path``."""

import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml

from radar import __version__
from radar.export import parquet
from radar.export.parquet import (
    EXPORTABLES,
    ErrorDeExportacion,
    ResumenExportacion,
    exportar,
)

DIA = date(2026, 12, 21)
RUTAS = (parquet.RUTA_WAREHOUSE, parquet.RUTA_EXPORT)
COLUMNAS = {
    "mes": "DATE",
    "departamento": "VARCHAR",
    "modalidad_de_contratacion": "VARCHAR",
    "contratos": "BIGINT",
    "valor_contratos": "DECIMAL(18,2)",
    "fecha_extraccion": "DATE",
}
# Desordenadas a propósito: el Parquet sale ordenado por mes.
FILAS = [
    (date(2025, 6, 1), "Atlántico", "Mínima cuantía", 1, Decimal("0.00"), DIA),
    (date(2025, 3, 1), "Atlántico", "Contratación directa", 2, Decimal("16000000.50"), DIA),
]
# Las demás tablas traen una fila con esto en cada columna, y nada donde solo cabe un código.
EJEMPLO = {
    "VARCHAR": "Sin información",
    "DATE": DIA,
    "INTEGER": 1,
    "BIGINT": 1,
    "BOOLEAN": False,
    "DECIMAL(18,2)": Decimal("1.00"),
    "DECIMAL(5,2)": Decimal("0.50"),
    "DOUBLE": 0.5,
}
# Nombre, documento y si está protegido, como en int_contratos__proveedor.
PROVEEDORES = [
    ("Persona Ficticia Uno", "1000000001", True),
    ("Persona Ficticia Dos", "AB12345", True),
    ("Ficticio", "1000000009", True),
    ("Proveedor Ficticio S.A.S.", "900000001", False),
]
ARCHIVOS = sorted(f"{exportable.tabla}.parquet" for exportable in EXPORTABLES)
SECOP = "https://community.secop.gov.co/Public/Tendering"
SEEDS = Path(__file__).resolve().parents[1] / "transform" / "seeds"
STAGING = SEEDS.parent / "models" / "staging" / "secop"


@pytest.fixture(autouse=True)
def entorno(monkeypatch, tmp_path):
    """Sin las variables de la terminal y lejos de ``data/``, aunque algo falle."""
    monkeypatch.setattr(parquet, "RUTA_WAREHOUSE", tmp_path / "data" / "radar.duckdb")
    monkeypatch.setattr(parquet, "RUTA_EXPORT", tmp_path / "data" / "export")
    for variable in ("RADAR_WAREHOUSE", "RADAR_EXPORT"):
        monkeypatch.delenv(variable, raising=False)


def _ejemplo(tabla: str, columna: str, tipo: str):
    con_forma = {columna, f"{tabla}.{columna}"} & parquet.FORMAS.keys()
    return None if con_forma else EJEMPLO[tipo]


def _base(carpeta: Path, filas=FILAS, columnas=COLUMNAS, nombre="radar.duckdb") -> Path:
    """Una base como la de dbt. ``filas`` y ``columnas`` son las de main.mart_contratos_mensual."""
    base = carpeta / nombre
    base.parent.mkdir(parents=True, exist_ok=True)
    tablas = {
        exportable.tabla: (
            dict(exportable.columnas),
            [[_ejemplo(exportable.tabla, c, t) for c, t in exportable.columnas]],
        )
        for exportable in EXPORTABLES
        if exportable.tabla != "mart_contratos_mensual"
    }
    tablas["mart_contratos_mensual"] = (columnas, filas)
    tablas["int_contratos__proveedor"] = (
        {"nombre": "VARCHAR", "documento": "VARCHAR", "protegido": "BOOLEAN"},
        PROVEEDORES,
    )
    with duckdb.connect(str(base)) as con:
        for tabla, (tipos, contenido) in tablas.items():
            definicion = ", ".join(f'"{c}" {t}' for c, t in tipos.items())
            con.execute(f"CREATE TABLE main.{tabla} ({definicion})")
            if contenido:
                marcas = ", ".join("?" for _ in tipos)
                con.executemany(f"INSERT INTO main.{tabla} VALUES ({marcas})", contenido)
        seeds = (
            "mapa_tipos_empresa",
            "mapa_modalidades",
            "unspsc",
            "festivos",
            "reglas_alerta",
            "reglas_calidad",
        )
        for seed in seeds:
            con.read_csv(str(SEEDS / f"{seed}.csv"), all_varchar=True).create(f"main.{seed}")
    return base


def _cambiar(base: Path, sql: str) -> Path:
    with duckdb.connect(str(base)) as con:
        con.execute(sql)
    return base


def _contenido(salida: Path) -> dict[str, bytes]:
    return {ruta.name: ruta.read_bytes() for ruta in salida.iterdir()}


def _carpeta(tmp_path: Path) -> Path:
    return tmp_path / "carpeta con tildes ó"


def _leer(archivo: Path) -> tuple[list[tuple[str, str]], list[tuple]]:
    with duckdb.connect() as con:
        tipos = [
            (nombre, tipo)
            for nombre, tipo, *_ in con.execute(
                "DESCRIBE SELECT * FROM read_parquet(?)", [str(archivo)]
            ).fetchall()
        ]
        filas = con.execute("SELECT * FROM read_parquet(?)", [str(archivo)]).fetchall()
    return tipos, filas


def test_exporta_el_mart_con_sus_columnas_y_tipos(tmp_path):
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    resumen = exportar(_base(carpeta), salida)
    archivo = salida / "mart_contratos_mensual.parquet"
    assert resumen[0] == ResumenExportacion("mart_contratos_mensual", archivo, 2)
    tipos, filas = _leer(archivo)
    assert tipos == list(COLUMNAS.items())
    assert filas == [FILAS[1], FILAS[0]]
    with duckdb.connect() as con:
        compresion = con.execute(
            "SELECT DISTINCT compression FROM parquet_metadata(?)", [str(archivo)]
        ).fetchall()
    assert compresion == [("SNAPPY",)]
    assert sorted(ruta.name for ruta in salida.iterdir()) == ARCHIVOS


def test_no_se_publica_sin_validar():
    """Las alertas no salen hasta comparar con SECOP II, a mano, al menos una ronda de contratos, y
    solo si coinciden 9 de cada 10 Altas. El documento trae lo que dice ``make validacion``."""
    documento = SEEDS.parents[1] / "docs" / "validacion_alertas.md"
    assert documento.is_file(), "falta validar las alertas"
    texto = documento.read_text(encoding="utf-8")
    ((revisados, rondas),) = re.findall(
        r"Revisados: (\d+) de \d+ contratos\. Rondas completas: (\d+) de \d+\.", texto
    )
    assert int(rondas) >= 1 and int(revisados) >= 20
    ((coinciden, altas),) = re.findall(r"Van (\d+) de (\d+): se cumple\.", texto)
    assert int(altas) > 0 and int(coinciden) * 10 >= int(altas) * 9


def test_salen_el_mensual_la_estrella_los_indicadores_las_alertas_y_la_calidad(
    build_sintetico, tmp_path
):
    """Con lo que deja dbt. El mensual conserva lo que Power BI lee desde la v0.1.0."""
    resumen = exportar(build_sintetico.warehouse, tmp_path / "export")
    assert [tabla.tabla for tabla in resumen] == [
        "mart_contratos_mensual",
        "dim_entidad",
        "dim_proveedor",
        "dim_modalidad",
        "dim_categoria",
        "dim_fecha",
        "dim_regla",
        "fct_contratos",
        "fct_modificaciones",
        "fct_alertas",
        "ind_proceso",
        "ind_entidad_anual",
        "dq_resultados",
    ]
    assert all(tabla.filas > 0 for tabla in resumen)
    tipos, _ = _leer(resumen[0].archivo)
    assert tipos == list(COLUMNAS.items())


def _metadatos(archivo: Path) -> dict[str, str]:
    with duckdb.connect() as con:
        return dict(
            con.execute(
                "SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)", [str(archivo)]
            ).fetchall()
        )


def test_el_parquet_lleva_fuente_y_licencia(tmp_path):
    carpeta = _carpeta(tmp_path)
    exportar(_base(carpeta), carpeta / "export")
    metadatos = _metadatos(carpeta / "export" / "mart_contratos_mensual.parquet")
    assert metadatos["licencia"] == "CC BY-SA 4.0"
    assert "jbjy-vk9h" in metadatos["fuente"]
    assert metadatos["atribucion"] == (
        "Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co"
    )
    assert metadatos["generado_por"] == f"radar-contratacion {__version__}"
    assert metadatos["fecha_extraccion"] == "2026-12-21"


def test_cada_dimension_dice_de_que_foto_y_de_que_fuentes_sale(tmp_path):
    """Las dimensiones no traen la fecha de la foto en una columna: la dicen sus metadatos."""
    salida = _carpeta(tmp_path) / "export"
    exportar(_base(salida.parent), salida)
    todos = {archivo: _metadatos(salida / archivo) for archivo in ARCHIVOS}
    assert {metadatos["fecha_extraccion"] for metadatos in todos.values()} == {"2026-12-21"}
    assert {metadatos["licencia"] for metadatos in todos.values()} == {"CC BY-SA 4.0"}
    assert "qmzu-gj57" in todos["dim_proveedor.parquet"]["fuente"]
    # Los pesos constantes salen del índice de precios.
    for con_precios in ("fct_contratos.parquet", "ind_entidad_anual.parquet"):
        assert "DANE" in todos[con_precios]["fuente"]
    # Una alerta puede salir de cualquiera de los cinco conjuntos de SECOP II.
    conjuntos = ("jbjy-vk9h", "p6dx-8zbt", "cb9c-h8sn", "u8cx-r425", "qmzu-gj57")
    for con_alertas in ("fct_alertas", "fct_contratos", "ind_entidad_anual"):
        fuente = todos[f"{con_alertas}.parquet"]["fuente"]
        assert [conjunto for conjunto in conjuntos if conjunto not in fuente] == []
    # El calendario es propio: no se le atribuye a nadie más.
    assert "Colombia Compra Eficiente" not in todos["dim_fecha.parquet"]["atribucion"]


def test_exportar_no_publica_si_la_relectura_no_coincide(tmp_path, monkeypatch):
    """El Parquet se relee antes de publicarlo: si no es igual al mart, queda el anterior."""
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    archivo = salida / "mart_contratos_mensual.parquet"
    previo = archivo.read_bytes()

    def _no_coincide(*_argumentos) -> None:
        raise ErrorDeExportacion("la relectura no coincide")

    monkeypatch.setattr(parquet, "_verificar", _no_coincide)
    otra = _base(carpeta, filas=FILAS[:1], nombre="otra.duckdb")
    with pytest.raises(ErrorDeExportacion, match="la relectura no coincide"):
        exportar(otra, salida)
    assert archivo.read_bytes() == previo
    assert sorted(ruta.name for ruta in salida.iterdir()) == ARCHIVOS


def test_si_una_tabla_falla_no_cambia_ningun_archivo(tmp_path, monkeypatch):
    """Una mezcla de archivos de dos corridas tendría claves que no cruzan."""
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    previos = _contenido(salida)
    ultima = EXPORTABLES[-1].tabla
    verificar = parquet._verificar

    def _falla_la_ultima(con, consulta, columnas, parcial) -> None:
        verificar(con, consulta, columnas, parcial)
        if parcial.name.startswith(ultima):
            raise ErrorDeExportacion("la relectura no coincide")

    monkeypatch.setattr(parquet, "_verificar", _falla_la_ultima)
    otra = _cambiar(
        _base(carpeta, filas=FILAS[:1], nombre="otra.duckdb"),
        "UPDATE main.dim_entidad SET sector = 'Otro sector'",
    )
    with pytest.raises(ErrorDeExportacion, match="la relectura no coincide"):
        exportar(otra, salida)
    assert _contenido(salida) == previos


@pytest.mark.parametrize("cuantos", [0, 1, 6])
def test_si_no_se_puede_reemplazar_un_archivo_no_queda_una_mezcla(tmp_path, monkeypatch, cuantos):
    """Puede faltar alguno, pero nunca quedan unos de una corrida y otros de la anterior."""
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    previos = _contenido(salida)
    hechos = []
    reemplazar = Path.replace

    def _sin_permiso(origen: Path, destino: Path) -> Path:
        if len(hechos) == cuantos:
            raise PermissionError("no se puede escribir")
        hechos.append(destino)
        return reemplazar(origen, destino)

    monkeypatch.setattr(Path, "replace", _sin_permiso)
    # Otra foto: cambia la fecha que va en los metadatos de todos.
    otra = _cambiar(
        _base(carpeta, nombre="otra.duckdb"),
        "UPDATE main.fct_contratos SET fecha_extraccion = DATE '2026-12-28'",
    )
    with pytest.raises(PermissionError):
        exportar(otra, salida)
    quedan = _contenido(salida)
    assert len(quedan) == cuantos
    assert not [nombre for nombre, bytes_ in quedan.items() if bytes_ == previos[nombre]]


@pytest.mark.parametrize(
    ("tabla", "columna", "dato"),
    [
        ("dim_proveedor", "proveedor_nombre_publico", "  persona   FICTICIA  úno "),
        ("dim_proveedor", "proveedor_nombre_publico", "Persona-Ficticia, Uno."),
        ("dim_proveedor", "proveedor_nombre_publico", "Ferretería Persona Ficticia Uno S.A.S."),
        ("dim_proveedor", "proveedor_nombre_publico", "FICTICIO."),
        ("dim_proveedor", "proveedor_nombre_publico", "Persona natural · Persona Ficticia Uno"),
        # Diez cifras también tienen la forma de una etiqueta, pero no salen de su clave.
        ("dim_proveedor", "proveedor_nombre_publico", "Persona natural · 1000000001"),
        ("dim_proveedor", "proveedor_nombre_publico", "Ficticia 100 - 000 - 0001"),
        # Sin el espacio que lo separa de la palabra de al lado.
        ("dim_proveedor", "proveedor_nombre_publico", "Persona Ficticia UnoSAS"),
        ("dim_proveedor", "proveedor_nombre_publico", "OficinaPersona Ficticia Uno"),
        ("dim_proveedor", "proveedor_nombre_publico", "FirmaAB12345 SAS"),
        ("dim_entidad", "sector", "Persona Ficticia Uno"),
        # Lo de una entidad es público, pero un correo no es ninguno de esos datos.
        ("dim_entidad", "nombre_entidad", "Alcaldía de nadie@ficticia.example"),
        ("dim_entidad", "ciudad", "nadie@ficticia.example"),
        ("dim_entidad", "departamento", "nadie@ficticia.example"),
        ("fct_contratos", "estado_contrato", "1000000001"),
        ("fct_contratos", "estado_contrato", "1.000.000.001"),
        ("fct_contratos", "tipo_de_contrato", "Obra de 1000000001"),
        # No es de nadie que se conozca, pero parece un correo o un documento.
        ("fct_contratos", "tipo_de_contrato", "Obra de nadie@ficticia.example"),
        ("fct_modificaciones", "tipo", "Cesión a 20.000.002"),
        ("fct_modificaciones", "tipo", "Cesión a AB12345"),
        # El texto de una regla sale de su seed: uno que no esté ahí se mira como cualquiera.
        ("dim_regla", "nombre", "Persona Ficticia Uno"),
        ("dim_regla", "descripcion", "Lo que firmó Persona Ficticia Uno"),
        ("dim_regla", "fuente", "Persona Ficticia Uno"),
        ("dim_regla", "fuente_url", "https://ficticia.example/?i=1000000001"),
        # Pegado a un identificador o a un enlace.
        ("fct_contratos", "id_contrato", "CO1.PCCNTR.1 Una Persona"),
        (
            "fct_contratos",
            "url_proceso",
            f"{SECOP}/OpportunityDetail/Index?noticeUID=CO1.NTC.1&de=Una+Persona",
        ),
    ],
    ids=[
        "nombre",
        "nombre con signos",
        "nombre dentro de otro",
        "nombre de una palabra",
        "nombre en la etiqueta",
        "documento en la etiqueta",
        "documento en grupos",
        "nombre pegado a lo que sigue",
        "nombre pegado a lo anterior",
        "pasaporte pegado",
        "sector de una entidad",
        "correo en el nombre de una entidad",
        "correo en la ciudad",
        "correo en el departamento",
        "documento",
        "documento con puntos",
        "documento dentro de un texto",
        "un correo",
        "un número largo",
        "un pasaporte",
        "nombre de una regla",
        "descripción de una regla",
        "fuente de una regla",
        "enlace de una regla",
        "identificador",
        "enlace",
    ],
)
def test_una_fuga_detiene_la_exportacion(tmp_path, tabla, columna, dato):
    """El dato aparece en una columna que sí se exporta, por ejemplo por unir mal dos tablas."""
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    previos = _contenido(salida)
    otra = _cambiar(
        _base(carpeta, nombre="otra.duckdb"), f"UPDATE main.{tabla} SET {columna} = '{dato}'"
    )
    with pytest.raises(ErrorDeExportacion) as fallo:
        exportar(otra, salida)
    mensaje = str(fallo.value)
    assert f"{tabla}.{columna}" in mensaje
    # El mensaje puede quedar en el registro del CI, que es público.
    for privado in (dato.strip(), "Persona Ficticia Uno", "Una Persona", "1000000001"):
        assert privado.lower() not in mensaje.lower()
    assert _contenido(salida) == previos


@pytest.mark.parametrize(
    ("tabla", "columna"),
    [
        ("dim_entidad", "entidad_key"),
        ("dim_entidad", "nit_entidad"),
        ("dim_entidad", "codigo_entidad"),
        ("dim_proveedor", "proveedor_key"),
        ("dim_proveedor", "tipo_proveedor"),
        ("dim_modalidad", "modalidad_key"),
        ("dim_categoria", "categoria_key"),
        ("dim_categoria", "clase"),
        ("dim_categoria", "familia"),
        ("fct_contratos", "id_contrato"),
        ("fct_contratos", "url_proceso"),
        # Sale tal cual en las novedades de la semana.
        ("fct_contratos", "estado_contrato"),
        ("fct_contratos", "metodo_valor_inicial"),
        ("fct_contratos", "metodo_plazo_inicial"),
        ("fct_modificaciones", "identificador_modificacion"),
        ("ind_proceso", "id_del_proceso"),
        ("ind_proceso", "url_proceso"),
        # Una lista cerrada: el nombre de alguien no cabe, aunque nadie lo conozca.
        ("ind_entidad_anual", "ambito"),
        ("ind_entidad_anual", "indicador"),
        ("ind_entidad_anual", "medida"),
        ("ind_entidad_anual", "unidad"),
        ("ind_entidad_anual", "nota"),
        ("dim_regla", "regla_key"),
        ("dim_regla", "regla"),
        ("dim_regla", "familia"),
        ("dim_regla", "unidad"),
        ("fct_contratos", "prioridad"),
        ("fct_alertas", "id_contrato"),
        ("fct_alertas", "regla_key"),
        ("fct_alertas", "explicacion"),
    ],
)
def test_donde_cabe_un_codigo_no_sale_otro_texto(tmp_path, tabla, columna):
    """Aunque no sea de nadie que se conozca."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(_base(carpeta), f"UPDATE main.{tabla} SET {columna} = 'Una Persona'")
    with pytest.raises(ErrorDeExportacion, match=rf"{tabla}\.{columna} no tiene la forma") as error:
        exportar(base, carpeta / "export")
    # No es una fuga: la fuente cambió cómo escribe sus códigos. El mensaje dice dónde se ajusta.
    assert "SECOP II" in str(error.value) and "FORMAS" in str(error.value)


@pytest.mark.parametrize(
    ("columna", "problema"),
    [
        ("regla", "no tiene la forma"),
        ("tabla", "no tiene la forma"),
        ("tratamiento", "no tiene la forma"),
        # Lo que dice una revisión sale del seed, palabra por palabra.
        ("problema", "no está en su seed"),
    ],
)
def test_la_tabla_de_calidad_solo_trae_conteos(tmp_path, columna, problema):
    """Sus textos son de una lista cerrada: aunque no sea de nadie que se conozca, otro no sale."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(_base(carpeta), f"UPDATE main.dq_resultados SET {columna} = 'Una Persona'")
    with pytest.raises(
        ErrorDeExportacion, match=rf"dq_resultados\.{columna} .*{problema}"
    ) as error:
        exportar(base, carpeta / "export")
    assert "Una Persona" not in str(error.value)


def test_la_tabla_de_calidad_sale_con_los_textos_de_su_seed(tmp_path):
    carpeta = _carpeta(tmp_path)
    base = _cambiar(
        _base(carpeta),
        """
        DELETE FROM main.dq_resultados;
        INSERT INTO main.dq_resultados
        SELECT regla, tabla, problema, tratamiento, 1, 200, 0.50, tope_porcentaje, DATE '2026-12-21'
        FROM main.reglas_calidad;
        """,
    )
    *_, calidad = exportar(base, carpeta / "export")
    _, filas = _leer(calidad.archivo)
    assert len(filas) == 30
    assert filas == sorted(filas)
    assert filas[1][:6] == ("E02", "modificaciones", "Sin publicar", "Se excluye", 1, 200)


def test_una_regla_con_un_documento_no_sale(tmp_path):
    """Su código lleva dos cifras: ahí tampoco cabe una cédula."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(_base(carpeta), "UPDATE main.fct_alertas SET regla_key = 'R1000000001-1'")
    with pytest.raises(ErrorDeExportacion, match=r"fct_alertas\.regla_key no tiene la forma"):
        exportar(base, carpeta / "export")


@pytest.mark.parametrize(
    "explicacion",
    [
        "Solo se presentó un proveedor, Persona Ficticia Uno, en un proceso abierto a competencia.",
        "Solo se presentó un proveedor, en un proceso abierto a competencia. Una Persona",
        # Un documento en lugar de un número de días, con puntos y sin ellos.
        "El proveedor se registró en SECOP II 1.000.000.001 días antes de firmar por $2.000 "
        "millones; se revisa con menos de 30 días y más de 1.000 salarios mínimos.",
        "El proveedor se registró en SECOP II 20000002 días antes de firmar por $2.000 "
        "millones; se revisa con menos de 30 días y más de 1.000 salarios mínimos.",
        # Firmar un sábado no es una alerta.
        "Se firmó un sábado, que no es día hábil.",
    ],
    ids=["un nombre", "un nombre al final", "un documento", "un número largo", "R10"],
)
def test_una_explicacion_con_un_nombre_no_sale(tmp_path, explicacion):
    """Cada alerta dice una de nueve frases, con sus números, y nada más."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(_base(carpeta), f"UPDATE main.fct_alertas SET explicacion = '{explicacion}'")
    with pytest.raises(ErrorDeExportacion, match=r"fct_alertas\.explicacion no tiene la forma"):
        exportar(base, carpeta / "export")


@pytest.mark.parametrize(
    ("numero", "sale"),
    [
        ("7", True),
        ("999,9", True),
        ("1.000", True),
        ("999.999.999,9", True),
        ("1.000.000.000", False),
        ("1000", False),
        ("1,1000000001", False),
    ],
)
def test_que_numeros_lleva_una_explicacion(numero, sale):
    """Hasta nueve cifras, con sus puntos, y un decimal. Un documento va sin puntos."""
    frase = (
        f"Vale {numero} veces la mediana de los contratos parecidos: la misma clase, el mismo tipo "
        "de contrato y el mismo tipo de proveedor."
    )
    assert bool(re.fullmatch(parquet.FORMAS["explicacion"], frase)) is sale


@pytest.mark.parametrize(
    "nombre", ["Persona Ficticia Uno", "Persona natural · Persona Ficticia Uno"]
)
def test_un_nombre_no_pasa_por_etiqueta_aunque_traiga_su_clave(tmp_path, nombre):
    """Una etiqueta es el tipo de proveedor y diez caracteres de su clave. Si trae algo más, se
    revisa como cualquier texto."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(
        _base(carpeta),
        "UPDATE main.dim_proveedor SET proveedor_key = md5('1'), "
        f"proveedor_nombre_publico = '{nombre} · ' || upper(left(md5('1'), 10))",
    )
    with pytest.raises(ErrorDeExportacion, match=r"dim_proveedor\.proveedor_nombre_publico trae"):
        exportar(base, carpeta / "export")


@pytest.mark.parametrize("texto", ["Sin nombre", "Persona natural · 1000000001"])
@pytest.mark.parametrize(
    ("tabla", "columna"),
    [
        ("fct_contratos", "id_contrato"),
        ("fct_contratos", "estado_contrato"),
        ("ind_proceso", "id_del_proceso"),
        ("ind_entidad_anual", "ambito"),
    ],
)
def test_donde_cabe_un_codigo_tampoco_sale_lo_que_escribe_otra_columna(
    tmp_path, tabla, columna, texto
):
    """Un relleno o la etiqueta de un protegido solo caben en las columnas que los escriben."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(_base(carpeta), f"UPDATE main.{tabla} SET {columna} = '{texto}'")
    with pytest.raises(ErrorDeExportacion, match=rf"{tabla}\.{columna} no tiene la forma"):
        exportar(base, carpeta / "export")


def test_la_exportacion_conoce_los_estados_que_conoce_dbt():
    """El staging avisa de un estado que nunca se ha visto aquí. La exportación admite además los
    que hay en el resto del país: si llega uno, no hace falta detener la semana."""
    modelos = yaml.safe_load((STAGING / "_secop__models.yml").read_text(encoding="utf-8"))
    (contratos,) = (m for m in modelos["models"] if m["name"] == "stg_secop__contratos")
    (estado,) = (c for c in contratos["columns"] if c["name"] == "estado_contrato")
    (prueba,) = (p["accepted_values"] for p in estado["data_tests"])
    conocidos = set(prueba["arguments"]["values"])
    admitidos = set(parquet.FORMAS["estado_contrato"].split("|"))
    assert len(conocidos) == 9
    assert admitidos - conocidos == {"Prorrogado", "Cancelado", "Borrador"}
    assert conocidos <= admitidos


def test_un_nombre_que_se_muestra_y_lleva_alguien_protegido_es_una_fuga(tmp_path):
    """Aunque el nombre sea el de una empresa: si alguien protegido lo lleva, no puede salir."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(
        _base(carpeta),
        """
        INSERT INTO main.int_contratos__proveedor VALUES ('PROVEEDOR FICTICIO S.A.S.', NULL, true);
        UPDATE main.dim_proveedor SET proveedor_nombre_publico = 'Proveedor Ficticio S.A.S.';
        """,
    )
    with pytest.raises(ErrorDeExportacion, match=r"dim_proveedor\.proveedor_nombre_publico"):
        exportar(base, carpeta / "export")


@pytest.mark.parametrize("texto", ["Persona Ficticia Uno", "Animales de granja"])
def test_un_texto_publico_solo_lo_es_en_su_columna(tmp_path, texto):
    """Una ciudad o una clase se pueden llamar como alguien protegido; un tipo de contrato, no."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(
        _base(carpeta),
        f"""
        INSERT INTO main.int_contratos__proveedor VALUES ('Animales de granja', NULL, true);
        UPDATE main.dim_entidad SET ciudad = 'Persona Ficticia Uno';
        UPDATE main.dim_categoria SET nombre_clase = 'Animales de granja';
        UPDATE main.fct_contratos SET tipo_de_contrato = '{texto}';
        """,
    )
    with pytest.raises(ErrorDeExportacion, match=r"fct_contratos\.tipo_de_contrato"):
        exportar(base, carpeta / "export")


def test_lo_que_se_publica_hoy_pasa_la_guarda(tmp_path):
    """Las formas que trae la fuente, como los dos enlaces de SECOP II y la etiqueta de un
    protegido, y las reglas de verdad: sus enlaces traen números de seis cifras."""
    carpeta = _carpeta(tmp_path)
    clave = "0123456789abcdef" * 2
    aviso = "noticeUID=CO1.NTC.1&isFromPublicArea=True&isModal=true&asPopupView=true"
    base = _cambiar(
        _base(carpeta),
        f"""
        UPDATE main.fct_contratos SET
            id_contrato = 'CO1.PCCNTR.1',
            url_proceso = '{SECOP}/OpportunityDetail/Index?{aviso}',
            proveedor_key = '{clave}',
            entidad_key = '-1',
            tipo_de_contrato = 'Prestación de servicios',
            metodo_valor_inicial = 'primera versión',
            metodo_plazo_inicial = NULL;
        INSERT INTO main.fct_contratos BY NAME
            SELECT * REPLACE (
                'CO1.PCCNTR.2' AS id_contrato,
                '{SECOP}/ContractNoticeManagement/Index?currentLanguage=es-CO&Page=login'
                || '&Country=CO&SkinName=CCE' AS url_proceso
            ) FROM main.fct_contratos;
        UPDATE main.fct_modificaciones SET
            id_contrato = 'CO1.PCCNTR.1', identificador_modificacion = 'CO1.CTRMOD.1';
        UPDATE main.dim_proveedor SET
            proveedor_key = '{clave}',
            proveedor_nombre_publico = 'Persona natural · 0123456789',
            tipo_proveedor = 'Persona natural';
        DELETE FROM main.dim_regla;
        INSERT INTO main.dim_regla SELECT regla || '-' || version, * FROM main.reglas_alerta;
        UPDATE main.fct_alertas SET
            id_contrato = 'CO1.PCCNTR.1',
            regla_key = 'R03-1',
            explicacion = 'Solo se presentó un proveedor, en un proceso abierto a competencia.';
        """,
    )
    assert len(exportar(base, carpeta / "export")) == len(EXPORTABLES)


def test_un_dato_que_tambien_es_publico_no_es_una_fuga(tmp_path):
    """Hay entidades que también son proveedoras, y en la fuente hay 52 personas con el nombre
    «Persona natural». Un documento de seis dígitos puede ser igual al código de una clase, y un
    nombre, a lo que dice una regla."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(
        _base(carpeta),
        """
        INSERT INTO main.int_contratos__proveedor VALUES
            ('Alcaldía Ficticia', '890000001', true),
            ('PERSONA NATURAL', '1000000002', true),
            ('Sin Información', '1000000003', true),
            ('Animales de granja', '101015', true),
            ('De la', '1000000004', true),
            ('Un Solo Oferente', '1000000005', true),
            ('Contrato de Alto Valor', '1000000006', true);
        DELETE FROM main.dim_regla;
        INSERT INTO main.dim_regla SELECT regla || '-' || version, * FROM main.reglas_alerta;
        UPDATE main.dim_categoria SET clase = '101015', nombre_clase = 'Animales de granja';
        UPDATE main.dim_entidad
        SET nombre_entidad = 'ALCALDIA FICTICIA', nit_entidad = '890000001';
        UPDATE main.dim_proveedor
        SET proveedor_nombre_publico = 'Proveedor de la Loma S.A.S.',
            tipo_proveedor = 'Persona natural';
        """,
    )
    assert len(exportar(base, carpeta / "export")) == len(EXPORTABLES)


def test_un_nombre_sin_letras_ni_numeros_no_es_una_fuga(tmp_path):
    """Alguien protegido se llama «...»: no se confunde con otro texto que solo trae signos."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(
        _base(carpeta),
        """
        INSERT INTO main.int_contratos__proveedor VALUES ('...', '1000000002', true);
        UPDATE main.dim_entidad SET sector = '-';
        """,
    )
    assert len(exportar(base, carpeta / "export")) == len(EXPORTABLES)


def test_ningun_parquet_trae_a_una_persona_protegida(build_sintetico, tmp_path):
    """Sobre lo que deja dbt: ni como celda completa ni dentro de otro texto."""
    resumen = exportar(build_sintetico.warehouse, tmp_path / "export")
    with duckdb.connect(str(build_sintetico.warehouse), read_only=True) as con:
        protegidos = {
            valor.lower()
            for (valor,) in con.execute(
                "SELECT nombre FROM main.int_contratos__proveedor "
                "WHERE protegido AND nombre IS NOT NULL UNION "
                "SELECT documento FROM main.int_contratos__proveedor "
                "WHERE protegido AND documento IS NOT NULL"
            ).fetchall()
        }
    assert "persona ficticia uno" in protegidos
    celdas = {
        str(celda).lower()
        for tabla in resumen
        for fila in _leer(tabla.archivo)[1]
        for celda in fila
    }
    assert "proveedor ficticio s.a.s." in celdas
    assert [celda for celda in celdas if any(privado in celda for privado in protegidos)] == []


def test_columna_no_declarada_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    archivo = salida / "mart_contratos_mensual.parquet"
    previo = archivo.read_bytes()

    con_documento = {**COLUMNAS, "documento_proveedor": "VARCHAR"}
    filas = [(*fila, "1000000001") for fila in FILAS]
    otra = _base(carpeta, filas=filas, columnas=con_documento, nombre="otra.duckdb")
    with pytest.raises(ErrorDeExportacion, match="documento_proveedor"):
        exportar(otra, salida)
    assert archivo.read_bytes() == previo
    assert sorted(ruta.name for ruta in salida.iterdir()) == ARCHIVOS


def test_columna_que_falta_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    sin_valor = {c: t for c, t in COLUMNAS.items() if c != "valor_contratos"}
    filas = [(*fila[:4], fila[5]) for fila in FILAS]
    with pytest.raises(ErrorDeExportacion, match="valor_contratos"):
        exportar(_base(carpeta, filas=filas, columnas=sin_valor), carpeta / "export")
    assert not (carpeta / "export" / "mart_contratos_mensual.parquet").exists()


def test_tipo_distinto_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    con_double = {**COLUMNAS, "valor_contratos": "DOUBLE"}
    with pytest.raises(ErrorDeExportacion, match=r"valor_contratos.*DOUBLE.*DECIMAL\(18,2\)"):
        exportar(_base(carpeta, columnas=con_double), carpeta / "export")
    assert not (carpeta / "export" / "mart_contratos_mensual.parquet").exists()


def test_sin_el_mart_falla_con_mensaje(tmp_path):
    carpeta = _carpeta(tmp_path)
    base = carpeta / "radar.duckdb"
    carpeta.mkdir()
    with duckdb.connect(str(base)) as con:
        con.execute("CREATE TABLE main.otra (x INTEGER)")
    with pytest.raises(ErrorDeExportacion, match="make build"):
        exportar(base, carpeta / "export")


def test_sin_saber_quien_esta_protegido_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    base = _cambiar(_base(carpeta), "DROP TABLE main.int_contratos__proveedor")
    with pytest.raises(ErrorDeExportacion, match=r"int_contratos__proveedor.*make build"):
        exportar(base, carpeta / "export")
    assert not (carpeta / "export").exists()


def test_mart_vacio_no_se_exporta(tmp_path):
    carpeta = _carpeta(tmp_path)
    with pytest.raises(ErrorDeExportacion, match="vacía"):
        exportar(_base(carpeta, filas=[]), carpeta / "export")
    assert not (carpeta / "export").exists()


@pytest.mark.parametrize("tabla", ["fct_modificaciones", "fct_alertas", "ind_proceso"])
def test_una_foto_a_la_que_le_falta_eso_si_se_exporta(tabla, tmp_path):
    """Pasa con ANIO=2016: su único contrato no ha cambiado, no tiene alertas ni salió de un proceso
    competitivo."""
    carpeta = _carpeta(tmp_path)
    base = _cambiar(_base(carpeta), f"DELETE FROM main.{tabla}")
    filas = {resumen.tabla: resumen.filas for resumen in exportar(base, carpeta / "export")}
    assert [nombre for nombre, cuantas in filas.items() if cuantas == 0] == [tabla]


def test_main_sin_base_sale_con_1(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    codigo = parquet.main(
        ["--base", str(carpeta / "no-existe.duckdb"), "--salida", str(carpeta / "export")]
    )
    assert codigo == 1
    error = capsys.readouterr().err
    assert error.startswith("Error: no existe ")
    assert "make build" in error
    assert not (carpeta / "export").exists()


def test_main_exporta_y_resume(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    assert parquet.main(["--base", str(_base(carpeta)), "--salida", str(salida)]) == 0
    texto = capsys.readouterr().out
    assert "mart_contratos_mensual: 2 filas" in texto
    assert str(salida / "mart_contratos_mensual.parquet") in texto


def test_main_lee_las_carpetas_del_entorno(monkeypatch, tmp_path):
    carpeta = _carpeta(tmp_path)
    # dbt conserva hasta el espacio final del nombre de la base.
    monkeypatch.setenv("RADAR_WAREHOUSE", str(_base(carpeta, nombre="radar.duckdb ")))
    monkeypatch.setenv("RADAR_EXPORT", str(carpeta / "export"))
    assert parquet.main([]) == 0
    assert (carpeta / "export" / "mart_contratos_mensual.parquet").is_file()


def test_las_opciones_mandan_sobre_el_entorno(monkeypatch, tmp_path):
    carpeta = _carpeta(tmp_path)
    monkeypatch.setenv("RADAR_WAREHOUSE", str(carpeta / "no-existe.duckdb"))
    monkeypatch.setenv("RADAR_EXPORT", str(carpeta / "no se usa"))
    salida = carpeta / "export"
    assert parquet.main(["--base", str(_base(carpeta)), "--salida", str(salida)]) == 0
    assert (salida / "mart_contratos_mensual.parquet").is_file()
    assert not (carpeta / "no se usa").exists()


@pytest.mark.parametrize("valor", [None, ""])
def test_sin_variables_usa_las_carpetas_de_data(monkeypatch, tmp_path, valor):
    if valor is not None:
        for variable in ("RADAR_WAREHOUSE", "RADAR_EXPORT"):
            monkeypatch.setenv(variable, valor)
    datos = Path(__file__).resolve().parents[1] / "data"
    assert (datos / "warehouse" / "radar.duckdb", datos / "export") == RUTAS
    _base(tmp_path / "data")
    assert parquet.main([]) == 0
    assert (tmp_path / "data" / "export" / "mart_contratos_mensual.parquet").is_file()


def test_un_error_de_duckdb_no_muestra_el_dato(tmp_path, capsys):
    """El registro de la corrida es público, y DuckDB escribe el valor que no pudo convertir."""
    carpeta = _carpeta(tmp_path)
    columnas = ", ".join(
        f"CAST('Persona Ficticia Uno' AS {tipo}) AS {nombre}" for nombre, tipo in COLUMNAS.items()
    )
    base = _cambiar(
        _base(carpeta),
        "DROP TABLE main.mart_contratos_mensual; "
        f"CREATE VIEW main.mart_contratos_mensual AS SELECT {columnas}",
    )
    with pytest.raises(duckdb.ConversionException, match="Persona Ficticia Uno"):
        exportar(base, carpeta / "export")
    assert parquet.main(["--base", str(base), "--salida", str(carpeta / "export")]) == 1
    salida = capsys.readouterr()
    assert salida.err.startswith("Error: ") and "ConversionException" in salida.err
    assert "Persona" not in salida.out + salida.err


def test_main_con_un_mart_que_no_cumple_sale_con_1(tmp_path, capsys):
    carpeta = _carpeta(tmp_path)
    base = _base(carpeta, columnas={**COLUMNAS, "valor_contratos": "DOUBLE"})
    assert parquet.main(["--base", str(base), "--salida", str(carpeta / "export")]) == 1
    assert capsys.readouterr().err.startswith("Error: ")


def test_reexportar_reemplaza_el_archivo(tmp_path):
    carpeta = _carpeta(tmp_path)
    salida = carpeta / "export"
    exportar(_base(carpeta), salida)
    otras = [(date(2025, 1, 1), "Atlántico", "Mínima cuantía", 7, Decimal("70.00"), DIA)]
    exportar(_base(carpeta, filas=otras, nombre="otra.duckdb"), salida)
    assert _leer(salida / "mart_contratos_mensual.parquet")[1] == otras


def test_la_relectura_detecta_un_parquet_distinto_de_la_tabla(tmp_path):
    # La guarda contra un archivo escrito a medias o distinto: una fila de más la hace fallar.
    carpeta = _carpeta(tmp_path)
    base = _base(carpeta)
    archivo = carpeta / "distinto.parquet"
    columnas = ", ".join(COLUMNAS)
    consulta = f"SELECT {columnas} FROM main.mart_contratos_mensual"
    with duckdb.connect(str(base)) as con:
        con.execute(
            f"COPY ({consulta} UNION ALL {consulta} LIMIT 3) TO ? (FORMAT parquet)", [str(archivo)]
        )
        with pytest.raises(ErrorDeExportacion, match="no coincide"):
            parquet._verificar(con, consulta, columnas, archivo)
