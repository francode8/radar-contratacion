"""Utilidades compartidas por las pruebas: datos ficticios y un doble de la API Socrata.

Ninguna fila es real: los nombres, documentos e IDs son inventados, para que las pruebas
no lleven datos personales y corran sin internet.
"""

import copy
import csv
import io
import os
import re
import socket
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import NamedTuple

import duckdb
import httpx
import pytest

from muestra_sintetica import MUESTRA, SAL_INVENTADA, escribir_raw
from radar.alcance import Alcance, cargar_alcance
from radar.extract.cliente import ClienteSocrata

RAIZ = Path(__file__).resolve().parents[1]

# dbt lee por su cuenta el .env de la carpeta: las pruebas usarían la sal y el token de verdad.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
# El CI también es GitHub Actions, y allí los errores se escriben de otra forma (radar.avisos).
os.environ.pop("GITHUB_ACTIONS", None)

# Filas por dataset. Los IDs cruzan entre sí como en SECOP II:
# - contratos.proceso_de_compra = procesos.id_del_portafolio (dos contratos comparten portafolio),
#   y dentro del portafolio el aviso (noticeUID) de urlproceso escoge el proceso;
# - adiciones y modificaciones se ligan por id_contrato;
# - contratos.codigo_proveedor = proveedores.codigo (un contrato no trae código).
# Las filas marcadas «fuera de la muestra» no corresponden a ningún contrato: no deben cargarse.
# Algunas columnas (objeto_del_contrato, descripcion, nit…) no están en la lista blanca: la API
# falsa, como la real, solo devuelve las que pide el $select.
FILAS_SINTETICAS: dict[str, list[dict[str, str]]] = {
    "contratos": [
        {
            "nombre_entidad": "ALCALDÍA FICTICIA DE PRUEBA",
            "nit_entidad": "890000001",
            "codigo_entidad": "70000001",
            "departamento": "Atlántico",
            "ciudad": "Barranquilla",
            "orden": "Territorial",
            "sector": "Servicio Público",
            "rama": "Ejecutivo",
            "entidad_centralizada": "Centralizada",
            "proceso_de_compra": "CO1.BDOS.2000001",
            "id_contrato": "CO1.PCCNTR.1000001",
            "referencia_del_contrato": 'CD-001-2025 "urgente", con comas\ny un salto de línea',
            "urlproceso": "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.1",
            "estado_contrato": "En ejecución",
            "codigo_de_categoria_principal": "V1.80111600",
            "tipo_de_contrato": "Prestación de servicios",
            "modalidad_de_contratacion": "Contratación directa",
            "justificacion_modalidad_de": "Servicios profesionales y de apoyo a la gestión",
            "objeto_del_contrato": "Apoyo logístico ficticio",
            "fecha_de_firma": "2025-03-04T10:15:00.000",
            "fecha_de_inicio_del_contrato": "2025-03-05T00:00:00.000",
            "fecha_de_fin_del_contrato": "2025-09-04T00:00:00.000",
            "ultima_actualizacion": "2025-03-06T08:00:00.000",
            "tipodocproveedor": "Cédula de Ciudadanía",
            "documento_proveedor": "1000000001",
            "proveedor_adjudicado": "Persona Ficticia Uno",
            "codigo_proveedor": "700000001",
            "es_grupo": "No",
            "es_pyme": "No",
            "habilita_pago_adelantado": "No",
            "liquidaci_n": "No",
            "el_contrato_puede_ser_prorrogado": "No",
            "valor_del_contrato": "15000000",
            "valor_de_pago_adelantado": "0",
            "valor_facturado": "5000000",
            "valor_pendiente_de_pago": "10000000",
            "valor_pagado": "5000000",
            "valor_pendiente_de_ejecucion": "10000000",
            "dias_adicionados": "0",
            "duraci_n_del_contrato": "6 Mes(es)",
            "origen_de_los_recursos": "Recursos propios",
        },
        {
            "nombre_entidad": "GOBERNACIÓN FICTICIA",
            "nit_entidad": "890000002",
            "codigo_entidad": "70000002",
            "departamento": "Atlántico",
            "proceso_de_compra": "CO1.BDOS.2000002",
            "id_contrato": "CO1.PCCNTR.1000002",
            "urlproceso": "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.2",
            "estado_contrato": "Modificado",
            "codigo_de_categoria_principal": "V1.72141100",
            "tipo_de_contrato": "Obra",
            "modalidad_de_contratacion": "Licitación pública Obra Publica",
            "objeto_del_contrato": "Pavimentación de una vía ficticia",
            "fecha_de_firma": "2025-12-31T23:59:59.900",
            "fecha_de_inicio_del_contrato": "2026-01-10T00:00:00.000",
            "fecha_de_fin_del_contrato": "2026-07-10T00:00:00.000",
            "ultima_actualizacion": "2026-02-01T12:00:00.000",
            "tipodocproveedor": "NIT",
            "documento_proveedor": "900000001",
            "proveedor_adjudicado": "Proveedor Ficticio S.A.S.",
            "codigo_proveedor": "700000002",
            "es_grupo": "No",
            "es_pyme": "Si",
            "habilita_pago_adelantado": "Si",
            "valor_del_contrato": "850000000",
            "valor_de_pago_adelantado": "255000000",
            "valor_facturado": "0",
            "valor_pagado": "0",
            "dias_adicionados": "30",
            "duraci_n_del_contrato": "180 Dia(s)",
        },
        {
            "nombre_entidad": "GOBERNACIÓN FICTICIA",
            "nit_entidad": "890000002",
            "codigo_entidad": "70000002",
            "departamento": "Atlántico",
            "proceso_de_compra": "CO1.BDOS.2000002",
            "id_contrato": "CO1.PCCNTR.1000003",
            "estado_contrato": "No Definido",
            "tipo_de_contrato": "Suministros",
            "modalidad_de_contratacion": "Mínima cuantía",
            "fecha_de_firma": "2025-06-01T00:00:00.000",
            "fecha_de_inicio_del_contrato": "2025-06-10T00:00:00.000",
            "fecha_de_fin_del_contrato": "2025-06-05T00:00:00.000",
            "fecha_inicio_liquidacion": "No Definido",
            "tipodocproveedor": "No Definido",
            "valor_del_contrato": "0",
            "dias_adicionados": "No Definido",
        },
    ],
    "procesos": [
        {
            "entidad": "ALCALDÍA FICTICIA DE PRUEBA",
            "departamento_entidad": "Atlántico",
            "id_del_proceso": "CO1.REQ.3000001",
            "id_del_portafolio": "CO1.BDOS.2000001",
            "urlproceso": "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.1",
            "id_contrato": "CO1.PCCNTR.1000001",
            "modalidad_de_contratacion": "Contratación directa",
            "adjudicado": "Si",
            "fecha_de_publicacion_del": "2025-02-20T09:00:00.000",
            "valor_total_adjudicacion": "15000000",
            "respuestas_al_procedimiento": "1",
            "conteo_de_respuestas_a_ofertas": "1",
            "proveedores_unicos_con": "1",
            "codigoproveedor": "700000001",
        },
        {
            "entidad": "GOBERNACIÓN FICTICIA",
            "departamento_entidad": "Atlántico",
            "id_del_proceso": "CO1.REQ.3000002",
            "id_del_portafolio": "CO1.BDOS.2000002",
            "urlproceso": "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.2",
            "id_contrato": "CO1.PCCNTR.1000002",
            "modalidad_de_contratacion": "Licitación pública Obra Publica",
            "adjudicado": "Si",
            "fecha_de_publicacion_del": "2025-10-01T09:00:00.000",
            "fecha_de_recepcion_de": "2025-10-20T17:00:00.000",
            "precio_base": "820000000",
            "valor_total_adjudicacion": "800000000",
            "respuestas_al_procedimiento": "1",
            "conteo_de_respuestas_a_ofertas": "1",
            "proveedores_unicos_con": "1",
            "codigoproveedor": "700000002",
        },
        {
            "entidad": "GOBERNACIÓN FICTICIA",
            "departamento_entidad": "Atlántico",
            "id_del_proceso": "CO1.REQ.3000003",
            "id_del_portafolio": "CO1.BDOS.2000002",
            "urlproceso": "https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.3",
            "id_contrato": "No Definido",
            "modalidad_de_contratacion": "Licitación pública Obra Publica",
            "adjudicado": "No",
            "fecha_de_publicacion_del": "2025-08-01T09:00:00.000",
        },
        # Fuera de la muestra: su portafolio no es de ningún contrato.
        {"id_del_proceso": "CO1.REQ.3999999", "id_del_portafolio": "CO1.BDOS.2999999"},
    ],
    "adiciones": [
        {
            "identificador": "CO1.CTRMOD.4000001",
            "id_contrato": "CO1.PCCNTR.1000002",
            "tipo": "Adicion en el valor",
            "descripcion": "Adición ficticia",
            "fecharegistro": "2026-03-01T10:00:00.000",
        },
        {
            "identificador": "CO1.CTRMOD.4000002",
            "id_contrato": "CO1.PCCNTR.1000002",
            "tipo": "Extensión",
            "descripcion": "Prórroga ficticia",
            "fecharegistro": "2026-03-01T10:05:00.000",
        },
        # Fuera de la muestra.
        {"identificador": "CO1.CTRMOD.4999999", "id_contrato": "CO1.PCCNTR.1999999"},
    ],
    "modificaciones": [
        {
            "identificador": "MarketplaceCO10000001",
            "identificador_modificacion": "CO1.CTRMOD.4000001",
            "id_contrato": "CO1.PCCNTR.1000002",
            "estado_modificacion": "Publicado",
            "fecha_de_aprobacion": "2026-03-02T15:00:00.000",
            "dias_extendidos": "30.000000",
            "valor_modificacion": "50000000.000000",
            "proposito_modificacion": "Adición y prórroga ficticias",
        },
        {
            "identificador": "MarketplaceCO10000002",
            "identificador_modificacion": "CO1.CTRMOD.4000003",
            "id_contrato": "CO1.PCCNTR.1000001",
            "estado_modificacion": "Aprobado",
            "fecha_de_aprobacion": "2025-05-02T09:00:00.000",
            "dias_extendidos": "0.000000",
            "valor_modificacion": "0.000000",
        },
        # Fuera de la muestra.
        {"identificador": "MarketplaceCO19999999", "id_contrato": "CO1.PCCNTR.1999999"},
    ],
    "proveedores": [
        {
            "codigo": "700000001",
            "nit": "1000000001",
            "es_entidad": "No",
            "es_grupo": "No",
            "esta_activa": "Si",
            "fecha_creacion": "2020-01-15T00:00:00.000",
            "pais": "Colombia",
            "departamento": "Atlántico",
            "tipo_empresa": "Persona Natural colombiana",
            "espyme": "No",
        },
        {
            "codigo": "700000002",
            "nit": "900000001",
            "es_entidad": "No",
            "es_grupo": "No",
            "esta_activa": "Si",
            "fecha_creacion": "2025-12-01T00:00:00.000",
            "pais": "Colombia",
            "departamento": "Atlántico",
            "tipo_empresa": "Sociedad por acciones simplificada",
            "espyme": "Si",
        },
        # Fuera de la muestra.
        {"codigo": "799999999", "nit": "900999999"},
    ],
}

