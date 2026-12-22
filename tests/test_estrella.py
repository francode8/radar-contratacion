"""El modelo en estrella: a quién se protege, qué es cada fila y que ningún contrato se pierda.

Los casos que solo importan aquí se arman en este archivo. La muestra de ``muestra_sintetica.py``
sirve para ver la estrella completa, con todas sus pruebas de dbt.
"""

from collections.abc import Callable
from datetime import date
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import contrato, escribir_raw, proveedor

SAS = "Sociedad por acciones simplificada"
JURIDICA, NATURAL = "Persona jurídica", "Persona natural"
CONSORCIO, SIN_CLASIFICAR = "Consorcio o unión temporal", "Sin clasificar"
CEDULA = "Cédula de Ciudadanía"
DIMENSIONES = ("entidad", "proveedor", "modalidad", "categoria", "fecha")

# caso → (tipo en el registro, tipo de documento, documento, es_grupo, tipo de proveedor esperado).
# Cada uno es un proveedor distinto, con su código y su nombre. Solo el primero muestra el nombre.
QUIEN_ES = {
    "empresa con NIT": (SAS, "NIT", "900000001", "No", JURIDICA),
    "empresa con cédula": (SAS, CEDULA, "10000002", "No", NATURAL),
    "un NIT que es una cédula": (SAS, "NIT", "1000000003", "No", SIN_CLASIFICAR),
    "empresa sin documento": (SAS, "No Definido", "No Definido", "No", SIN_CLASIFICAR),
    "empresa marcada como grupo": (SAS, "NIT", "900000004", "Si", CONSORCIO),
    "no dice si es un grupo": (SAS, "NIT", "900000005", "No Definido", SIN_CLASIFICAR),
    "otro": ("Otro", "NIT", "900000006", "No", SIN_CLASIFICAR),
    "otro con cédula": ("Otro", CEDULA, "10000007", "No", NATURAL),
    "una cédula que es un NIT": ("Otro", CEDULA, "900000008", "No", SIN_CLASIFICAR),
    "unipersonal": ("Empresa unipersonal colombiana", "NIT", "900000009", "No", SIN_CLASIFICAR),
    "consorcio": ("Consorcio", "NIT", "900000010", "No", CONSORCIO),
    "consorcio con cédula": ("Consorcio", CEDULA, "10000011", "No", SIN_CLASIFICAR),
    "persona con NIT": ("Persona Natural colombiana", "NIT", "900000012", "No", NATURAL),
    "sin registro": (None, "NIT", "900000013", "No", SIN_CLASIFICAR),
    "tipo nuevo": ("Un tipo nuevo", "NIT", "900000014", "No", SIN_CLASIFICAR),
    "documento nuevo": ("Otro", "Un documento nuevo", "10000015", "No", SIN_CLASIFICAR),
}


def _consultar(warehouse: Path, sql: str) -> list[tuple]:
    with duckdb.connect(str(warehouse), read_only=True) as con:
        return con.execute(sql).fetchall()


def _de(numero: int, codigo: int, tipo: str, documento: str, nombre: str, **cambios) -> dict:
    """``contrato(numero)`` con el proveedor de ese código, documento y nombre."""
    return contrato(
        numero,
        codigo_proveedor=str(700_000_000 + codigo),
        tipodocproveedor=tipo,
        documento_proveedor=documento,
        proveedor_adjudicado=nombre,
        **cambios,
    )


