"""Pruebas del cliente Socrata mínimo, con respuestas simuladas (sin internet)."""

import csv
import io
import logging
import re
import traceback

import httpx
import pytest

from radar.extract.cliente import ClienteSocrata, ErrorDeSocrata, contar_filas_csv

TOKEN = "tok-de-prueba-123"


class Registro:
    """Transporte simulado: responde con una función y guarda cada petición y cada espera."""

    def __init__(self, responder):
        self.peticiones: list[httpx.Request] = []
        self.esperas: list[float] = []
        self._responder = responder

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.peticiones.append(request)
        return self._responder(request)


def _cliente(responder, token=None):
    registro = Registro(responder)
    transporte = httpx.MockTransport(registro)
    return ClienteSocrata(token, transporte=transporte, dormir=registro.esperas.append), registro


def _csv(filas: list[dict[str, str]], columnas: list[str]) -> str:
    salida = io.StringIO()
    escritor = csv.writer(salida, quoting=csv.QUOTE_ALL, lineterminator="\n")
    escritor.writerow(columnas)
    for fila in filas:
        escritor.writerow([fila.get(c, "") for c in columnas])
    return salida.getvalue()


def _api_paginada(n_filas: int):
    """Responde como la API: devuelve la porción de filas que piden $offset y $limit."""
    filas = [{"id": str(i)} for i in range(n_filas)]

    def responder(request: httpx.Request) -> httpx.Response:
        inicio = int(request.url.params["$offset"])
        limite = int(request.url.params["$limit"])
        return httpx.Response(200, text=_csv(filas[inicio : inicio + limite], ["id"]))

    return responder


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text='"a"\n"1"\n')


def _falla_y_luego_responde(falla: int | str | type[httpx.RequestError], veces: int):
    """Falla ``veces`` veces y después responde bien.

    ``falla`` es un estado HTTP, el cuerpo de una respuesta 200 o un error de httpx.
    """
    pendientes = [falla] * veces

    def responder(request: httpx.Request) -> httpx.Response:
        if not pendientes:
            return _ok(request)
        actual = pendientes.pop()
        if isinstance(actual, int):
            return httpx.Response(actual, text="falla simulada")
        if isinstance(actual, str):
            return httpx.Response(200, text=actual)
        raise actual("falla simulada", request=request)

    return responder


def _con_versiones(*versiones: str | None):
    """Responde bien, con la versión de la fuente que sigue en la lista (``None``: sin ella)."""
    pendientes = list(versiones)

    def responder(request: httpx.Request) -> httpx.Response:
        version = pendientes.pop(0)
        encabezados = {"X-SODA2-Secondary-Last-Modified": version} if version else {}
        if request.url.path.endswith(".json"):
            return httpx.Response(200, json=[{"n": "1"}], headers=encabezados)
        return httpx.Response(200, text='"a"\n"1"\n', headers=encabezados)

    return responder


def test_toda_peticion_tiene_tiempo_limite():
    """Sin límite, una conexión colgada detendría la descarga para siempre."""
    cliente, registro = _cliente(_ok)
    cliente.csv("jbjy-vk9h", {"$select": "a"})
    limite = {"connect": 15.0, "read": 120.0, "write": 120.0, "pool": 120.0}
    assert registro.peticiones[0].extensions["timeout"] == limite


def test_token_va_en_el_encabezado_y_no_en_la_url():
    cliente, registro = _cliente(_ok, token=TOKEN)
    cliente.csv("jbjy-vk9h", {"$select": "a"})
    peticion = registro.peticiones[0]
    assert peticion.headers["X-App-Token"] == TOKEN
    assert TOKEN not in str(peticion.url)


def test_sin_token_no_envia_encabezado():
    cliente, registro = _cliente(_ok)
    cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert "X-App-Token" not in registro.peticiones[0].headers
    assert cliente.con_token is False


def test_desde_entorno_lee_la_variable(monkeypatch):
    monkeypatch.setenv("SOCRATA_APP_TOKEN", TOKEN)
    registro = Registro(_ok)
    cliente = ClienteSocrata.desde_entorno(transporte=httpx.MockTransport(registro))
    cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert cliente.con_token is True
    assert registro.peticiones[0].headers["X-App-Token"] == TOKEN


