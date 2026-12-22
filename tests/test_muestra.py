"""Pruebas de la descarga de la muestra de la F1, contra el doble de la API (sin internet)."""

import csv
import io
import json
import re
import tempfile
import traceback
import unicodedata
from dataclasses import replace
from functools import partial
from pathlib import Path

import duckdb
import pytest

from radar.exploracion import muestra
from radar.exploracion.muestra import ErrorDeMuestra, descargar_muestra
from radar.extract import carga
from radar.extract.carga import ErrorDeCarga
from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata, contar_filas_csv

TABLAS = ["contratos", "procesos", "adiciones", "modificaciones", "proveedores"]


def _columnas(con: duckdb.DuckDBPyConnection, tabla: str) -> list[tuple[str, str]]:
    return con.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_name = ? ORDER BY ordinal_position",
        [tabla],
    ).fetchall()


def _conteos(base) -> dict[str, int]:
    with duckdb.connect(str(base), read_only=True) as con:
        return {t: con.execute(f"SELECT count(*) FROM {t}_raw").fetchall()[0][0] for t in TABLAS}


def _ids_pedidos(api, dataset_id: str) -> list[list[str]]:
    """Los valores de cada in(...) que se pidió a un dataset, lote por lote."""
    return [
        re.findall(r"'([^']*)'", peticion.url.params["$where"])
        for peticion in api.peticiones
        if peticion.url.path == f"/resource/{dataset_id}.csv"
    ]


def test_carga_las_cinco_tablas_con_la_lista_blanca(alcance, crear_api, tmp_path):
    cliente, _ = crear_api()
    base = tmp_path / "muestra.duckdb"
    descargar_muestra(cliente, alcance, base)
    with duckdb.connect(str(base), read_only=True) as con:
        for tabla in TABLAS:
            columnas = _columnas(con, f"{tabla}_raw")
            assert [nombre for nombre, _ in columnas] == list(alcance.datasets[tabla].columnas)
            assert {tipo for _, tipo in columnas} == {"VARCHAR"}
    # Las filas «fuera de la muestra» de los datos sintéticos no se cargan.
    assert _conteos(base) == {
        "contratos": 3,
        "procesos": 3,
        "adiciones": 2,
        "modificaciones": 2,
        "proveedores": 2,
    }


def test_toda_peticion_lleva_select_de_la_lista_blanca(alcance, crear_api, tmp_path):
    cliente, api = crear_api()
    descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb", tam_lote=2)
    por_id = {dataset.id: dataset for dataset in alcance.datasets.values()}
    peticiones_csv = [p for p in api.peticiones if p.url.path.endswith(".csv")]
    assert {p.url.path for p in peticiones_csv} == {f"/resource/{i}.csv" for i in por_id}
    for peticion in peticiones_csv:
        dataset_id = peticion.url.path.removeprefix("/resource/").removesuffix(".csv")
        assert peticion.url.params["$select"] == ",".join(por_id[dataset_id].columnas)


def test_contratos_filtran_por_departamento_y_anio(alcance, crear_api, tmp_path):
    cliente, api = crear_api()
    descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb", anio=2025)
    filtros = {
        p.url.params["$where"] for p in api.peticiones if p.url.path.startswith("/resource/jbjy")
    }
    assert filtros == {
        "(departamento in('Atlántico')) AND "
        "(fecha_de_firma >= '2025-01-01T00:00:00' AND fecha_de_firma < '2026-01-01T00:00:00')"
    }


def test_lotes_cubren_cada_id_una_vez(alcance, crear_api, tmp_path):
    cliente, api = crear_api()
    descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb", tam_lote=2)

    lotes_modificaciones = _ids_pedidos(api, "u8cx-r425")
    assert sorted(i for lote in lotes_modificaciones for i in lote) == [
        "CO1.PCCNTR.1000001",
        "CO1.PCCNTR.1000002",
        "CO1.PCCNTR.1000003",
    ]
    assert all(1 <= len(lote) <= 2 for lote in lotes_modificaciones)
    # Dos contratos comparten portafolio: cada portafolio se pide una sola vez.
    assert sorted(i for lote in _ids_pedidos(api, "p6dx-8zbt") for i in lote) == [
        "CO1.BDOS.2000001",
        "CO1.BDOS.2000002",
    ]
    # El contrato sin código de proveedor no genera un ID vacío.
    assert sorted(i for lote in _ids_pedidos(api, "qmzu-gj57") for i in lote) == [
        "700000001",
        "700000002",
    ]