@pytest.fixture(scope="module")
def proveedores(correr_dbt, tmp_path_factory) -> Callable[..., dict[int, tuple]]:
    """Los proveedores de cada caso: ``proveedores(desde, hasta)`` da los de esos contratos.

    Para cada contrato, ``(proveedor_key, nombre público, tipo, protegido)``.
    """
    contratos, registro = [], []
    for numero, (tipo, tipo_documento, documento, es_grupo, _) in enumerate(QUIEN_ES.values(), 101):
        nombre = f"Nombre Ficticio {numero}"
        contratos.append(_de(numero, numero, tipo_documento, documento, nombre, es_grupo=es_grupo))
        if tipo:
            registro.append(proveedor(numero, tipo_empresa=tipo))

    contratos += [
        # Una empresa con un contrato limpio y otro que dice ser de un grupo.
        _de(201, 201, "NIT", "900000201", "Empresa Dudosa S.A.S."),
        _de(202, 201, "NIT", "900000201", "Empresa Dudosa S.A.S.", es_grupo="Si"),
        # El mismo documento con dos códigos y dos tipos.
        _de(301, 301, CEDULA, "1000000301", "Persona Ficticia"),
        _de(302, 302, "NIT", "1000000301", "Persona Ficticia"),
        # El mismo relleno en el documento de dos proveedores distintos.
        _de(303, 303, "NIT", "999999999", "Empresa Ficticia Tres"),
        _de(304, 304, "NIT", "999999999", "Empresa Ficticia Cuatro"),
        # Sin documento, dos contratos del mismo código; y un documento igual a ese código.
        _de(305, 305, "NIT", "No Definido", "Empresa Ficticia Cinco"),
        _de(306, 305, "No Definido", "No Definido", "Empresa Ficticia Cinco"),
        _de(307, 307, CEDULA, "700000305", "Persona Ficticia Siete"),
        # Ni documento ni código.
        contrato(
            308, tipodocproveedor=None, documento_proveedor=None, codigo_proveedor="No Definido"
        ),
        # Una empresa que cambió de nombre. El contrato sin firma no tiene fecha, y al más
        # reciente le falta el nombre.
        _de(401, 401, "NIT", "900000401", "Nombre Viejo", fecha_de_firma="2024-01-02"),
        _de(402, 401, "NIT", "900000401", "Nombre Nuevo", fecha_de_firma="2025-06-07"),
        _de(403, 401, "NIT", "900000401", "Nombre Sin Firma", fecha_de_firma=None),
        _de(404, 401, "NIT", "900000401", "No Definido", fecha_de_firma="2025-07-08"),
        # Una empresa que nunca trae su nombre.
        _de(405, 405, "NIT", "900000405", "No Definido"),
    ]
    empresas = (201, 303, 304, 305, 401, 405)
    registro += [proveedor(numero, tipo_empresa=SAS) for numero in empresas]
    registro += [proveedor(numero) for numero in (301, 302, 307)]

    carpeta = tmp_path_factory.mktemp("proveedores")
    warehouse = carpeta / "radar.duckdb"
    escribir_raw(carpeta / "raw", {"contratos": contratos, "proveedores": registro})
    # Con sus pruebas, menos las que necesitan modelos que aquí no se construyen.
    seleccion = ("--select", "+dim_proveedor", "--indirect-selection", "cautious")
    resultado = correr_dbt(carpeta / "raw", warehouse, "build", *seleccion)
    assert resultado.success, resultado.exception

    def _de_los_contratos(desde: int, hasta: int) -> dict[int, tuple]:
        filas = _consultar(
            warehouse,
            "SELECT right(id_contrato, 3)::int, proveedor_key, proveedor_nombre_publico, "
            "dim.tipo_proveedor, dim.protegido "
            "FROM main.int_contratos__proveedor JOIN main.dim_proveedor dim USING (proveedor_key) "
            f"WHERE right(id_contrato, 3)::int BETWEEN {desde} AND {hasta} ORDER BY 1",
        )
        return {numero: resto for numero, *resto in filas}

    _de_los_contratos.warehouse = warehouse
    return _de_los_contratos


def test_quien_muestra_su_nombre(proveedores):
    """Hace falta todo: un tipo de la lista, un NIT de empresa y no ser un grupo."""
    filas = proveedores(101, 100 + len(QUIEN_ES))
    con_nombre = {
        caso
        for caso, (numero, (_, publico, _, _)) in zip(QUIEN_ES, filas.items(), strict=True)
        if publico == f"Nombre Ficticio {numero}"
    }
    assert con_nombre == {"empresa con NIT"}
    protegidos = {
        caso: protegido for caso, (*_, protegido) in zip(QUIEN_ES, filas.values(), strict=True)
    }
    assert protegidos == {caso: caso not in con_nombre for caso in QUIEN_ES}


def test_el_tipo_no_afirma_lo_que_no_se_sabe(proveedores):
    """Sin una señal clara, o con dos que se contradicen, no se dice que es una persona."""
    filas = proveedores(101, 100 + len(QUIEN_ES))
    tipos = {caso: tipo for caso, (_, _, tipo, _) in zip(QUIEN_ES, filas.values(), strict=True)}
    assert tipos == {caso: esperado for caso, (*_, esperado) in QUIEN_ES.items()}


def test_una_duda_protege_todos_los_contratos_del_proveedor(proveedores):
    limpio, dudoso = proveedores(201, 202).values()
    assert limpio == dudoso
    _, publico, tipo, protegido = limpio
    assert (tipo, protegido) == (CONSORCIO, True)
    assert "Dudosa" not in publico


def test_un_tipo_de_empresa_nuevo_queda_protegido_y_avisa(proveedores, build_sintetico):
    numero = 101 + list(QUIEN_ES).index("tipo nuevo")
    ((_, publico, _, protegido),) = proveedores(numero, numero).values()
    assert protegido
    assert "Nombre Ficticio" not in publico
    assert build_sintetico.estados["proveedores_tipo_conocido"] == "warn"