@pytest.mark.parametrize("valor", ["", "   "])
def test_desde_entorno_vacio_es_sin_token(monkeypatch, valor):
    monkeypatch.setenv("SOCRATA_APP_TOKEN", valor)
    registro = Registro(_ok)
    cliente = ClienteSocrata.desde_entorno(transporte=httpx.MockTransport(registro))
    cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert cliente.con_token is False
    assert "X-App-Token" not in registro.peticiones[0].headers


def test_desde_entorno_sin_variable_es_sin_token(monkeypatch):
    monkeypatch.delenv("SOCRATA_APP_TOKEN", raising=False)
    assert ClienteSocrata.desde_entorno().con_token is False


def test_csv_usa_el_endpoint_resource():
    cliente, registro = _cliente(_ok)
    texto = cliente.csv("jbjy-vk9h", {"$select": "a", "$where": "a = 'x'"})
    peticion = registro.peticiones[0]
    assert peticion.url.host == "www.datos.gov.co"
    assert peticion.url.path == "/resource/jbjy-vk9h.csv"
    assert dict(peticion.url.params) == {"$select": "a", "$where": "a = 'x'"}
    assert texto == '"a"\n"1"\n'
    assert cliente.peticiones == 1


@pytest.mark.parametrize("metodo", ["csv", "paginas_csv"])
@pytest.mark.parametrize(
    "parametros",
    [
        pytest.param({}, id="sin_seleccion"),
        pytest.param({"$select": "  "}, id="seleccion_vacia"),
        pytest.param({"$select": "a,*"}, id="comodin"),
        pytest.param({"$select": "count(*)"}, id="conteo"),
        pytest.param({"$select": "a", "$query": "select b"}, id="consulta"),
        pytest.param({"$select": "a", "$$app_token": "otro"}, id="parametro_reservado"),
        pytest.param({"$select": "a", "$where": f"a = '{TOKEN}'"}, id="token_en_filtro"),
    ],
)
def test_cliente_rechaza_proyeccion_no_autorizada_sin_peticion(metodo, parametros):
    cliente, registro = _cliente(_ok, token=TOKEN)
    with pytest.raises(ErrorDeSocrata) as error:
        if metodo == "csv":
            cliente.csv("jbjy-vk9h", parametros)
        else:
            list(cliente.paginas_csv("jbjy-vk9h", parametros))
    assert registro.peticiones == []
    assert cliente.peticiones == 0
    assert TOKEN not in str(error.value)


def test_contar_rechaza_token_en_el_filtro_sin_peticion():
    cliente, registro = _cliente(lambda r: httpx.Response(200, json=[{"n": "1"}]), token=TOKEN)
    with pytest.raises(ErrorDeSocrata):
        cliente.contar("jbjy-vk9h", f"a = '{TOKEN}'")
    assert registro.peticiones == []


@pytest.mark.parametrize(("estado", "pista"), [(429, "token"), (414, "lote"), (500, "500")])
def test_error_http_es_claro_y_no_expone_el_token(estado, pista):
    # Aunque el servidor devolviera el token en el cuerpo, el mensaje no lo repite.
    def responder(request):
        return httpx.Response(estado, text=f'{{"message": "falla con {TOKEN}"}}')

    cliente, _ = _cliente(responder, token=TOKEN)
    with pytest.raises(ErrorDeSocrata) as error:
        cliente.csv("jbjy-vk9h", {"$select": "a"})
    mensaje = str(error.value)
    assert str(estado) in mensaje
    assert "jbjy-vk9h" in mensaje
    assert pista in mensaje
    assert TOKEN not in mensaje


@pytest.mark.parametrize("caso", ["http_429", "conteo_invalido", "valor_del_conteo"])
def test_error_no_expone_token_parcial_ni_en_traza(caso):
    def responder(peticion):
        if caso == "valor_del_conteo":
            return httpx.Response(200, json=[{"n": TOKEN}])
        limite = 300 if caso == "http_429" else 200
        cuerpo = "CUERPO_SINTETICO".ljust(limite - 8, ".") + TOKEN
        return httpx.Response(429 if caso == "http_429" else 200, text=cuerpo)

    cliente, _ = _cliente(responder, token=TOKEN)
    with pytest.raises(ErrorDeSocrata) as error:
        if caso == "http_429":
            cliente.csv("jbjy-vk9h", {"$select": "a"})
        else:
            cliente.contar("jbjy-vk9h", "a = 1")
    traza = "".join(traceback.format_exception(error.value))
    fragmentos = [TOKEN[i : i + 6] for i in range(len(TOKEN) - 5)]
    for texto in (str(error.value), traza):
        assert not any(fragmento in texto for fragmento in fragmentos)
        assert "CUERPO_SINTETICO" not in texto