def test_conteo_de_cada_lote_usa_el_mismo_filtro(alcance, crear_api, tmp_path):
    cliente, api = crear_api()
    resumen = descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb", tam_lote=1)
    assert [tabla.peticiones for tabla in resumen] == [2, 4, 6, 6, 4]
    for conteo, datos in zip(api.peticiones[::2], api.peticiones[1::2], strict=True):
        assert conteo.url.path == datos.url.path.replace(".csv", ".json")
        assert conteo.url.params["$select"] == "count(*) AS n"
        assert conteo.url.params["$where"] == datos.url.params["$where"]


@pytest.mark.parametrize("caso", ["pagina_corta", "solo_encabezado", "contrato_ajeno"])
@pytest.mark.parametrize("con_anterior", [False, True])
def test_lote_truncado_o_ajeno_no_se_publica(
    alcance, crear_api, filas_sinteticas, tmp_path, caso, con_anterior
):
    base = tmp_path / "muestra.duckdb"
    if con_anterior:
        with duckdb.connect(str(base)) as con:
            con.execute("CREATE TABLE anterior (id INTEGER)")
        base.with_suffix(".resumen.json").write_text("{}", encoding="utf-8")
    antes = {ruta.name: ruta.read_bytes() for ruta in tmp_path.iterdir()}

    def alterar(texto):
        lineas = texto.splitlines(keepends=True)
        if len(lineas) == 1:  # El primer lote está vacío. El segundo tiene dos adiciones.
            return texto
        if caso == "pagina_corta":
            return "".join(lineas[:2])
        if caso == "solo_encabezado":
            return lineas[0]
        primero, segundo = filas_sinteticas["contratos"][:2]
        return texto.replace(segundo["id_contrato"], primero["id_contrato"], 1)

    cliente, api = crear_api()
    api.alterar_csv[alcance.datasets["adiciones"].id] = alterar
    with pytest.raises(ErrorDeMuestra, match=r"adiciones, lote 2"):
        descargar_muestra(cliente, alcance, base, tam_lote=1)
    assert {ruta.name: ruta.read_bytes() for ruta in tmp_path.iterdir()} == antes


@pytest.mark.parametrize(
    ("tabla", "clave"),
    [
        ("procesos", "id_del_portafolio"),
        ("modificaciones", "id_contrato"),
        ("proveedores", "codigo"),
    ],
)
def test_lote_rechaza_clave_ajena(alcance, crear_api, filas_sinteticas, tmp_path, tabla, clave):
    cliente, api = crear_api()
    valor = filas_sinteticas[tabla][0][clave]
    api.alterar_csv[alcance.datasets[tabla].id] = lambda texto: texto.replace(valor, "AJENO", 1)
    with pytest.raises(ErrorDeMuestra, match=rf"{tabla}, lote 1"):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")


@pytest.mark.parametrize("esperadas", [0, 2])
def test_lote_sin_cuerpo_se_concilia_con_el_conteo(alcance, crear_api, tmp_path, esperadas):
    cliente, api = crear_api(filas={"adiciones": []} if not esperadas else {})
    api.alterar_csv[alcance.datasets["adiciones"].id] = lambda _: ""
    base = tmp_path / "muestra.duckdb"
    if esperadas:
        with pytest.raises(ErrorDeMuestra, match="adiciones, lote 1"):
            descargar_muestra(cliente, alcance, base)
    else:
        descargar_muestra(cliente, alcance, base)
        assert _conteos(base)["adiciones"] == 0