_RUTA = re.compile(r"/resource/([a-z0-9]{4}-[a-z0-9]{4})\.(csv|json)")
_RUTA_METADATOS = re.compile(r"/api/views/([a-z0-9]{4}-[a-z0-9]{4})\.json")
_LITERAL = re.compile(r"'(?:[^']|'')*'")
_NOMBRE = re.compile(r"[a-z_][a-z0-9_]*")

# La ficha de un dataset trae valores reales de cada columna. El radar no los lee ni los guarda.
VALOR_DE_EJEMPLO = "VALOR-DE-EJEMPLO-FICTICIO"
# La fecha de los datos que la API pone en cada respuesta.
VERSION_DE_LA_FUENTE = "Mon, 21 Dec 2026 08:41:11 GMT"


def _csv(filas: Iterable[dict[str, str]], columnas: list[str]) -> str:
    """CSV como lo entrega Socrata: todo entre comillas y saltos de línea LF."""
    salida = io.StringIO()
    escritor = csv.writer(salida, quoting=csv.QUOTE_ALL, lineterminator="\n")
    escritor.writerow(columnas)
    for fila in filas:
        escritor.writerow([fila.get(columna, "") for columna in columnas])
    return salida.getvalue()


class ApiFalsa:
    """Doble de la API para ``httpx.MockTransport``.

    Sirve ``/resource/<id>.csv`` con el ``$select`` pedido y respeta ``$where``, ``$limit`` y
    ``$offset``. Sirve ``/resource/<id>.json`` para los conteos, que se pueden forzar para un
    dataset entero o solo para un ``$where`` (llave ``(id, where)``), y ``/api/views/<id>.json``
    con las columnas y los tipos de ``esquemas``. Guarda cada petición y cada espera del cliente.

    Por ID de dataset se puede simular que:
    - ``fallar_en``: responde siempre 500;
    - ``fallas``: las próximas peticiones de datos dan ese estado o ese error, y luego se recupera;
    - ``versiones``: la fuente cambia; cada respuesta usa la siguiente y la última se repite.
    """

    def __init__(
        self,
        filas: dict[str, list[dict[str, str]]],
        *,
        conteos: dict[str | tuple[str, str], int] | None = None,
        fallar_en: str | None = None,
    ) -> None:
        self.filas = filas
        self._con = duckdb.connect()  # una sola: abrirla en cada petición es lo más lento
        self.conteos = conteos or {}
        self.fallar_en = fallar_en
        self.esquemas: dict[str, dict[str, str]] = {}
        self.fallas: dict[str, list[int | Exception]] = {}
        self.versiones: dict[str, list[str]] = {}
        self.peticiones: list[httpx.Request] = []
        self.esperas: list[float] = []
        self.alterar_csv: dict[str, Callable[[str], str]] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.peticiones.append(request)
        metadatos = _RUTA_METADATOS.fullmatch(request.url.path)
        if metadatos is not None:
            return self._metadatos(metadatos.group(1))
        ruta = _RUTA.fullmatch(request.url.path)
        if ruta is None:
            return httpx.Response(404, text="ruta desconocida")
        dataset_id, formato = ruta.groups()
        if dataset_id == self.fallar_en:
            return httpx.Response(500, json={"message": "falla simulada"})
        if self.fallas.get(dataset_id):
            falla = self.fallas[dataset_id].pop(0)
            if isinstance(falla, Exception):
                raise falla
            return httpx.Response(falla, json={"message": "falla simulada"})
        encabezados = {"X-SODA2-Secondary-Last-Modified": self._version(dataset_id)}
        parametros = request.url.params
        where = parametros.get("$where", "true")
        filas = self._filtrar(dataset_id, where)
        if formato == "json":
            assert parametros["$select"] == "count(*) AS n"
            forzado = self.conteos.get(dataset_id, len(filas))
            conteo = self.conteos.get((dataset_id, where), forzado)
            return httpx.Response(200, json=[{"n": str(conteo)}], headers=encabezados)
        inicio = int(parametros.get("$offset", "0"))
        fin = inicio + int(parametros.get("$limit", "1000"))
        texto = _csv(filas[inicio:fin], parametros["$select"].split(","))
        if dataset_id in self.alterar_csv:
            texto = self.alterar_csv[dataset_id](texto)
        return httpx.Response(200, text=texto, headers=encabezados)

    def _version(self, dataset_id: str) -> str:
        versiones = self.versiones.get(dataset_id, [VERSION_DE_LA_FUENTE])
        return versiones.pop(0) if len(versiones) > 1 else versiones[0]

    def _metadatos(self, dataset_id: str) -> httpx.Response:
        """La ficha del dataset, con valores de ejemplo como los que trae la real."""
        if dataset_id == self.fallar_en:
            return httpx.Response(500, json={"message": "falla simulada"})
        columnas = [
            {
                "fieldName": nombre,
                "dataTypeName": tipo,
                "cachedContents": {"top": [{"item": VALOR_DE_EJEMPLO, "count": "1"}]},
            }
            for nombre, tipo in self.esquemas[dataset_id].items()
        ]
        return httpx.Response(200, json={"id": dataset_id, "columns": columnas})

    def _filtrar(self, dataset_id: str, where: str) -> list[dict[str, str]]:
        """Evalúa el ``$where`` en DuckDB: el SoQL que arma el radar también es SQL válido.

        Una fecha en texto ISO se compara igual que una fecha, y un valor vacío es nulo.
        """
        filas = self.filas.get(dataset_id, [])
        conocidas = {*self.esquemas.get(dataset_id, {}), *(c for fila in filas for c in fila)}
        usadas = sorted(conocidas & set(_NOMBRE.findall(_LITERAL.sub("", where))))
        columnas = "".join(f', unnest(${i}::VARCHAR[]) AS "{c}"' for i, c in enumerate(usadas, 2))
        valores = [[fila.get(columna) or None for fila in filas] for columna in usadas]
        posiciones = self._con.execute(
            f"SELECT i FROM (SELECT unnest($1::BIGINT[]) AS i{columnas}) WHERE {where} ORDER BY i",
            [list(range(len(filas))), *valores],
        ).fetchall()
        return [filas[i] for (i,) in posiciones]


