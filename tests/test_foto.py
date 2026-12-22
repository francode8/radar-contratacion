"""La foto de las cinco fuentes: descarga completa, resultado repetible y publicación al final."""

import json
import tempfile
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import duckdb
import httpx
import pytest

from radar.extract import foto
from radar.extract.carga import ErrorDeCarga
from radar.extract.cliente import ErrorDeSocrata
from radar.extract.esquema import ErrorDeEsquema
from radar.extract.foto import extraer_foto, hoy_en_colombia, particion

DIA = date(2026, 12, 22)
CLAVES = ["contratos", "procesos", "adiciones", "modificaciones", "proveedores"]
FILAS = {"contratos": 3, "procesos": 3, "adiciones": 2, "modificaciones": 2, "proveedores": 2}


def _archivos(carpeta: Path) -> dict[str, bytes]:
    """Cada archivo bajo la carpeta, con su contenido. También ve los ocultos."""
    return {
        str(ruta.relative_to(carpeta)): ruta.read_bytes()
        for ruta in sorted(carpeta.rglob("*"))
        if ruta.is_file()
    }


def _leer(archivo: Path) -> tuple[list[tuple[str, str]], int]:
    """Columnas y tipos del Parquet, y sus filas, sin la columna de la partición."""
    origen = "read_parquet(?, hive_partitioning = false)"
    with duckdb.connect() as con:
        describe = con.execute(f"DESCRIBE SELECT * FROM {origen}", [str(archivo)]).fetchall()
        filas = con.execute(f"SELECT count(*) FROM {origen}", [str(archivo)]).fetchone()[0]
    return [(nombre, tipo) for nombre, tipo, *_ in describe], filas


def _resultados(manifiestos: dict[str, dict]) -> dict[str, dict]:
    return {clave: manifiesto["resultado"] for clave, manifiesto in manifiestos.items()}


@pytest.fixture
def raw(tmp_path) -> Path:
    return tmp_path / "raw"


@pytest.fixture
def con_foto_de_ayer(alcance, crear_api, raw) -> dict[str, bytes]:
    """Una foto completa del día anterior y otra del mismo día: lo que una falla no debe tocar."""
    for dia in (DIA - timedelta(days=1), DIA):
        extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=dia)
    return _archivos(raw)


def test_deja_un_parquet_y_un_manifiesto_por_dataset(alcance, crear_api, raw):
    manifiestos = extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    assert sorted(_archivos(raw)) == sorted(
        f"{clave}/fecha_extraccion=2026-12-22/{archivo}"
        for clave in CLAVES
        for archivo in (f"{clave}.parquet", "_manifiesto.json")
    )
    for clave in CLAVES:
        columnas, filas = _leer(particion(raw, clave, DIA) / f"{clave}.parquet")
        assert columnas == [(columna, "VARCHAR") for columna in alcance.datasets[clave].columnas]
        assert filas == FILAS[clave]
    assert {clave: r["filas"] for clave, r in _resultados(manifiestos).items()} == FILAS


def test_dos_corridas_el_mismo_dia_dan_el_mismo_resultado(
    alcance, crear_api, filas_sinteticas, raw
):
    """La API no promete el orden entre lotes ni entre corridas: el Parquet no debe notarlo."""
    primera = extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    antes = _archivos(raw)
    al_reves = {clave: filas[::-1] for clave, filas in filas_sinteticas.items()}
    segunda = extraer_foto(crear_api(filas=al_reves)[0], alcance, raw, fecha_extraccion=DIA)
    despues = _archivos(raw)
    assert _resultados(segunda) == _resultados(primera)
    assert sorted(despues) == sorted(antes)
    parquets = [archivo for archivo in antes if archivo.endswith(".parquet")]
    assert len(parquets) == 5
    assert all(despues[archivo] == antes[archivo] for archivo in parquets)


@pytest.mark.parametrize("clave", CLAVES)
def test_si_la_api_se_cae_a_mitad_no_cambia_nada(alcance, crear_api, raw, con_foto_de_ayer, clave):
    cliente, api = crear_api()
    api.fallas[alcance.datasets[clave].id] = [503] * 7
    with pytest.raises(ErrorDeSocrata, match="7 intentos"):
        extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA)
    assert _archivos(raw) == con_foto_de_ayer
    assert not list(raw.glob(".temporal-*"))


def test_una_falla_pasajera_no_cambia_el_resultado(alcance, crear_api, tmp_path):
    sin_fallas = extraer_foto(crear_api()[0], alcance, tmp_path / "a", fecha_extraccion=DIA)
    cliente, api = crear_api()
    api.fallas = {
        dataset.id: [503, httpx.ReadTimeout("falla simulada")]
        for dataset in alcance.datasets.values()
    }
    con_fallas = extraer_foto(cliente, alcance, tmp_path / "b", fecha_extraccion=DIA)
    assert _resultados(con_fallas) == _resultados(sin_fallas)
    assert [m["corrida"]["reintentos"] for m in con_fallas.values()] == [2, 2, 2, 2, 2]


