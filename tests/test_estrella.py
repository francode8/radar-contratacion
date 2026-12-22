"""El modelo en estrella: a quién se protege, qué es cada fila y que ningún contrato se pierda.

Los casos que solo importan aquí se arman en este archivo. La muestra de ``muestra_sintetica.py``
sirve para ver la estrella completa, con todas sus pruebas de dbt.
"""

import shutil
from collections.abc import Callable
from datetime import date
from hashlib import md5
from pathlib import Path

import duckdb
import pytest

from muestra_sintetica import (
    MUESTRA,
    adicion,
    contrato,
    escribir_raw,
    modificacion,
    proceso,
    proveedor,
)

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
    "empresa con un NIT que dice ser cédula": (SAS, CEDULA, "900000016", "No", SIN_CLASIFICAR),
    "un NIT que no es de empresa": (SAS, "NIT", "710000017", "No", SIN_CLASIFICAR),
}

# nombre → tipo de proveedor esperado. Son empresas que cumplen todo lo demás: solo las que quedan
# como persona jurídica muestran su nombre.
NOMBRES = {
    "Consorcio Vial Ficticio": CONSORCIO,
    "UNIÓN  TEMPORAL Ficticia": CONSORCIO,
    "U.T. Ficticia 2025": CONSORCIO,
    "ventas@ficticia.example": SIN_CLASIFICAR,
    "Ficticia 10.000.501 S.A.S.": SIN_CLASIFICAR,
    # Seis dígitos ya pueden ser un documento; cinco, no.
    "Ficticia 100.501 S.A.S.": SIN_CLASIFICAR,
    "Ficticia 10.501 S.A.S.": JURIDICA,
    # Todas sus palabras son de nombres de personas, o no las lleva nadie más.
    "Inventada Ficticia": SIN_CLASIFICAR,
    "Persona Ficticia Rarísima": SIN_CLASIFICAR,
    # «Nueve» la lleva una persona por cada tres empresas. «Siete», una por cada cuatro.
    "Inventada Nueve": SIN_CLASIFICAR,
    "Inventada Siete": JURIDICA,
    **dict.fromkeys(("Hotel Nueve", "Grupo Nueve"), JURIDICA),
    **dict.fromkeys(("Siete", "Hotel Siete", "Grupo Siete", "Taller Siete"), JURIDICA),
    # Se llama igual que una empresa protegida.
    "EMPRESA DUDOSA S.A.S": SIN_CLASIFICAR,
    # Ninguna de estas da una duda: «ut» dentro de una palabra, un nombre de persona con la sigla de
    # la sociedad o con una marca, y una sola palabra.
    "Autopartes Utopía S.A.S.": JURIDICA,
    "Persona S.A.S.": JURIDICA,
    "Persona Únicamarca": JURIDICA,
    "Nueve": JURIDICA,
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
        nombre = f"Ficticio{numero}"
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
        _de(309, 309, CEDULA, "10000309", "Persona Inventada Nueve"),
        # Sin registro, y con el mismo número como cédula y como NIT.
        _de(310, 310, CEDULA, "1000000310", "Ficticio310"),
        _de(311, 310, "NIT", "1000000310", "Ficticio310"),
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
        *(
            _de(numero, numero, "NIT", f"900000{numero}", nombre)
            for numero, nombre in enumerate(NOMBRES, 501)
        ),
        # Una empresa con dos nombres: uno es el de una protegida, y el otro, el de una tercera.
        _de(601, 601, "NIT", "900000601", "Empresa Dudosa S.A.S."),
        _de(602, 601, "NIT", "900000601", "Razón Social Nueva"),
        _de(603, 603, "NIT", "900000603", "RAZON SOCIAL NUEVA"),
    ]
    empresas = (201, 303, 304, 305, 401, 405, *range(501, 501 + len(NOMBRES)), 601, 603)
    registro += [proveedor(numero, tipo_empresa=SAS) for numero in empresas]
    registro += [proveedor(numero) for numero in (301, 302, 307, 309)]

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
        if publico == f"Ficticio{numero}"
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
    # Tampoco si un contrato dice que es una cédula y otro, que es un NIT.
    assert [tipo for _, _, tipo, _ in proveedores(310, 311).values()] == [SIN_CLASIFICAR] * 2


def test_una_duda_protege_todos_los_contratos_del_proveedor(proveedores):
    limpio, dudoso = proveedores(201, 202).values()
    assert limpio == dudoso
    _, publico, tipo, protegido = limpio
    assert (tipo, protegido) == (CONSORCIO, True)
    assert "Dudosa" not in publico


def test_el_nombre_tambien_cuenta(proveedores):
    """Un consorcio, un correo, un número largo o el nombre de una persona no se muestran."""
    filas = proveedores(501, 500 + len(NOMBRES)).values()
    tipos = {nombre: tipo for nombre, (_, _, tipo, _) in zip(NOMBRES, filas, strict=True)}
    assert tipos == NOMBRES
    for nombre, (_, publico, tipo, protegido) in zip(NOMBRES, filas, strict=True):
        assert protegido == (tipo != JURIDICA)
        assert (publico == nombre) == (tipo == JURIDICA)


