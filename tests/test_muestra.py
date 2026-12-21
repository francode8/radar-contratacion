"""Pruebas de la descarga de la muestra de la F1, contra el doble de la API (sin internet)."""

import json
import re
import unicodedata
from dataclasses import replace

import duckdb
import pytest

from radar.exploracion import muestra
from radar.exploracion.muestra import ErrorDeMuestra, descargar_muestra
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


def test_conciliacion_falla_si_faltan_contratos(alcance, crear_api, tmp_path):
    cliente, _ = crear_api(conteos={"jbjy-vk9h": 4})
    with pytest.raises(ErrorDeMuestra, match=r"cuenta 4 contratos.*descargaron 3"):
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
    monkeypatch.setattr(muestra, "contar_filas_csv", lambda texto: contar_filas_csv(texto) + 1)
    cliente, _ = crear_api()
    with pytest.raises(ErrorDeMuestra, match="contratos: el CSV trae 4 filas, pero DuckDB cargó 3"):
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
    assert [t["filas"] for t in datos["tablas"]] == [3, 3, 2, 2, 2]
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


def test_main_con_error_de_la_api_sale_con_1_y_sin_traza(crear_api, monkeypatch, tmp_path, capsys):
    cliente, _ = crear_api(token="tok-secreto-xyz", fallar_en="cb9c-h8sn")
    _usar_cliente(monkeypatch, cliente)
    assert muestra.main(["--base", str(tmp_path / "muestra.duckdb")]) == 1
    error = capsys.readouterr().err
    assert "Error: La API respondió 500 al consultar cb9c-h8sn" in error
    assert "Traceback" not in error
    assert "sin SOCRATA_APP_TOKEN" not in error
    assert list(tmp_path.iterdir()) == []