@pytest.mark.parametrize("clave", CLAVES)
def test_si_la_fuente_cambia_no_se_publica(alcance, crear_api, raw, con_foto_de_ayer, clave):
    cliente, api = crear_api()
    # El conteo sale de una versión y las filas de la siguiente.
    api.versiones[alcance.datasets[clave].id] = ["v1", "v2"]
    with pytest.raises(ErrorDeSocrata, match="se actualizó"):
        extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA)
    assert _archivos(raw) == con_foto_de_ayer


def test_esquema_distinto_falla_antes_de_pedir_datos(alcance, crear_api, raw):
    cliente, api = crear_api()
    api.esquemas[alcance.datasets["proveedores"].id]["codigo"] = "number"
    with pytest.raises(ErrorDeEsquema, match="proveedores"):
        extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA)
    assert api.peticiones
    assert not [p for p in api.peticiones if p.url.path.startswith("/resource/")]
    assert not raw.exists()


def test_publicar_reemplaza_la_particion_entera(alcance, crear_api, raw):
    """dbt lee todos los Parquet del día: uno viejo se sumaría al nuevo."""
    de_hoy = particion(raw, "contratos", DIA) / "contratos_2025.parquet"
    de_antes = particion(raw, "contratos", DIA - timedelta(days=7)) / "contratos.parquet"
    for archivo in (de_hoy, de_antes):
        archivo.parent.mkdir(parents=True)
        archivo.write_bytes(b"extraccion anterior")
    extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    assert sorted(ruta.name for ruta in de_hoy.parent.iterdir()) == [
        "_manifiesto.json",
        "contratos.parquet",
    ]
    assert de_antes.read_bytes() == b"extraccion anterior"


def test_si_publicar_falla_vuelve_lo_de_antes(
    alcance, crear_api, filas_sinteticas, raw, con_foto_de_ayer, monkeypatch
):
    tercera = particion(raw, "adiciones", DIA)
    mover, fallas = Path.rename, [OSError("disco lleno")]

    def _rename(self, destino):
        if Path(destino) == tercera and fallas:
            raise fallas.pop()
        return mover(self, destino)

    monkeypatch.setattr(Path, "rename", _rename)
    otras = {"contratos": filas_sinteticas["contratos"][:2]}
    with pytest.raises(OSError, match="disco lleno"):
        extraer_foto(crear_api(filas=otras)[0], alcance, raw, fecha_extraccion=DIA)
    assert _archivos(raw) == con_foto_de_ayer
    assert not list(raw.glob(".temporal-*"))


@pytest.mark.parametrize("movimiento", [1, 2, 5, 10])
def test_si_se_corta_mientras_publica_vuelve_lo_de_antes(
    alcance, crear_api, filas_sinteticas, raw, con_foto_de_ayer, monkeypatch, movimiento
):
    """Ctrl+C puede caer justo después de mover una carpeta, antes de tomar nota de ello."""
    mover, hechos = Path.rename, []

    def _rename(self, destino):
        movida = mover(self, destino)
        hechos.append(destino)
        if len(hechos) == movimiento:
            raise KeyboardInterrupt
        return movida

    monkeypatch.setattr(Path, "rename", _rename)
    otras = {"contratos": filas_sinteticas["contratos"][:2]}
    with pytest.raises(KeyboardInterrupt):
        extraer_foto(crear_api(filas=otras)[0], alcance, raw, fecha_extraccion=DIA)
    assert _archivos(raw) == con_foto_de_ayer
    assert not list(raw.glob(".temporal-*"))


@pytest.mark.parametrize("dias", [0, 2])
def test_un_anio_no_entra_donde_hay_una_foto_completa(alcance, crear_api, raw, dias):
    """dbt lee la fecha más reciente: el mart quedaría con un solo año, sin aviso."""
    extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    antes = _archivos(raw)
    cliente, api = crear_api()
    with pytest.raises(ErrorDeCarga, match=r"foto completa.*make extract ANIO=2025.*--raw"):
        extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA + timedelta(days=dias), anio=2025)
    assert api.peticiones == []
    assert _archivos(raw) == antes


def test_la_foto_completa_reemplaza_la_de_un_anio(alcance, crear_api, raw):
    parcial = extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA, anio=2025)
    completa = extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    assert [m["foto_completa"] for m in parcial.values()] == [False] * 5
    assert [m["foto_completa"] for m in completa.values()] == [True] * 5
    en_disco = json.loads(
        (particion(raw, "contratos", DIA) / "_manifiesto.json").read_text(encoding="utf-8")
    )
    assert en_disco["foto_completa"] is True


def test_un_anio_solo_trae_los_contratos_de_ese_anio(alcance, crear_api, filas_sinteticas, raw):
    contratos = filas_sinteticas["contratos"]
    contratos[0]["fecha_de_firma"] = ""
    contratos[1]["fecha_de_firma"] = "2024-12-31T23:59:59.900"
    manifiestos = extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA, anio=2025)
    assert manifiestos["contratos"]["resultado"]["filas"] == 1
    assert manifiestos["contratos"]["alcance"]["anios"] == [2025, 2025]