def test_no_se_muestra_un_nombre_que_tambien_lleva_alguien_protegido(proveedores):
    """Tampoco los demás nombres de esa empresa, aunque los lleve una tercera."""
    protegidos = {numero: protegido for numero, (*_, protegido) in proveedores(601, 603).items()}
    assert protegidos == {601: True, 602: True, 603: True}


def test_un_tipo_de_empresa_nuevo_queda_protegido_y_avisa(proveedores, build_sintetico):
    numero = 101 + list(QUIEN_ES).index("tipo nuevo")
    ((_, publico, _, protegido),) = proveedores(numero, numero).values()
    assert protegido
    assert "Ficticio" not in publico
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


def test_la_ley_de_garantias_restringe_dos_cosas(build_sintetico):
    """Los convenios, desde antes que la contratación directa, y son los únicos en las locales."""
    assert _consultar(
        build_sintetico.warehouse,
        "SELECT fecha_key, ley_garantias_directa, ley_garantias_convenios FROM main.dim_fecha "
        "WHERE fecha_key IN (20251107, 20251108, 20260130, 20260131, 20271031) ORDER BY 1",
    ) == [
        (20251107, False, False),
        (20251108, False, True),
        (20260130, False, True),
        (20260131, True, True),
        (20271031, False, True),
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


@pytest.mark.parametrize(
    ("dimension", "natural"),
    [
        # Sin el separador, un NIT 12 con el código 3 sería igual a un NIT 1 con el código 23.
        ("entidad", "nit_entidad || '|' || codigo_entidad"),
        ("modalidad", "modalidad"),
        ("categoria", "clase"),
    ],
)
def test_la_clave_sale_solo_de_la_clave_natural(dimensiones, dimension, natural):
    """No cambia de un build a otro: la F6 compara una semana con la anterior."""
    warehouse, _ = dimensiones
    filas = _consultar(
        warehouse,
        f"SELECT {dimension}_key, {natural} FROM main.dim_{dimension} "
        f"WHERE {dimension}_key <> '-1'",
    )
    assert filas
    assert [clave for clave, _ in filas] == [md5(dato.encode()).hexdigest() for _, dato in filas]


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


def _version(numero: int, del_contrato: int, aprobada: str, **cambios: str) -> dict[str, str]:
    """Una modificación publicada. Las fechas van en UTC, como en la fuente."""
    return modificacion(
        numero, del_contrato, fecha_de_aprobacion=f"{aprobada}T15:00:00.000", **cambios
    )


@pytest.fixture(scope="module")
def modificados(correr_dbt, tmp_path_factory) -> Callable[[str], list[tuple]]:
    """Contratos que cambiaron, o no, después de firmarse. Devuelve una función que consulta."""
    # El plazo de contrato() va del 5 de marzo al 4 de septiembre de 2025: 183 días.
    prorrogado = {"fecha_de_fin_del_contrato": "2025-12-03T00:00:00.000"}
    contratos = [
        # El valor inicial, por cada método.
        contrato(1),
        contrato(2, valor_del_contrato="130"),
        contrato(3, valor_del_contrato="80"),
        # Dos contratos del mismo proceso, uno con cambios. Y sin precio, y sin proceso.
        contrato(4),
        contrato(5, proceso_de_compra="CO1.BDOS.2000004", urlproceso=""),
        contrato(6),
        contrato(7),
        # Adiciones sin su detalle: una de valor, una que solo cierra el contrato y una sin tipo.
        contrato(8, valor_del_contrato="150"),
        contrato(9),
        contrato(10, proceso_de_compra="CO1.BDOS.2999999"),
        # Sin versiones, pero la fuente dice que le agregaron días.
        contrato(11, dias_adicionados="15"),
        # La primera modificación no cambia el valor: suspende, concluye o reactiva. La del 14 trae
        # un valor imposible, y la del 15 es una cesión, que sí puede cambiarlo.
        contrato(12, valor_del_contrato="130"),
        contrato(13, proceso_de_compra="CO1.BDOS.2999999"),
        contrato(14, valor_del_contrato="100"),
        contrato(15, proceso_de_compra="CO1.BDOS.2999999"),
        # Precios que están a diez veces o más del valor, hacia arriba o hacia abajo.
        *(contrato(numero, valor_del_contrato="100") for numero in (16, 17, 18, 19, 32)),
        # Cinco mil billones de pesos: por diez ya no cabe en DECIMAL(18,2).
        contrato(33, valor_del_contrato="5000000000000000", dias_adicionados="15"),
        contrato(34, valor_del_contrato="0", dias_adicionados="15"),
        contrato(38, valor_del_contrato="100", dias_adicionados="15"),
        # Su primera versión valía 110: el precio se compara con ella, no con el valor de hoy.
        contrato(39, valor_del_contrato="1000"),
        # La primera versión es una suspensión, y hay otra adición sin su detalle.
        *(contrato(numero, valor_del_contrato="130") for numero in (35, 36, 37)),
        # Una adición con el identificador de una modificación de otro contrato.
        contrato(41),
        # Dos prórrogas, de 30 y 60 días. La fuente dice 60, o 0.
        contrato(20, **prorrogado, dias_adicionados="60"),
        contrato(21, **prorrogado, dias_adicionados="0"),
        # Terminó diez días antes.
        contrato(22, fecha_de_fin_del_contrato="2025-08-25T00:00:00.000"),
        # Después de su primera versión, el inicio se corrió diez días.
        contrato(40, fecha_de_inicio_del_contrato="2025-03-15T00:00:00.000"),
        # Plazos que no se pueden evaluar: sin inicio, de cero días y al revés.
        contrato(23, fecha_de_inicio_del_contrato=None),
        contrato(24, fecha_de_fin_del_contrato="2025-03-05T00:00:00.000"),
        contrato(25, fecha_de_fin_del_contrato="2025-03-01T00:00:00.000"),
        # Una modificación que trae días y no es una modificación general: no mueve el fin.
        *(contrato(numero) for numero in (26, 27, 28)),
        # El orden de las versiones, y un valor imposible en medio.
        contrato(30),
        contrato(31, valor_del_contrato="150"),
    ]
    sin_precio = {"precio_base": "0", "valor_total_adjudicacion": "0"}
    procesos = [
        # Muy lejos de lo que vale su contrato, pero ese no cambió: no hace falta.
        proceso(1, precio_base="1000"),
        proceso(2, valor_total_adjudicacion="100", precio_base="90"),
        proceso(3, precio_base="100"),
        proceso(4),
        proceso(6, **sin_precio),
        proceso(8, precio_base="100"),
        proceso(31, precio_base="90"),
        proceso(12, valor_total_adjudicacion="100"),
        proceso(14, precio_base="90"),
        proceso(16, valor_total_adjudicacion="1000", precio_base="90"),
        proceso(17, precio_base="1000"),
        proceso(18, precio_base="10"),
        proceso(19, precio_base="1000"),
        proceso(32, precio_base="999"),
        proceso(33, precio_base="4000000000000000"),
        proceso(34, precio_base="100"),
        proceso(38, valor_total_adjudicacion="10", precio_base="90"),
        proceso(39, precio_base="100"),
        proceso(41, precio_base="14000000"),
        *(proceso(numero, precio_base="90") for numero in (35, 36, 37)),
        *(proceso(numero) for numero in (9, 11, *range(20, 29), 30, 40)),
    ]
    adiciones = [
        adicion(80, del_contrato=8, tipo="Adicion en el valor"),
        adicion(90, del_contrato=9, tipo="Conclusion"),
        adicion(100, del_contrato=10, tipo="No definido"),
        adicion(311, del_contrato=31, tipo="Adicion en el valor"),
        # El identificador coincide, pero es de otro contrato.
        adicion(313, del_contrato=30, tipo="Cesion"),
        adicion(312, del_contrato=41, tipo="Cesion"),
        adicion(120, del_contrato=12, tipo="Suspensión"),
        adicion(121, del_contrato=12, tipo="Adicion en el valor"),
        adicion(130, del_contrato=13, tipo="Conclusion"),
        adicion(140, del_contrato=14, tipo="Reactivación"),
        adicion(150, del_contrato=15, tipo="Cesion"),
        adicion(190, del_contrato=19, tipo="Adicion en el valor"),
        *(
            adicion(10 * numero + orden, del_contrato=numero)
            for numero in (20, 21)
            for orden in (0, 1)
        ),
        # La del 35 se registró antes de aprobarse la primera versión, y la del 36, después. La del
        # 37 solo cierra el contrato.
        *(adicion(10 * numero, numero, tipo="Suspensión") for numero in (35, 36, 37)),
        adicion(351, del_contrato=35, fecharegistro="2025-03-20T15:00:00.000"),
        adicion(361, del_contrato=36, fecharegistro="2025-04-20T15:00:00.000"),
        adicion(371, del_contrato=37, fecharegistro="2025-03-20T15:00:00.000", tipo="Conclusion"),
        adicion(260, del_contrato=26, tipo="Reactivación"),
        adicion(270, del_contrato=27, tipo="Adicion en el valor"),
    ]
    fin = "fecha_fin_contrato"
    modificaciones = [
        *(_version(10 * numero, numero, "2025-04-01") for numero in (4, 6, 7, 13, 15, 22, 40)),
        *(
            _version(10 * numero, numero, "2025-04-01", valor_modificacion=valor)
            for numero, valor in (
                *((2, "130"), (3, "80"), (12, "120"), (14, "287977824202578611")),
                *((16, "100"), (17, "100"), (18, "100"), (32, "100")),
                *((35, "120"), (36, "120"), (37, "120"), (39, "110")),
            )
        ),
        _version(121, 12, "2025-05-01", valor_modificacion="130"),
        *(
            _version(10 * numero, numero, "2025-04-01", dias_extendidos="30")
            for numero in (26, 27, 28)
        ),
        *(
            _version(10 * numero + orden, numero, f"2025-0{5 + orden}-01", **cambio)
            for numero in (20, 21)
            for orden, cambio in enumerate(
                (
                    {"dias_extendidos": "30", fin: "2025-10-04T05:00:00.000"},
                    {"dias_extendidos": "60", fin: "2025-12-03T05:00:00.000"},
                )
            )
        ),
        # Los identificadores van al revés de la aprobación, y la cancelada no cuenta.
        _version(302, 30, "2025-06-10", numero_version="2"),
        _version(301, 30, "2025-07-10", numero_version="3"),
        _version(299, 30, "2025-07-10", numero_version="4"),
        _version(300, 30, "2025-05-10", estado_modificacion="Cancelado"),
        _version(311, 31, "2025-05-01", valor_modificacion="100"),
        _version(312, 31, "2025-06-01", valor_modificacion="287977824202578611"),
        _version(313, 31, "2025-07-01", valor_modificacion="150"),
    ]
    carpeta = tmp_path_factory.mktemp("modificados")
    warehouse = carpeta / "radar.duckdb"
    escribir_raw(
        carpeta / "raw",
        {
            "contratos": contratos,
            "procesos": procesos,
            "adiciones": adiciones,
            "modificaciones": modificaciones,
        },
    )
    seleccion = ("--select", "+fct_modificaciones", "--indirect-selection", "cautious")
    resultado = correr_dbt(carpeta / "raw", warehouse, "build", *seleccion)
    assert resultado.success, resultado.exception
    return lambda sql: _consultar(warehouse, sql)


def _inicial(modificados: Callable, columnas: str, *numeros: int) -> dict[int, tuple]:
    """Las ``columnas`` de ``int_contratos__inicial`` en esos contratos."""
    filas = modificados(
        f"SELECT right(id_contrato, 3)::int AS numero, {columnas} FROM main.int_contratos__inicial "
        f"WHERE numero IN {(*numeros, 0)} ORDER BY numero"
    )
    return {numero: tuple(resto) for numero, *resto in filas}


def test_valor_inicial(modificados):
    columnas = "valor_inicial_estimado, metodo_valor_inicial, valor_adicionado"
    assert _inicial(modificados, columnas, 1, 2, 3, 4, 5, 6, 7) == {
        1: (15_000_000, "sin cambios", 0),
        2: (100, "adjudicado", 30),
        3: (100, "precio base", -20),
        # Los otros dos contratos de su proceso también salieron de ese precio.
        4: (None, None, None),
        5: (15_000_000, "sin cambios", 0),
        6: (None, None, None),
        7: (None, None, None),
    }


def test_una_modificacion_que_no_cambia_el_valor_dice_el_inicial(modificados):
    """El valor de esa primera versión es el de la firma, y vale más que el precio del proceso."""
    columnas = "valor_inicial_estimado, metodo_valor_inicial, valor_adicionado"
    assert _inicial(modificados, columnas, 12, 13, 14, 15, 26) == {
        12: (120, "primera versión", 10),
        13: (15_000_000, "primera versión", 0),
        # No trae un valor posible: queda el precio.
        14: (90, "precio base", 10),
        15: (None, None, None),
        26: (15_000_000, "primera versión", 0),
    }


def test_un_cambio_sin_detalle_antes_de_la_primera_version(modificados):
    """Esa versión ya trae el otro cambio: no dice cuánto valía ni cuánto duraba al firmarse."""
    columnas = "valor_inicial_estimado, metodo_valor_inicial, plazo_inicial_dias, dias_adicionados"
    assert _inicial(modificados, columnas, 35, 36, 37) == {
        35: (90, "precio base", None, None),
        36: (120, "primera versión", 183, 0),
        37: (120, "primera versión", 183, 0),
    }


def test_un_precio_a_diez_veces_o_mas_no_sirve(modificados):
    """No es creíble: hace pensar en un error, como un cero de sobra."""
    columnas = "valor_inicial_estimado, metodo_valor_inicial"
    assert _inicial(modificados, columnas, 16, 17, 18, 19, 32, 33, 34, 38, 39) == {
        # El adjudicado no sirve, pero el precio base sí.
        16: (90, "precio base"),
        17: (None, None),
        18: (None, None),
        # Sin versiones, se compara con el valor actual.
        19: (None, None),
        32: (999, "precio base"),
        33: (4_000_000_000_000_000, "precio base"),
        # Cualquier precio está lejos de un contrato que vale cero.
        34: (None, None),
        38: (90, "precio base"),
        39: (100, "precio base"),
    }


def test_un_precio_que_no_es_creible_se_cuenta_aparte(modificados):
    """N18: no es lo mismo que no tener precio, o que tenerlo sin que haga falta."""
    casos = (1, 2, 3, 4, 6, 7, 12, 16, 17, 18, 19, 32, 33, 34, 38, 39)
    marcas = _inicial(modificados, "precio_no_creible", *casos)
    assert marcas == {caso: (caso in (16, 17, 18, 19, 34, 38),) for caso in casos}


def test_una_adicion_pendiente_no_se_da_por_inicial(modificados):
    """El valor del contrato ya suele traer el cambio, aunque falte su detalle (N08)."""
    columnas = "valor_inicial_estimado, metodo_valor_inicial, metodo_plazo_inicial"
    assert _inicial(modificados, columnas, 8, 9, 10, 11, 41) == {
        8: (100, "precio base", None),
        # Una conclusión solo cierra el contrato.
        9: (15_000_000, "sin cambios", "sin cambios"),
        10: (None, None, None),
        11: (15_000_000, "precio base", None),
        # El detalle que tiene su identificador es de otro contrato.
        41: (14_000_000, "precio base", None),
    }


def test_los_dias_adicionados_suman_todas_las_prorrogas(modificados):
    """La fuente solo trae los de la última modificación, o ninguno."""
    columnas = "plazo_inicial_dias, metodo_plazo_inicial, dias_adicionados, n_modificaciones"
    assert _inicial(modificados, columnas, 1, 20, 21, 22, 40) == {
        1: (183, "sin cambios", 0, 0),
        20: (183, "primera versión", 90, 2),
        21: (183, "primera versión", 90, 2),
        22: (183, "primera versión", -10, 1),
        # El plazo va desde el inicio que tenía entonces.
        40: (183, "primera versión", 0, 1),
    }


def test_solo_una_modificacion_general_mueve_el_fin(modificados):
    """Las demás también traen días, pero el fin queda donde estaba."""
    columnas = "plazo_inicial_dias, metodo_plazo_inicial, dias_adicionados"
    igual = (183, "primera versión", 0)
    assert _inicial(modificados, columnas, 26, 27, 28) == {26: igual, 27: igual, 28: igual}


def test_plazo_inicial_no_evaluable(modificados):
    """Sin inicio, o con cero días o menos, no hay con qué comparar una prórroga."""
    columnas = "plazo_inicial_dias, metodo_plazo_inicial, dias_adicionados"
    assert _inicial(modificados, columnas, 8, 23, 24, 25) == {
        # Aquí tampoco se sabe cuándo terminaba.
        8: (None, None, None),
        23: (None, None, 0),
        24: (None, None, 0),
        25: (None, None, 0),
    }


def test_solo_entran_las_publicadas_y_en_orden_de_aprobacion(modificados):
    assert modificados(
        "SELECT right(identificador_modificacion, 3), orden, fecha_aprobacion_key, "
        "fecha_aprobacion FROM main.fct_modificaciones WHERE id_contrato LIKE '%030' ORDER BY orden"
    ) == [
        ("302", 1, 20250610, date(2025, 6, 10)),
        # Las dos se aprobaron a la vez: decide el número de versión, y no el identificador.
        ("301", 2, 20250710, date(2025, 7, 10)),
        ("299", 3, 20250710, date(2025, 7, 10)),
    ]


def test_un_valor_imposible_queda_nulo_y_marcado(modificados):
    """La versión siguiente se compara con la última que sí trae un valor."""
    assert modificados(
        "SELECT orden, tipo, valor_anterior, valor_version, cambio_valor, valor_imposible "
        "FROM main.fct_modificaciones WHERE id_contrato LIKE '%031' ORDER BY orden"
    ) == [
        (1, "Adicion en el valor", 90, 100, 10, False),
        (2, None, 100, None, None, True),
        (3, None, 100, 150, 50, False),
    ]


def test_fct_modificaciones_tiene_sus_columnas_y_tipos(build_sintetico):
    columnas = _consultar(build_sintetico.warehouse, "DESCRIBE main.fct_modificaciones")
    assert [(nombre, tipo) for nombre, tipo, *_ in columnas] == [
        ("identificador_modificacion", "VARCHAR"),
        ("id_contrato", "VARCHAR"),
        ("fecha_aprobacion_key", "INTEGER"),
        ("fecha_aprobacion", "DATE"),
        ("orden", "INTEGER"),
        ("tipo", "VARCHAR"),
        ("valor_version", "DECIMAL(18,2)"),
        ("valor_anterior", "DECIMAL(18,2)"),
        ("cambio_valor", "DECIMAL(18,2)"),
        ("valor_imposible", "BOOLEAN"),
        ("dias_extendidos", "INTEGER"),
        ("fecha_fin_version", "DATE"),
    ]


LLAVES = {
    "entidad_key": "dim_entidad.entidad_key",
    "proveedor_key": "dim_proveedor.proveedor_key",
    "modalidad_key": "dim_modalidad.modalidad_key",
    "categoria_key": "dim_categoria.categoria_key",
    "fecha_firma_key": "dim_fecha.fecha_key",
    "fecha_inicio_key": "dim_fecha.fecha_key",
    "fecha_fin_key": "dim_fecha.fecha_key",
}


def test_ningun_contrato_se_pierde_ni_se_duplica(build_sintetico):
    """También los que no se han firmado, y al unir cualquier dimensión siguen siendo los mismos."""
    esperados = sorted(fila["id_contrato"] for fila in MUESTRA["contratos"])
    sin_unir = _consultar(build_sintetico.warehouse, "SELECT id_contrato FROM main.fct_contratos")
    assert sorted(id_contrato for (id_contrato,) in sin_unir) == esperados
    for llave, destino in LLAVES.items():
        dimension, clave = destino.split(".")
        unidos = _consultar(
            build_sintetico.warehouse,
            "SELECT id_contrato FROM main.fct_contratos AS hechos "
            f"JOIN main.{dimension} AS dim ON hechos.{llave} = dim.{clave}",
        )
        assert sorted(id_contrato for (id_contrato,) in unidos) == esperados, llave


def _hecho(warehouse: Path, numero: int, columnas: str) -> tuple:
    (fila,) = _consultar(
        warehouse,
        f"SELECT {columnas} FROM main.fct_contratos "
        f"WHERE id_contrato = 'CO1.PCCNTR.{1_000_000 + numero}'",
    )
    return fila


def test_un_contrato_y_todo_lo_que_se_sabe_de_el(build_sintetico):
    columnas = (
        "fecha_firma_key, fecha_inicio_key, fecha_fin_key, fecha_firma, estado_contrato, "
        "tipo_de_contrato, es_prestacion_servicios, valor_contrato, valor_inicial_estimado, "
        "metodo_valor_inicial, valor_adicionado, valor_pagado, plazo_inicial_dias, "
        "metodo_plazo_inicial, dias_adicionados, n_modificaciones, n_oferentes, fecha_extraccion"
    )
    assert _hecho(build_sintetico.warehouse, 6, columnas) == (
        *(20250610, 20250305, 20250904, date(2025, 6, 10), "En ejecución"),
        *("Prestación de servicios", True, 15_000_000, 15_000_000),
        *("sin cambios", 0, 5_000_000, 183, "sin cambios", 0, 0, None, date(2026, 12, 21)),
    )
    # Una licitación con tres ofertas, y cambios que no dejan saber cuánto valía.
    assert _hecho(
        build_sintetico.warehouse,
        2,
        "fecha_firma_key, es_prestacion_servicios, valor_inicial_estimado, valor_adicionado, "
        "n_modificaciones, n_oferentes",
    ) == (20251231, False, None, None, 2, 3)


def test_una_fecha_fuera_del_calendario_se_cuenta_y_se_conserva(build_sintetico):
    warehouse = build_sintetico.warehouse
    assert _hecho(warehouse, 21, "fecha_fin_key, fecha_fin") == (-2, date(2206, 1, 31))
    # Sin fecha es otra cosa.
    assert _hecho(warehouse, 19, "fecha_inicio_key, fecha_inicio") == (-1, None)
    assert _hecho(warehouse, 19, "fecha_firma_key, fecha_firma") == (-1, None)
    assert _consultar(
        warehouse, "SELECT registros FROM main.dq_resultados WHERE regla IN ('N14', 'N15')"
    ) == [(1,), (1,)]


def test_cero_oferentes_solo_dice_algo_si_hay_competencia(correr_dbt, tmp_path):
    """En una contratación directa la fuente pone cero, y no es que nadie haya ofertado."""
    casos = {
        1: ("Mínima cuantía", "0", 0),
        2: ("Mínima cuantía", "4", 4),
        3: ("Contratación directa", "0", None),
        4: ("Contratación directa", "2", 2),
        5: ("No Definido", "0", None),
    }
    escribir_raw(
        tmp_path / "raw",
        {
            "contratos": [
                contrato(numero, modalidad_de_contratacion=modalidad)
                for numero, (modalidad, *_) in casos.items()
            ],
            "procesos": [
                proceso(numero, respuestas_al_procedimiento=respuestas)
                for numero, (_, respuestas, _) in casos.items()
            ],
        },
    )
    warehouse = tmp_path / "radar.duckdb"
    seleccion = ("--select", "+fct_contratos", "--exclude-resource-type", "test")
    resultado = correr_dbt(tmp_path / "raw", warehouse, "build", *seleccion)
    assert resultado.success, resultado.exception
    oferentes = {numero: _hecho(warehouse, numero, "n_oferentes")[0] for numero in casos}
    assert oferentes == {numero: esperado for numero, (*_, esperado) in casos.items()}


UNO, DOS = "id_contrato = 'CO1.PCCNTR.1000001'", "id_contrato = 'CO1.PCCNTR.1000002'"


def _copia(base: Path, carpeta: Path, *danos: str) -> Path:
    """Otra base igual a ``base``, con esos daños."""
    warehouse = carpeta / base.name
    shutil.copy2(base, warehouse)
    with duckdb.connect(str(warehouse)) as con:
        for dano in danos:
            con.execute(dano)
    return warehouse


@pytest.mark.parametrize(
    ("dano", "fallan"),
    [
        (
            f"DELETE FROM main.fct_contratos WHERE {UNO}",
            {"fct_contratos_vuelve_a_la_fuente", "mart_contratos_mensual_sale_de_la_estrella"},
        ),
        (
            f"INSERT INTO main.fct_contratos FROM main.fct_contratos WHERE {UNO}",
            {"fct_contratos_vuelve_a_la_fuente", "unique_fct_contratos_id_contrato"},
        ),
        (
            f"UPDATE main.fct_contratos SET valor_contrato = valor_contrato + 1 WHERE {UNO}",
            {"fct_contratos_vuelve_a_la_fuente", "mart_contratos_mensual_sale_de_la_estrella"},
        ),
        (
            "UPDATE main.fct_contratos SET entidad_key = 'huérfana', proveedor_key = 'huérfana', "
            "modalidad_key = 'huérfana', categoria_key = 'huérfana', fecha_firma_key = 1, "
            f"fecha_inicio_key = 1, fecha_fin_key = 1 WHERE {UNO}",
            {
                "fct_contratos_vuelve_a_la_fuente",
                *(f"fct_contratos_con_{dimension}" for dimension in DIMENSIONES[:4]),
                *(f"fct_contratos_con_fecha_{fecha}" for fecha in ("firma", "inicio", "fin")),
            },
        ),
        (
            "UPDATE main.fct_modificaciones SET id_contrato = 'huérfana', "
            f"fecha_aprobacion_key = 1 WHERE {UNO}",
            {"fct_modificaciones_con_contrato", "fct_modificaciones_con_fecha"},
        ),
        (
            f"UPDATE main.fct_contratos SET entidad_key = '-1' WHERE {UNO}",
            {"fct_contratos_vuelve_a_la_fuente", "mart_contratos_mensual_sale_de_la_estrella"},
        ),
        (
            "UPDATE main.dim_entidad SET departamento = 'Bolívar' WHERE entidad_key <> '-1'",
            {"mart_contratos_mensual_sale_de_la_estrella"},
        ),
        (
            "UPDATE main.fct_contratos SET proveedor_key = "
            f"(SELECT proveedor_key FROM main.fct_contratos WHERE {DOS}) WHERE {UNO}",
            {"fct_contratos_vuelve_a_la_fuente"},
        ),
        (
            f"UPDATE main.fct_contratos SET fecha_fin_key = -2 WHERE {UNO}",
            {"fct_contratos_vuelve_a_la_fuente"},
        ),
        (
            f"DELETE FROM main.fct_modificaciones WHERE {UNO}",
            {"fct_modificaciones_vuelve_a_la_fuente"},
        ),
        (
            f"UPDATE main.fct_modificaciones SET valor_version = valor_version + 1 WHERE {UNO}",
            {"fct_modificaciones_vuelve_a_la_fuente"},
        ),
        (
            "DELETE FROM main.dim_modalidad WHERE modalidad = 'Mínima cuantía'",
            {"fct_contratos_con_modalidad", "mart_contratos_mensual_sale_de_la_estrella"},
        ),
    ],
    ids=[
        "falta un contrato",
        "un contrato repetido",
        "un peso de más",
        "claves huérfanas en un contrato",
        "claves huérfanas en una modificación",
        "sin su entidad",
        "una entidad en otro departamento",
        "el proveedor de otro",
        "una fecha corrida",
        "falta una modificación",
        "un peso de más en una versión",
        "falta una modalidad",
    ],
)
def test_las_pruebas_de_la_estrella_detectan_el_dano(
    build_sintetico, correr_dbt, tmp_path, dano, fallan
):
    warehouse = _copia(build_sintetico.warehouse, tmp_path, dano)
    resultado = correr_dbt(
        build_sintetico.raw, warehouse, "test", "--select", "fct_contratos", "fct_modificaciones"
    )
    assert resultado.result is not None, resultado.exception
    fallidas = {r.node.name for r in resultado.result if str(r.status) in {"fail", "error"}}
    assert fallan <= fallidas
    # Y sin el daño no falla ninguna.
    assert {build_sintetico.estados[prueba] for prueba in fallidas} == {"pass"}


@pytest.mark.parametrize(
    "dano",
    [
        "DELETE FROM main.dim_fecha WHERE fecha_key = 20260228",
        "UPDATE main.dim_fecha SET es_festivo = false WHERE anio = 2027",
    ],
    ids=["falta un día", "un año sin festivos"],
)
def test_un_calendario_incompleto_detiene_el_build(build_sintetico, correr_dbt, tmp_path, dano):
    warehouse = _copia(build_sintetico.warehouse, tmp_path, dano)
    prueba = "dim_fecha_sin_huecos"
    resultado = correr_dbt(build_sintetico.raw, warehouse, "test", "--select", prueba)
    assert [str(r.status) for r in resultado.result] == ["fail"]


def test_avisa_si_cambia_cualquier_dato_de_una_entidad(build_sintetico, correr_dbt, tmp_path):
    """Una entidad por cada dato, con dos contratos que solo se diferencian en él."""
    datos = ("nit_entidad", "nombre_entidad", "departamento", "ciudad", "orden", "sector", "rama")
    iguales = ", ".join(f"{dato} = 'igual'" for dato in datos)
    cambios = [
        f"UPDATE contratos SET codigo_entidad = 'entidad {caso}', {dato} = id_contrato "
        f"WHERE right(id_contrato, 2)::int IN ({2 * caso + 10}, {2 * caso + 11})"
        for caso, dato in enumerate(datos)
    ]
    warehouse = _copia(
        build_sintetico.warehouse,
        tmp_path,
        "CREATE TABLE contratos AS FROM main.stg_secop__contratos",
        f"UPDATE contratos SET codigo_entidad = id_contrato, {iguales}",
        *cambios,
        "DROP VIEW main.stg_secop__contratos",
        "ALTER TABLE contratos RENAME TO stg_secop__contratos",
    )
    prueba = "entidades_sin_cambios"
    resultado = correr_dbt(build_sintetico.raw, warehouse, "test", "--select", prueba)
    assert [(str(r.status), r.failures) for r in resultado.result] == [("warn", len(datos))]


def test_cuenta_las_fechas_que_faltan_y_las_que_no_caben(build_sintetico, correr_dbt, tmp_path):
    """N14 y N15 miran las tres fechas, y no solo la que falla en la muestra."""
    cambios = {
        "fecha_fin_key = -1": UNO,
        "fecha_firma_key = -2": DOS,
        "fecha_inicio_key = -2": "id_contrato = 'CO1.PCCNTR.1000003'",
    }
    danos = [f"UPDATE main.fct_contratos SET {x} WHERE {uno}" for x, uno in cambios.items()]
    warehouse = _copia(build_sintetico.warehouse, tmp_path, *danos)
    resultado = correr_dbt(build_sintetico.raw, warehouse, "run", "--select", "dq_resultados")
    assert resultado.success, resultado.exception
    sql = "SELECT regla, registros FROM main.dq_resultados WHERE regla IN ('N14', 'N15') ORDER BY 1"
    assert _consultar(build_sintetico.warehouse, sql) == [("N14", 1), ("N15", 1)]
    assert _consultar(warehouse, sql) == [("N14", 2), ("N15", 3)]


def test_fct_contratos_tiene_sus_columnas_y_tipos(build_sintetico):
    columnas = _consultar(build_sintetico.warehouse, "DESCRIBE main.fct_contratos")
    assert [(nombre, tipo) for nombre, tipo, *_ in columnas] == [
        ("id_contrato", "VARCHAR"),
        ("url_proceso", "VARCHAR"),
        ("entidad_key", "VARCHAR"),
        ("proveedor_key", "VARCHAR"),
        ("modalidad_key", "VARCHAR"),
        ("categoria_key", "VARCHAR"),
        ("fecha_firma_key", "INTEGER"),
        ("fecha_inicio_key", "INTEGER"),
        ("fecha_fin_key", "INTEGER"),
        ("fecha_firma", "DATE"),
        ("fecha_inicio", "DATE"),
        ("fecha_fin", "DATE"),
        ("estado_contrato", "VARCHAR"),
        ("tipo_de_contrato", "VARCHAR"),
        ("es_prestacion_servicios", "BOOLEAN"),
        ("valor_contrato", "DECIMAL(18,2)"),
        ("valor_inicial_estimado", "DECIMAL(18,2)"),
        ("metodo_valor_inicial", "VARCHAR"),
        ("valor_adicionado", "DECIMAL(18,2)"),
        ("valor_pagado", "DECIMAL(18,2)"),
        ("plazo_inicial_dias", "INTEGER"),
        ("metodo_plazo_inicial", "VARCHAR"),
        ("dias_adicionados", "INTEGER"),
        ("n_modificaciones", "INTEGER"),
        ("n_oferentes", "INTEGER"),
        ("fecha_extraccion", "DATE"),
    ]