def test_un_documento_es_un_proveedor(proveedores):
    claves = {numero: clave for numero, (clave, *_) in proveedores(301, 308).items()}
    assert claves[301] == claves[302]
    assert claves[305] == claves[306]
    # El relleno no junta a dos proveedores, y un código no se confunde con un documento.
    assert len(set(claves.values())) == len(claves) - 2
    assert claves[308] == "-1"


def test_sin_documento_ni_codigo_no_hay_informacion(proveedores):
    assert proveedores(308, 308) == {308: ["-1", "Sin información", "Sin información", True]}
    assert _consultar(
        proveedores.warehouse, "SELECT count(*) FROM main.dim_proveedor WHERE proveedor_key = '-1'"
    ) == [(1,)]


def test_la_etiqueta_protegida_no_se_repite_ni_trae_datos(proveedores):
    filas = _consultar(
        proveedores.warehouse,
        "SELECT proveedor_key, proveedor_nombre_publico, tipo_proveedor FROM main.dim_proveedor "
        "WHERE protegido AND proveedor_key <> '-1'",
    )
    etiquetas = [etiqueta for _, etiqueta, _ in filas]
    assert etiquetas == [f"{tipo} · {clave[:10].upper()}" for clave, _, tipo in filas]
    assert len(set(etiquetas)) == len(etiquetas) > 10
    personales = _consultar(
        proveedores.warehouse,
        "SELECT documento, nombre FROM main.int_contratos__proveedor WHERE protegido",
    )
    escritos = {valor for fila in personales for valor in fila if valor}
    todo = _consultar(proveedores.warehouse, "SELECT * FROM main.dim_proveedor")
    assert not [celda for fila in todo for celda in fila if any(x in str(celda) for x in escritos)]


def test_queda_el_nombre_del_contrato_mas_reciente(proveedores):
    nombres = {publico for _, publico, *_ in proveedores(401, 404).values()}
    assert nombres == {"Nombre Nuevo"}


def test_una_empresa_sin_nombre_lleva_etiqueta(proveedores):
    ((clave, *resto),) = proveedores(405, 405).values()
    assert resto == [f"{JURIDICA} · {clave[:10].upper()}", JURIDICA, False]


@pytest.fixture(scope="module")
def dimensiones(correr_dbt, tmp_path_factory) -> tuple[Path, dict[str, str]]:
    """Entidades que cambian y clases sin nombre: la base y el estado de cada prueba de dbt."""
    contratos = [
        contrato(1, nombre_entidad="ENTIDAD VIEJA", fecha_de_firma="2024-01-02"),
        contrato(2, nombre_entidad="ENTIDAD NUEVA", fecha_de_firma="2025-01-02"),
        contrato(3, nombre_entidad="ENTIDAD NUEVA", fecha_de_firma="2025-06-07", ciudad=""),
        contrato(4, nombre_entidad="ENTIDAD VIEJA", fecha_de_firma=None),
        # El mismo NIT con otro código es otra entidad. Nunca trae su ciudad.
        contrato(5, codigo_entidad="70000005", nombre_entidad="UNA SEDE", ciudad="No Definido"),
        # Sin código no se sabe cuál es. Su clase no está en el seed, y la familia de esa clase, sí.
        contrato(
            6,
            codigo_entidad="No Definido",
            nombre_entidad="SIN CÓDIGO",
            codigo_de_categoria_principal="V1.80119900",
        ),
    ]
    carpeta = tmp_path_factory.mktemp("dimensiones")
    warehouse = carpeta / "radar.duckdb"
    escribir_raw(carpeta / "raw", {"contratos": contratos})
    modelos = ("+dim_entidad", "+dim_modalidad", "+dim_categoria")
    seleccion = ("--select", *modelos, "--indirect-selection", "cautious")
    resultado = correr_dbt(carpeta / "raw", warehouse, "build", *seleccion)
    assert resultado.success, resultado.exception
    return warehouse, {r.node.name: str(r.status) for r in resultado.result}


@pytest.mark.parametrize("dimension", DIMENSIONES)
def test_cada_dimension_tiene_su_fila_sin_informacion(build_sintetico, dimension):
    """Un contrato al que le falta el dato apunta a esa fila, y no se pierde al unir."""
    filas = _consultar(
        build_sintetico.warehouse,
        f"SELECT * FROM main.dim_{dimension} WHERE {dimension}_key::varchar = '-1'",
    )
    assert len(filas) == 1
    assert "Sin información" in filas[0]