def test_lote_completo_admite_pagina_final_sin_cuerpo(alcance, crear_api, monkeypatch, tmp_path):
    cliente, api = crear_api()
    monkeypatch.setattr(cliente, "paginas_csv", partial(cliente.paginas_csv, tam_pagina=2))
    api.alterar_csv[alcance.datasets["adiciones"].id] = lambda texto: (
        texto if len(texto.splitlines()) > 1 else ""
    )
    resumen = descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")
    adiciones = next(tabla for tabla in resumen if tabla.tabla == "adiciones")
    assert (adiciones.filas, adiciones.peticiones) == (2, 3)


@pytest.mark.parametrize("caso", ["sin_clave", "sobrante", "repetida"])
def test_csv_sin_clave_no_se_acepta_aunque_cuadre_conteo(alcance, crear_api, tmp_path, caso):
    def alterar(texto):
        filas = list(csv.reader(io.StringIO(texto)))
        indice = filas[0].index("id_contrato")
        for fila in filas:
            if caso == "sin_clave":
                fila.pop(indice)
            else:
                fila.append(fila[indice] if caso == "repetida" else "sobrante")
        salida = io.StringIO()
        csv.writer(salida, quoting=csv.QUOTE_ALL, lineterminator="\n").writerows(filas)
        return salida.getvalue()

    cliente, api = crear_api()
    contratos = alcance.datasets["contratos"].id
    api.alterar_csv[contratos] = alterar
    with pytest.raises(ErrorDeMuestra, match=r"encabezado.*contratos"):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")
    assert all(contratos in p.url.path for p in api.peticiones)


def test_encabezado_incorrecto_incluso_sin_filas(alcance, crear_api, tmp_path):
    cliente, api = crear_api(filas={"adiciones": []})
    api.alterar_csv[alcance.datasets["adiciones"].id] = lambda _: '"otra"\n'
    with pytest.raises(ErrorDeMuestra, match=r"encabezado.*adiciones"):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")


@pytest.mark.parametrize("sin_filas", [True, False])
def test_respuesta_vacia_solo_si_cuadra_el_conteo(alcance, crear_api, tmp_path, sin_filas):
    cliente, api = crear_api(filas={"contratos": []} if sin_filas else {})
    api.alterar_csv[alcance.datasets["contratos"].id] = lambda _: ""
    base = tmp_path / "muestra.duckdb"
    if sin_filas:
        descargar_muestra(cliente, alcance, base)
        assert _conteos(base)["contratos"] == 0
    else:
        with pytest.raises(ErrorDeMuestra, match="contratos"):
            descargar_muestra(cliente, alcance, base)


def test_conciliacion_falla_si_faltan_contratos(alcance, crear_api, tmp_path):
    cliente, _ = crear_api(conteos={"jbjy-vk9h": 4})
    with pytest.raises(ErrorDeMuestra, match=r"contratos, Atlántico 2025.*cuenta 4.*descargaron 3"):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")


def test_conciliacion_rechaza_duplicado_que_compensa_faltante(
    alcance, crear_api, filas_sinteticas, monkeypatch, tmp_path
):
    contratos = filas_sinteticas["contratos"]
    contratos[2]["id_contrato"] = contratos[0]["id_contrato"]
    cliente, api = crear_api()
    monkeypatch.setattr(cliente, "paginas_csv", partial(cliente.paginas_csv, tam_pagina=2))
    with pytest.raises(ErrorDeMuestra, match="id_contrato"):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")
    assert [p.url.params.get("$offset") for p in api.peticiones] == [None, "0", "2"]


@pytest.mark.parametrize("clave", [None, "", "   ", "\t"])
def test_conciliacion_rechaza_id_contrato_vacio(
    alcance, crear_api, filas_sinteticas, tmp_path, clave
):
    filas_sinteticas["contratos"][0]["id_contrato"] = clave
    cliente, _ = crear_api()
    with pytest.raises(ErrorDeMuestra, match="id_contrato"):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")