def test_error_de_red_es_error_de_socrata():
    def responder(request):
        raise httpx.ConnectError(f"sin conexión {TOKEN}", request=request)

    cliente, _ = _cliente(responder, token=TOKEN)
    with pytest.raises(ErrorDeSocrata, match="jbjy-vk9h") as error:
        cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert TOKEN not in str(error.value)
    assert TOKEN not in "".join(traceback.format_exception(error.value))


def test_contar_lee_el_conteo():
    cliente, registro = _cliente(lambda r: httpx.Response(200, json=[{"n": "31793"}]))
    assert cliente.contar("jbjy-vk9h", "departamento = 'Atlántico'") == 31793
    peticion = registro.peticiones[0]
    assert peticion.url.path == "/resource/jbjy-vk9h.json"
    assert dict(peticion.url.params) == {
        "$select": "count(*) AS n",
        "$where": "departamento = 'Atlántico'",
    }


@pytest.mark.parametrize("cuerpo", [[], [{"otro": "1"}], [{"n": "muchos"}], {"n": "1"}])
def test_contar_respuesta_inesperada_falla(cuerpo):
    cliente, _ = _cliente(lambda r: httpx.Response(200, json=cuerpo))
    with pytest.raises(ErrorDeSocrata, match="jbjy-vk9h"):
        cliente.contar("jbjy-vk9h", "a = 1")


def test_esquema_solo_devuelve_nombre_y_tipo():
    """La ficha también trae valores reales de cada columna: no deben salir del cliente."""
    ficha = {
        "id": "qmzu-gj57",
        "columns": [
            {"fieldName": "codigo", "dataTypeName": "text", "cachedContents": {"top": ["1000001"]}},
            {"fieldName": "fecha_creacion", "dataTypeName": "calendar_date", "name": "Fecha"},
        ],
    }
    cliente, registro = _cliente(lambda r: httpx.Response(200, json=ficha))
    assert cliente.esquema("qmzu-gj57") == {"codigo": "text", "fecha_creacion": "calendar_date"}
    assert registro.peticiones[0].url.path == "/api/views/qmzu-gj57.json"


@pytest.mark.parametrize(
    "cuerpo",
    [[], {}, {"columns": "SECRETO"}, {"columns": [{"fieldName": "SECRETO"}]}, {"columns": []}],
)
def test_esquema_inesperado_falla_sin_mostrar_el_cuerpo(cuerpo):
    cliente, _ = _cliente(lambda r: httpx.Response(200, json=cuerpo))
    with pytest.raises(ErrorDeSocrata, match="qmzu-gj57") as error:
        cliente.esquema("qmzu-gj57")
    assert "SECRETO" not in "".join(traceback.format_exception(error.value))


def test_paginas_ordena_por_id_y_avanza_el_offset():
    cliente, registro = _cliente(_api_paginada(5))
    paginas = list(cliente.paginas_csv("jbjy-vk9h", {"$select": "id"}, tam_pagina=2))
    assert [contar_filas_csv(p) for p in paginas] == [2, 2, 1]
    assert [r.url.params["$offset"] for r in registro.peticiones] == ["0", "2", "4"]
    assert {r.url.params["$order"] for r in registro.peticiones} == {":id"}
    assert {r.url.params["$limit"] for r in registro.peticiones} == {"2"}
    assert {r.url.params["$select"] for r in registro.peticiones} == {"id"}


def test_paginas_pide_una_mas_si_la_ultima_esta_llena():
    cliente, registro = _cliente(_api_paginada(4))
    paginas = list(cliente.paginas_csv("jbjy-vk9h", {"$select": "id"}, tam_pagina=2))
    assert [contar_filas_csv(p) for p in paginas] == [2, 2]
    assert len(registro.peticiones) == 3
    assert cliente.peticiones == 3