def test_el_calendario(build_sintetico):
    def dias(donde: str) -> int:
        ((cuantos,),) = _consultar(
            build_sintetico.warehouse, f"SELECT count(*) FROM main.dim_fecha WHERE {donde}"
        )
        return cuantos

    assert dias("fecha IS NOT NULL") == (date(2027, 12, 31) - date(2014, 12, 31)).days == 4748
    assert dias("fecha IS NULL") == 2
    assert dias("es_festivo") == 234
    assert dias("es_cierre_vigencia") == 13 * 31
    # Los días de lunes a viernes de 2026 son 261; 18 de ellos son festivos.
    assert dias("anio = 2026 AND dia_semana <= 5") == 261
    entre_semana = dias("anio = 2026 AND es_festivo AND dia_semana <= 5")
    assert dias("anio = 2026 AND es_dia_habil") == 261 - entre_semana
    assert dias("es_dia_habil AND (es_festivo OR nombre_dia IN ('sábado', 'domingo'))") == 0


def test_cada_dia_del_calendario(build_sintetico):
    """Junio de 2026: un domingo de segunda vuelta, el último día de la Ley de Garantías."""
    filas = _consultar(
        build_sintetico.warehouse,
        "SELECT * EXCLUDE (fecha) FROM main.dim_fecha "
        "WHERE fecha_key IN (20260619, 20260620, 20260621, 20260622, 20260629) ORDER BY 1",
    )
    comun = (2026, 2, 6, "junio")
    assert filas == [
        (20260619, *comun, 5, "viernes", False, None, True, False, True, True),
        (20260620, *comun, 6, "sábado", False, None, False, False, True, True),
        (20260621, *comun, 7, "domingo", False, None, False, False, True, True),
        (20260622, *comun, 1, "lunes", False, None, True, False, False, False),
        (20260629, *comun, 1, "lunes", True, "San Pedro y San Pablo", False, False, False, False),
    ]


def test_la_clave_de_una_fecha(correr_dbt, tmp_path):
    fechas = {
        "null": -1,
        "timestamp '2014-12-31 23:59:59'": -2,
        "timestamp '2015-01-01 00:00:00'": 20150101,
        "timestamp '2027-12-31 23:59:59'": 20271231,
        "date '2028-01-01'": -2,
    }
    columnas = ", ".join(f'{{{{ fecha_key("{f}") }}}} as c{i}' for i, f in enumerate(fechas))
    resultado = correr_dbt(
        tmp_path / "raw", tmp_path / "radar.duckdb", "show", "--inline", f"select {columnas}"
    )
    assert resultado.success, resultado.exception
    (fila,) = resultado.result.results[0].agate_table.rows
    assert [int(clave) for clave in fila] == list(fechas.values())


def test_una_entidad_que_cambia_avisa_y_deja_el_dato_mas_reciente(dimensiones):
    warehouse, estados = dimensiones
    assert estados["entidades_sin_cambios"] == "warn"
    assert _consultar(
        warehouse,
        "SELECT nit_entidad, codigo_entidad, nombre_entidad, ciudad FROM main.dim_entidad "
        "WHERE entidad_key <> '-1' ORDER BY codigo_entidad",
    ) == [
        ("890000001", "70000001", "ENTIDAD NUEVA", "Barranquilla"),
        ("890000001", "70000005", "UNA SEDE", "Sin información"),
    ]


def test_una_clase_sin_nombre_conserva_su_familia(dimensiones, build_sintetico):
    warehouse, _ = dimensiones
    columnas = "nombre_clase, familia, nombre_familia, grupo, nombre_grupo"

    def clase(base: Path, codigo: str) -> list[tuple]:
        return _consultar(
            base, f"SELECT {columnas} FROM main.dim_categoria WHERE clase = '{codigo}'"
        )

    ((_, *familia),) = clase(warehouse, "801116")
    assert clase(warehouse, "801199") == [("Sin nombre", *familia)]
    # Si tampoco se conoce la familia, queda el código.
    assert clase(build_sintetico.warehouse, "999999") == [
        ("Sin nombre", "9999", "Sin nombre", "Sin nombre", "Sin nombre")
    ]


def test_una_modalidad_nueva_queda_sin_clasificar(build_sintetico):
    assert _consultar(
        build_sintetico.warehouse,
        "SELECT grupo_modalidad, count(*) FROM main.dim_modalidad GROUP BY ALL ORDER BY ALL",
    ) == [
        ("Competitiva", 7),
        ("Directa", 2),
        ("Otra", 2),
        ("Régimen especial", 2),
        ("Sin clasificar", 1),
        ("Sin información", 1),
    ]