def test_tam_lote_decide_en_cuantas_partes_se_pide(alcance, crear_api, raw):
    manifiestos = extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA, tam_lote=1)
    del manifiestos["contratos"]
    assert {clave: r["unidades"] for clave, r in _resultados(manifiestos).items()} == {
        "procesos": 2,
        "adiciones": 3,
        "modificaciones": 3,
        "proveedores": 2,
    }
    assert {m["alcance"]["tam_lote"] for m in manifiestos.values()} == {1}


def test_sin_contratos_falla_y_no_escribe(alcance, crear_api, raw):
    with pytest.raises(ErrorDeCarga, match="no trae contratos"):
        extraer_foto(
            crear_api(filas={"contratos": []})[0], alcance, raw, fecha_extraccion=DIA, anio=2015
        )
    assert _archivos(raw) == {}


@pytest.mark.parametrize(
    ("clave", "columna"),
    [
        # Para los cruces…
        ("contratos", "id_contrato"),
        ("contratos", "proceso_de_compra"),
        ("contratos", "codigo_proveedor"),
        ("procesos", "id_del_portafolio"),
        ("adiciones", "id_contrato"),
        ("modificaciones", "id_contrato"),
        ("proveedores", "codigo"),
        # …y para el mart.
        ("contratos", "fecha_de_firma"),
        ("contratos", "departamento"),
        ("contratos", "modalidad_de_contratacion"),
        ("contratos", "valor_del_contrato"),
    ],
)
def test_falla_sin_pedir_nada_si_falta_una_columna(alcance, crear_api, raw, clave, columna):
    dataset = alcance.datasets[clave]
    recortado = replace(dataset, columnas=tuple(c for c in dataset.columnas if c != columna))
    roto = replace(alcance, datasets={**alcance.datasets, clave: recortado})
    cliente, api = crear_api()
    with pytest.raises(ErrorDeCarga, match=rf"lista blanca de {clave}: {columna}\."):
        extraer_foto(cliente, roto, raw, fecha_extraccion=DIA)
    assert api.peticiones == []


def test_falla_sin_pedir_nada_si_el_alcance_no_filtra_por_departamento(alcance, crear_api, raw):
    sin_filtro = replace(alcance.datasets["contratos"], filtro_departamento=None)
    roto = replace(alcance, datasets={**alcance.datasets, "contratos": sin_filtro})
    cliente, api = crear_api()
    with pytest.raises(ErrorDeCarga, match="filtro_departamento"):
        extraer_foto(cliente, roto, raw, fecha_extraccion=DIA)
    assert api.peticiones == []


def test_toda_peticion_de_datos_lleva_la_lista_blanca(alcance, crear_api, raw):
    cliente, api = crear_api()
    extraer_foto(cliente, alcance, raw, fecha_extraccion=DIA)
    for dataset in alcance.datasets.values():
        rutas = {
            formato: [p for p in api.peticiones if p.url.path == ruta]
            for formato, ruta in {
                "ficha": f"/api/views/{dataset.id}.json",
                "conteo": f"/resource/{dataset.id}.json",
                "csv": f"/resource/{dataset.id}.csv",
            }.items()
        }
        assert len(rutas["ficha"]) == 1
        assert rutas["conteo"] and rutas["csv"]
        assert {p.url.params["$select"] for p in rutas["conteo"]} == {"count(*) AS n"}
        assert {p.url.params["$select"] for p in rutas["csv"]} == {",".join(dataset.columnas)}


def test_lo_temporal_no_sale_de_raw(alcance, crear_api, raw, monkeypatch):
    """Los CSV y la base traen columnas personales: no salen de ``data/raw/`` ni un momento."""
    creadas, real = [], tempfile.TemporaryDirectory

    def _registrar(*args, **opciones):
        temporal = real(*args, **opciones)
        creadas.append(Path(temporal.name))
        return temporal

    monkeypatch.setattr(foto.tempfile, "TemporaryDirectory", _registrar)
    extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    assert [carpeta.parent for carpeta in creadas] == [raw]
    assert sorted(ruta.name for ruta in raw.iterdir()) == sorted(CLAVES)


def test_funciona_en_ruta_con_espacios_y_tildes(alcance, crear_api, tmp_path):
    raw = tmp_path / "carpeta con tildes ó" / "raw"
    extraer_foto(crear_api()[0], alcance, raw, fecha_extraccion=DIA)
    assert _leer(particion(raw, "contratos", DIA) / "contratos.parquet")[1] == 3


@pytest.mark.parametrize(
    ("ahora", "hoy"),
    [
        (datetime(2026, 12, 22, 3, 0, tzinfo=UTC), date(2026, 12, 21)),
        (datetime(2026, 12, 22, 4, 59, tzinfo=UTC), date(2026, 12, 21)),
        (datetime(2026, 12, 22, 5, 0, tzinfo=UTC), date(2026, 12, 22)),
    ],
)
def test_hoy_en_colombia_usa_utc_menos_5(ahora, hoy):
    assert hoy_en_colombia(ahora) == hoy