def test_paginas_sin_filas_no_entrega_paginas():
    cliente, registro = _cliente(_api_paginada(0))
    assert list(cliente.paginas_csv("jbjy-vk9h", {"$select": "id"}, tam_pagina=2)) == []
    assert len(registro.peticiones) == 1


@pytest.mark.parametrize("propio", ["$limit", "$offset", "$order"])
def test_paginas_rechaza_parametros_de_paginacion_propios(propio):
    cliente, registro = _cliente(_api_paginada(1))
    with pytest.raises(ValueError, match=re.escape(propio)):
        list(cliente.paginas_csv("jbjy-vk9h", {"$select": "id", propio: "1"}))
    assert registro.peticiones == []


@pytest.mark.parametrize("tam_pagina", [0, -5])
def test_paginas_tam_pagina_invalido_falla(tam_pagina):
    cliente, registro = _cliente(_api_paginada(1))
    with pytest.raises(ValueError):
        list(cliente.paginas_csv("jbjy-vk9h", {"$select": "id"}, tam_pagina=tam_pagina))
    assert registro.peticiones == []


def test_contar_filas_csv_con_saltos_de_linea():
    assert contar_filas_csv('"a","b"\n"1","x\ny"\n') == 1
    assert contar_filas_csv('"a","b"\n') == 0
    assert contar_filas_csv("") == 0


@pytest.mark.parametrize(
    "falla",
    [
        *(202, 429, 500, 502, 503, 504),  # 202: Socrata aún la procesa y pide repetirla
        httpx.ConnectError,
        httpx.ReadTimeout,
        httpx.RemoteProtocolError,
        httpx.DecodingError,
        pytest.param('"a"\n"1', id="csv_cortado"),
        pytest.param("", id="csv_sin_cuerpo"),
    ],
)
def test_reintenta_lo_pasajero(falla):
    cliente, registro = _cliente(_falla_y_luego_responde(falla, veces=2))
    assert cliente.csv("jbjy-vk9h", {"$select": "a"}) == '"a"\n"1"\n'
    assert (cliente.peticiones, cliente.reintentos) == (3, 2)
    assert registro.esperas == [2, 4]


def test_se_rinde_al_septimo_intento():
    cliente, registro = _cliente(lambda r: httpx.Response(503))
    with pytest.raises(ErrorDeSocrata, match=r"jbjy-vk9h.*7 intentos.*503"):
        cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert (cliente.peticiones, cliente.reintentos) == (7, 6)
    assert registro.esperas == [2, 4, 8, 16, 32, 60]


def test_espera_lo_que_pide_la_api():
    respuestas = [httpx.Response(429, headers={"Retry-After": "30"}), _ok(None)]
    cliente, registro = _cliente(lambda r: respuestas.pop(0))
    cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert registro.esperas == [30]


@pytest.mark.parametrize("estado", [400, 401, 403, 404, 414])
def test_no_reintenta_lo_que_no_va_a_cambiar(estado):
    cliente, registro = _cliente(lambda r: httpx.Response(estado))
    with pytest.raises(ErrorDeSocrata, match=str(estado)):
        cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert (cliente.peticiones, cliente.reintentos) == (1, 0)
    assert registro.esperas == []


@pytest.mark.parametrize("estado", [401, 403])
def test_token_rechazado_manda_a_revisarlo(estado):
    cliente, _ = _cliente(lambda r: httpx.Response(estado), token=TOKEN)
    with pytest.raises(ErrorDeSocrata, match="SOCRATA_APP_TOKEN") as error:
        cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert ".env" in str(error.value) and "secrets de GitHub" in str(error.value)
    assert TOKEN not in str(error.value)


@pytest.mark.parametrize("estado", [401, 403])
def test_rechazo_sin_token_no_culpa_al_token(estado):
    cliente, _ = _cliente(lambda r: httpx.Response(estado))
    with pytest.raises(ErrorDeSocrata) as error:
        cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert "SOCRATA_APP_TOKEN" not in str(error.value)


def test_csv_cortado_tras_la_ultima_coma_no_se_acepta():
    """Es el corte que nadie más nota: la fila parece completa, con su última columna vacía."""
    cliente, _ = _cliente(lambda r: httpx.Response(200, text='"a","b"\n"1",'))
    with pytest.raises(ErrorDeSocrata, match=r"jbjy-vk9h.*7 intentos.*cortado"):
        cliente.csv("jbjy-vk9h", {"$select": "a,b"})