def _cortar_internet(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abrir una conexión o buscar un nombre lanza ``RuntimeError``.

    No es un error de red, porque el cliente los reintenta y los convierte en ``ErrorDeSocrata``:
    la prueba podría pasar igual. Los sockets locales entre procesos (``AF_UNIX``) siguen
    funcionando.
    """

    def _bloquear(*_args, **_opciones):
        raise RuntimeError("Las pruebas no usan internet (ver sin_internet en conftest.py).")

    def _solo_local(conectar: Callable) -> Callable:
        def _conectar(self, direccion):
            if self.family in (socket.AF_INET, socket.AF_INET6):
                _bloquear()
            return conectar(self, direccion)

        return _conectar

    for metodo in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, metodo, _solo_local(getattr(socket.socket, metodo)))
    for busqueda in ("getaddrinfo", "gethostbyname"):
        monkeypatch.setattr(socket, busqueda, _bloquear)


@pytest.fixture(autouse=True)
def sin_internet(monkeypatch) -> None:
    """Ninguna prueba sale a internet."""
    _cortar_internet(monkeypatch)


@pytest.fixture
def alcance() -> Alcance:
    return cargar_alcance()


@pytest.fixture
def filas_sinteticas() -> dict[str, list[dict[str, str]]]:
    return copy.deepcopy(FILAS_SINTETICAS)


@pytest.fixture
def crear_api(alcance, filas_sinteticas) -> Callable[..., tuple[ClienteSocrata, ApiFalsa]]:
    """Crea un cliente conectado a una ``ApiFalsa`` con las filas sintéticas.

    ``filas`` reemplaza las filas de algunos datasets (por clave: ``{"adiciones": []}``).
    """

    def _crear(
        *,
        token: str | None = None,
        filas: dict[str, list[dict[str, str]]] | None = None,
        conteos: dict[str | tuple[str, str], int] | None = None,
        fallar_en: str | None = None,
    ) -> tuple[ClienteSocrata, ApiFalsa]:
        por_clave = {**filas_sinteticas, **(filas or {})}
        por_id = {alcance.datasets[clave].id: lista for clave, lista in por_clave.items()}
        api = ApiFalsa(por_id, conteos=conteos, fallar_en=fallar_en)
        api.esquemas = {dataset.id: dict(dataset.tipos) for dataset in alcance.datasets.values()}
        transporte = httpx.MockTransport(api)
        return ClienteSocrata(token, transporte=transporte, dormir=api.esperas.append), api

    return _crear


@pytest.fixture(scope="session")
def correr_dbt(tmp_path_factory) -> Callable[..., object]:
    """Corre dbt con el proyecto real (``transform/``) sobre carpetas de prueba.

    Sin más argumentos es ``dbt build``; con ellos, otro comando: ``(raw, warehouse, "seed")``.
    ``raw`` y ``warehouse`` llegan por ``RADAR_RAW`` y ``RADAR_WAREHOUSE``, como en
    ``make build``; ``target/`` y ``logs/`` van a una carpeta temporal, nunca a ``transform/``.
    Las corridas la comparten: dbt guarda ahí el proyecto ya leído y no lo vuelve a leer entero.
    Es ``correr_dbt.artefactos``. Devuelve el ``dbtRunnerResult``.

    ``sal`` es la de los seudónimos: la inventada, otra, o ``None`` para correr sin ella.

    Es de sesión para que un build pueda servir a varias pruebas; por eso corta internet y fija
    las variables en cada corrida, sin contar con las fixtures de cada prueba.
    """
    from dbt.adapters.duckdb.connections import DuckDBConnectionManager
    from dbt.cli.main import dbtRunner

    artefactos = tmp_path_factory.mktemp("dbt")

    def _correr(
        raw: Path | str, warehouse: Path | str, *comando: str, sal: str | None = SAL_INVENTADA
    ):
        if warehouse:
            Path(warehouse).parent.mkdir(parents=True, exist_ok=True)
        # Relativa, como en el Makefile: la completa quedaría escrita en la documentación.
        proyecto = os.path.relpath(RAIZ / "transform")
        with pytest.MonkeyPatch.context() as entorno:
            _cortar_internet(entorno)
            entorno.setenv("RADAR_RAW", str(raw))
            entorno.setenv("RADAR_WAREHOUSE", str(warehouse))
            if sal is None:
                entorno.delenv("SAL_SEUDONIMOS", raising=False)
            else:
                entorno.setenv("SAL_SEUDONIMOS", sal)
            try:
                return dbtRunner().invoke(
                    [
                        *(comando or ("build",)),
                        "--project-dir",
                        proyecto,
                        "--profiles-dir",
                        proyecto,
                        "--target-path",
                        str(artefactos / "target"),
                        "--log-path",
                        str(artefactos / "logs"),
                    ]
                )
            finally:
                # dbt-duckdb deja la base abierta en el proceso; con `make build` el proceso
                # termina y la suelta. Sin esto, abrirla en solo lectura después falla.
                DuckDBConnectionManager.close_all_connections()

    _correr.artefactos = artefactos
    return _correr


class BuildSintetico(NamedTuple):
    """Lo que deja ``dbt build``: la base y cómo terminó cada nodo (``pass``, ``warn``…)."""

    raw: Path
    warehouse: Path
    estados: dict[str, str]


@pytest.fixture(scope="session")
def build_sintetico(correr_dbt, tmp_path_factory) -> BuildSintetico:
    """``dbt build`` sobre la muestra sintética. Corre una sola vez: la base no se modifica."""
    carpeta = tmp_path_factory.mktemp("sintetico")
    escribir_raw(carpeta / "raw", MUESTRA)
    warehouse = carpeta / "radar.duckdb"
    resultado = correr_dbt(carpeta / "raw", warehouse)
    assert resultado.result is not None, resultado.exception
    estados = {r.node.name: str(r.status) for r in resultado.result}
    assert resultado.success, {n: e for n, e in estados.items() if e in {"fail", "error"}}
    return BuildSintetico(carpeta / "raw", warehouse, estados)