def test_texto_con_comillas_comas_y_saltos_de_linea_se_conserva(alcance, crear_api, tmp_path):
    cliente, _ = crear_api()
    base = tmp_path / "muestra.duckdb"
    descargar_muestra(cliente, alcance, base)
    with duckdb.connect(str(base), read_only=True) as con:
        referencia = con.execute(
            "SELECT referencia_del_contrato FROM contratos_raw WHERE id_contrato = ?",
            ["CO1.PCCNTR.1000001"],
        ).fetchall()[0][0]
    assert referencia == 'CD-001-2025 "urgente", con comas\ny un salto de línea'


def test_dataset_sin_filas_deja_tabla_vacia_con_columnas(alcance, crear_api, tmp_path):
    cliente, _ = crear_api(filas={"adiciones": []})
    base = tmp_path / "muestra.duckdb"
    descargar_muestra(cliente, alcance, base)
    with duckdb.connect(str(base), read_only=True) as con:
        columnas = [nombre for nombre, _ in _columnas(con, "adiciones_raw")]
    assert columnas == list(alcance.datasets["adiciones"].columnas)
    assert _conteos(base)["adiciones"] == 0


@pytest.mark.parametrize(
    ("tabla", "columna"),
    [
        ("contratos", "proceso_de_compra"),
        ("contratos", "departamento"),
        ("procesos", "id_del_portafolio"),
        ("modificaciones", "id_contrato"),
        ("proveedores", "codigo"),
    ],
)
def test_falla_si_falta_una_columna_necesaria(alcance, crear_api, tmp_path, tabla, columna):
    dataset = alcance.datasets[tabla]
    recortado = replace(dataset, columnas=tuple(c for c in dataset.columnas if c != columna))
    roto = replace(alcance, datasets={**alcance.datasets, tabla: recortado})
    cliente, api = crear_api()
    with pytest.raises(ErrorDeMuestra, match=rf"lista blanca de {tabla}: {columna}\."):
        descargar_muestra(cliente, roto, tmp_path / "muestra.duckdb")
    assert api.peticiones == []


def test_falla_si_contratos_no_tiene_filtro_de_departamento(alcance, crear_api, tmp_path):
    sin_filtro = replace(alcance.datasets["contratos"], filtro_departamento=None)
    roto = replace(alcance, datasets={**alcance.datasets, "contratos": sin_filtro})
    cliente, api = crear_api()
    with pytest.raises(ErrorDeMuestra, match="filtro_departamento"):
        descargar_muestra(cliente, roto, tmp_path / "muestra.duckdb")
    assert api.peticiones == []


def test_falla_si_duckdb_no_carga_las_filas_que_trae_el_csv(
    alcance, crear_api, monkeypatch, tmp_path
):
    # Simula un texto libre que corre las filas: el conteo del CSV deja de cuadrar con DuckDB.
    monkeypatch.setattr(carga, "contar_filas_csv", lambda texto: contar_filas_csv(texto) + 1)
    cliente, _ = crear_api()
    mensaje = "contratos, Atlántico 2025: el CSV trae 4 filas, pero DuckDB cargó 3"
    with pytest.raises(ErrorDeMuestra, match=mensaje):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")
    assert list(tmp_path.iterdir()) == []


def test_si_la_descarga_falla_no_queda_base_a_medias(alcance, crear_api, tmp_path):
    cliente, _ = crear_api(fallar_en="u8cx-r425")
    with pytest.raises(ErrorDeSocrata):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")
    assert list(tmp_path.iterdir()) == []


def test_si_la_descarga_falla_conserva_la_base_anterior(alcance, crear_api, tmp_path):
    base = tmp_path / "muestra.duckdb"
    descargar_muestra(crear_api()[0], alcance, base)
    antes = _conteos(base)
    cliente, _ = crear_api(fallar_en="qmzu-gj57")
    with pytest.raises(ErrorDeSocrata):
        descargar_muestra(cliente, alcance, base)
    assert _conteos(base) == antes
    assert sorted(p.name for p in tmp_path.iterdir()) == ["muestra.duckdb", "muestra.resumen.json"]