def test_csv_danado_se_reintenta_sin_mostrar_el_cuerpo(caplog):
    cuerpo = b'"a"\n"SECRETO\xff"\n'
    cliente, _ = _cliente(lambda r: httpx.Response(200, content=cuerpo))
    with pytest.raises(ErrorDeSocrata, match="7 intentos: el CSV llegó dañado") as error:
        cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert (cliente.peticiones, cliente.reintentos) == (7, 6)
    traza = "".join(traceback.format_exception(error.value))
    assert "UnicodeDecodeError" not in traza
    assert "SECRETO" not in traza + caplog.text


def test_csv_usa_la_codificacion_de_cada_respuesta():
    cuerpo = b'"a"\n"a\xf1o"\n'
    respuestas = [
        httpx.Response(200, content=cuerpo, headers={"Content-Type": f"text/csv; charset={codigo}"})
        for codigo in ("utf-8", "iso-8859-1")
    ]
    cliente, registro = _cliente(lambda r: respuestas.pop(0))
    assert cliente.csv("jbjy-vk9h", {"$select": "a"}) == '"a"\n"año"\n'
    assert registro.esperas == [2]


def test_el_reintento_queda_en_el_log(caplog):
    caplog.set_level(logging.WARNING, logger="radar")
    cliente, _ = _cliente(_falla_y_luego_responde(503, veces=1), token=TOKEN)
    cliente.csv("jbjy-vk9h", {"$select": "a", "$where": "id = 'FILTRO-FICTICIO'"})
    [registro] = caplog.records
    mensaje = registro.getMessage()
    for esperado in ("jbjy-vk9h", "503", "2 s"):
        assert esperado in mensaje
    for prohibido in ("http", "FILTRO-FICTICIO", TOKEN):
        assert prohibido not in mensaje


V1, V2 = "Mon, 21 Dec 2026 08:41:11 GMT", "Tue, 22 Dec 2026 08:40:02 GMT"


def test_recuerda_la_version_de_la_fuente():
    cliente, _ = _cliente(_con_versiones(V1, None, V1))
    assert cliente.version("jbjy-vk9h") is None
    for _ in range(3):  # una respuesta sin versión no prueba que la fuente cambiara
        cliente.csv("jbjy-vk9h", {"$select": "a"})
        assert cliente.version("jbjy-vk9h") == V1


def test_falla_si_la_fuente_cambia_entre_dos_respuestas():
    """El conteo y las páginas deben salir de la misma versión de los datos."""
    cliente, registro = _cliente(_con_versiones(V1, V2))
    cliente.contar("jbjy-vk9h", "a = 1")
    with pytest.raises(ErrorDeSocrata, match=r"jbjy-vk9h se actualizó.*[Vv]uelve a correr"):
        cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert registro.esperas == []  # repetir la petición traería otra vez la versión nueva


def test_nueva_descarga_acepta_otra_version():
    cliente, _ = _cliente(_con_versiones(V1, V2))
    cliente.csv("jbjy-vk9h", {"$select": "a"})
    cliente.nueva_descarga("jbjy-vk9h")
    cliente.csv("jbjy-vk9h", {"$select": "a"})
    assert cliente.version("jbjy-vk9h") == V2


def test_cada_dataset_tiene_su_version():
    cliente, _ = _cliente(_con_versiones(V1, V2, V1))
    for dataset_id in ("jbjy-vk9h", "p6dx-8zbt", "jbjy-vk9h"):
        cliente.csv(dataset_id, {"$select": "a"})
    assert (cliente.version("jbjy-vk9h"), cliente.version("p6dx-8zbt")) == (V1, V2)


@pytest.mark.parametrize("url", ["http://127.0.0.1:9", "https://radar.invalid"])
def test_las_pruebas_no_usan_internet(url):
    """La fixture ``sin_internet`` corta la conexión directa y la búsqueda del nombre."""
    cliente = ClienteSocrata(url_base=url, dormir=lambda _: None)
    with cliente, pytest.raises(RuntimeError, match="sin_internet") as error:
        cliente.contar("jbjy-vk9h", "a = 1")
    assert not isinstance(error.value, ErrorDeSocrata)