def test_resumen_no_contiene_el_token(alcance, crear_api, tmp_path):
    cliente, api = crear_api(token="tok-secreto-xyz")
    resumen = descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb")
    texto = (tmp_path / "muestra.resumen.json").read_text(encoding="utf-8")
    assert "tok-secreto-xyz" not in texto
    datos = json.loads(texto)
    assert datos["con_token"] is True
    assert (datos["anio"], datos["departamentos"], datos["tam_lote"]) == (2025, ["Atlántico"], 300)
    assert [t["tabla"] for t in datos["tablas"]] == TABLAS
    assert {campo for t in datos["tablas"] for campo in t} == {
        *("tabla", "dataset_id", "peticiones", "filas", "segundos")
    }
    assert [t["filas"] for t in datos["tablas"]] == [3, 3, 2, 2, 2]
    assert [t["peticiones"] for t in datos["tablas"]] == [2, 2, 2, 2, 2]
    assert sum(t["peticiones"] for t in datos["tablas"]) == len(api.peticiones)
    assert [r.filas for r in resumen] == [3, 3, 2, 2, 2]


def test_funciona_en_ruta_con_espacios_y_tildes(alcance, crear_api, tmp_path):
    carpeta = tmp_path / unicodedata.normalize("NFD", "carpeta con tildes ó")
    cliente, _ = crear_api()
    descargar_muestra(cliente, alcance, carpeta / "muestra.duckdb")
    assert _conteos(carpeta / "muestra.duckdb")["contratos"] == 3
    assert (carpeta / "muestra.resumen.json").exists()


def _usar_cliente(monkeypatch, cliente: ClienteSocrata) -> None:
    monkeypatch.setattr(ClienteSocrata, "desde_entorno", classmethod(lambda cls, **_: cliente))


@pytest.mark.parametrize("lector", ["duckdb", "csv"])
def test_error_csv_no_expone_datos_del_proveedor(
    alcance, crear_api, filas_sinteticas, monkeypatch, tmp_path, capsys, lector
):
    nombre, documento = "PROVEEDOR_SINTETICO", "DOCUMENTO_SINTETICO"
    fila = filas_sinteticas["contratos"][-1]
    fila["proveedor_adjudicado"] = nombre
    fila["documento_proveedor"] = documento
    if lector == "csv":
        fila["proveedor_adjudicado"] += "X" * csv.field_size_limit()
    else:
        # La fila rota debe quedar después de las que DuckDB usa para detectar el formato.
        filas_sinteticas["contratos"][:0] = [
            {
                "departamento": fila["departamento"],
                "id_contrato": f"SINTETICO-{i}",
                "fecha_de_firma": fila["fecha_de_firma"],
            }
            for i in range(21_000)
        ]

    def crear_cliente():
        cliente, api = crear_api(token="token-sintetico" if lector == "duckdb" else None)
        if lector == "duckdb":
            api.alterar_csv[alcance.datasets["contratos"].id] = lambda texto: (
                texto.rstrip("\n") + ',"campo_sobrante"\n'
            )
        else:
            monkeypatch.setattr(cliente, "paginas_csv", partial(cliente.paginas_csv, tam_pagina=2))
        return cliente

    base = tmp_path / "muestra.duckdb"
    _usar_cliente(monkeypatch, crear_cliente())
    assert muestra.main(["--base", str(base)]) == 1
    salida = capsys.readouterr()
    assert salida.out == ""
    with crear_cliente() as cliente, pytest.raises(ErrorDeMuestra) as error:
        descargar_muestra(cliente, alcance, base)
    traza = "".join(traceback.format_exception(error.value))
    for texto in (salida.err, traza):
        assert nombre not in texto
        assert documento not in texto
        assert "campo_sobrante" not in texto
    assert error.value.__suppress_context__
    assert f"Error: {error.value}\n" in salida.err
    clase = "InvalidInputException" if lector == "duckdb" else "Error"
    assert str(error.value) == f"Error al cargar la tabla contratos, Atlántico 2025: {clase}"
    assert list(tmp_path.iterdir()) == []


def test_error_de_lectura_identifica_el_lote(alcance, crear_api, filas_sinteticas, tmp_path):
    filas_sinteticas["adiciones"][0]["tipo"] = "X" * (csv.field_size_limit() + 1)
    cliente, _ = crear_api()
    with pytest.raises(ErrorDeMuestra, match=r"tabla adiciones, lote 2: Error$"):
        descargar_muestra(cliente, alcance, tmp_path / "muestra.duckdb", tam_lote=1)


def test_main_sin_token_avisa_y_deja_la_muestra(crear_api, monkeypatch, tmp_path, capsys):
    cliente, _ = crear_api()
    _usar_cliente(monkeypatch, cliente)
    base = tmp_path / "muestra.duckdb"
    assert muestra.main(["--base", str(base), "--tam-lote", "2"]) == 0
    salida = capsys.readouterr()
    assert "sin SOCRATA_APP_TOKEN" in salida.err
    assert "contratos" in salida.out
    assert f"Muestra lista en {base}" in salida.out
    assert _conteos(base)["contratos"] == 3


def test_main_sin_token_avisa_antes_de_descargar_aunque_falle(
    crear_api, monkeypatch, tmp_path, capsys
):
    # El aviso explica el 429 más probable sin token: tiene que salir también si la descarga falla.
    cliente, _ = crear_api(fallar_en="cb9c-h8sn")
    _usar_cliente(monkeypatch, cliente)
    assert muestra.main(["--base", str(tmp_path / "muestra.duckdb")]) == 1
    error = capsys.readouterr().err
    assert "sin SOCRATA_APP_TOKEN" in error
    assert error.index("sin SOCRATA_APP_TOKEN") < error.index("Error:")


def test_main_registra_el_avance_de_la_descarga(crear_api, monkeypatch, tmp_path, caplog):
    cliente, _ = crear_api()
    _usar_cliente(monkeypatch, cliente)
    assert muestra.main(["--base", str(tmp_path / "muestra.duckdb")]) == 0
    # main deja en INFO todo lo que cuelga del logger "radar", y el avance sale por ahí.
    avance = [r.getMessage() for r in caplog.records if r.name.startswith("radar.")]
    assert any("contratos: 3 filas" in mensaje for mensaje in avance)


def test_csv_temporal_permanece_en_directorio_de_exploracion(
    alcance, crear_api, monkeypatch, tmp_path
):
    # Los CSV traen columnas personales autorizadas solo para el análisis local: no salen de
    # la carpeta de la muestra (data/exploracion/ en uso real), ni siquiera de forma temporal.
    carpeta = tmp_path / "exploracion"
    base = carpeta / "muestra.duckdb"
    creadas = []
    real = tempfile.TemporaryDirectory

    def registrar(*args, **kwargs):
        temporal = real(*args, **kwargs)
        creadas.append(Path(temporal.name))
        return temporal

    monkeypatch.setattr(muestra.tempfile, "TemporaryDirectory", registrar)
    cliente, _ = crear_api()
    descargar_muestra(cliente, alcance, base)
    assert creadas
    assert all(ruta.parent == carpeta for ruta in creadas)
    assert sorted(ruta.name for ruta in carpeta.iterdir()) == [
        "muestra.duckdb",
        "muestra.resumen.json",
    ]


def test_main_con_error_de_la_api_sale_con_1_y_sin_traza(crear_api, monkeypatch, tmp_path, capsys):
    cliente, _ = crear_api(token="tok-secreto-xyz", fallar_en="cb9c-h8sn")
    _usar_cliente(monkeypatch, cliente)
    assert muestra.main(["--base", str(tmp_path / "muestra.duckdb")]) == 1
    error = capsys.readouterr().err
    assert "Error: No se pudo consultar cb9c-h8sn en datos.gov.co tras 7 intentos" in error
    assert "Traceback" not in error
    assert "sin SOCRATA_APP_TOKEN" not in error
    assert list(tmp_path.iterdir()) == []


def test_la_muestra_y_la_extraccion_comparten_el_error():
    # Un mismo error de carga: main de la muestra y el extractor de contratos lo atrapan igual.
    assert ErrorDeMuestra is ErrorDeCarga
