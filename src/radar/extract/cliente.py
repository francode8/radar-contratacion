"""Cliente mínimo de la API Socrata (SODA 2.1) de datos.gov.co.

Pide CSV con los parámetros SoQL que recibe, cuenta filas con ``count(*)``, lee las columnas de
un dataset y pagina con ``$limit`` y ``$offset``, ordenando por ``:id``. Ese es el identificador
interno de cada fila: es único y estable, así que las páginas no repiten ni saltan filas.

- **Reintentos:** repite lo que puede ser pasajero, con esperas cada vez más largas (ver
  ``radar.extract.reintentos``). Lo que no va a cambiar falla de una vez.
- **Versión de la fuente:** cada respuesta dice de cuándo son los datos. Si cambian a mitad de una
  descarga, falla, porque mezclar páginas de dos versiones puede repetir o perder filas.
- **Token:** viaja solo en el encabezado ``X-App-Token``: nunca en la URL, en un log ni en un
  mensaje de error. Sin token la API responde igual, pero con una cuota menor.
"""

from __future__ import annotations

import csv
import io
import logging
import os
import time
from collections.abc import Callable, Iterator, Mapping
from types import TracebackType

import httpx

from radar import __version__
from radar.extract.reintentos import ESTADOS_PASAJEROS, segundos_de_espera

log = logging.getLogger(__name__)

URL_BASE = "https://www.datos.gov.co"
TAM_PAGINA = 50_000
# Contar o entregar 50.000 filas puede tardar; establecer la conexión, no.
TIEMPO_LIMITE = httpx.Timeout(120.0, connect=15.0)
# Fecha de los datos con que se atendió la petición: la copia que responde las consultas.
_ENCABEZADO_DE_VERSION = "X-SODA2-Secondary-Last-Modified"
_PARAMETROS_DE_PAGINACION = ("$limit", "$offset", "$order")


class ErrorDeSocrata(RuntimeError):
    """La consulta no está permitida o la API no pudo responder correctamente."""


class _FallaPasajera(Exception):
    """Un intento que falló, pero que puede salir bien si se repite."""

    def __init__(self, motivo: str, pista: str, retry_after: str | None = None) -> None:
        super().__init__(motivo)
        self.motivo = motivo
        self.pista = pista
        self.retry_after = retry_after


def contar_filas_csv(texto: str) -> int:
    """Filas de datos de un CSV, sin el encabezado; respeta los saltos de línea entre comillas."""
    return max(sum(1 for _ in csv.reader(io.StringIO(texto))) - 1, 0)


class ClienteSocrata:
    """Consultas de solo lectura a datos.gov.co."""

    def __init__(
        self,
        token: str | None = None,
        *,
        url_base: str = URL_BASE,
        timeout: httpx.Timeout = TIEMPO_LIMITE,
        transporte: httpx.BaseTransport | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._token = token.strip() if token and token.strip() else None
        encabezados = {"User-Agent": f"radar-contratacion/{__version__}"}
        if self._token is not None:
            encabezados["X-App-Token"] = self._token
        self._http = httpx.Client(
            base_url=url_base, timeout=timeout, headers=encabezados, transport=transporte
        )
        self._dormir = dormir
        self._versiones: dict[str, str] = {}
        self.peticiones = 0  # peticiones HTTP hechas, con los reintentos
        self.reintentos = 0

    @classmethod
    def desde_entorno(cls, **opciones) -> ClienteSocrata:
        """Crea el cliente con el token de ``SOCRATA_APP_TOKEN``, si existe."""
        return cls(os.environ.get("SOCRATA_APP_TOKEN"), **opciones)

    @property
    def con_token(self) -> bool:
        return self._token is not None

    def nueva_descarga(self, dataset_id: str) -> None:
        """Olvida la versión vista del dataset: la fija la próxima respuesta."""
        self._versiones.pop(dataset_id, None)

    def version(self, dataset_id: str) -> str | None:
        """La fecha de los datos de la descarga en curso, como la publica la API."""
        return self._versiones.get(dataset_id)

    def csv(self, dataset_id: str, parametros: Mapping[str, str]) -> str:
        """Pide un CSV con selección explícita de columnas y sin parámetros reservados."""
        seleccion = parametros.get("$select", "")
        if not seleccion.strip() or "*" in seleccion:
            raise ErrorDeSocrata("El CSV requiere un $select explícito sin comodines.")
        if "$query" in parametros or any(clave.startswith("$$") for clave in parametros):
            raise ErrorDeSocrata("No se admiten $query ni parámetros reservados en el CSV.")
        return self._get(f"/resource/{dataset_id}.csv", parametros, dataset_id).text

    def contar(self, dataset_id: str, where: str) -> int:
        """Cuántas filas cumplen ``where``, contadas por la API."""
        parametros = {"$select": "count(*) AS n", "$where": where}
        respuesta = self._get(f"/resource/{dataset_id}.json", parametros, dataset_id)
        try:
            return int(respuesta.json()[0]["n"])
        except (ValueError, KeyError, IndexError, TypeError) as error:
            mensaje = (
                f"Respuesta inesperada al contar las filas de {dataset_id}: {type(error).__name__}"
            )
            raise ErrorDeSocrata(self._sin_token(mensaje)[:200]) from None

    def esquema(self, dataset_id: str) -> dict[str, str]:
        """Las columnas que publica la fuente, con su tipo: ``{nombre: tipo}``.

        La ficha del dataset también trae valores reales de cada columna. Solo se leen el nombre
        y el tipo; el resto no sale de aquí.
        """
        respuesta = self._get(f"/api/views/{dataset_id}.json", {}, dataset_id)
        try:
            columnas = {c["fieldName"]: c["dataTypeName"] for c in respuesta.json()["columns"]}
        except (ValueError, KeyError, TypeError):
            columnas = {}
        if not columnas:
            raise ErrorDeSocrata(f"Respuesta inesperada al leer las columnas de {dataset_id}.")
        return columnas

    def paginas_csv(
        self,
        dataset_id: str,
        parametros: Mapping[str, str],
        tam_pagina: int = TAM_PAGINA,
        *,
        incluir_vacias: bool = False,
    ) -> Iterator[str]:
        """Entrega las páginas con filas y, si se pide, también la vacía para validar su encabezado.

        Termina cuando una página trae menos de ``tam_pagina`` filas. Si la última página viene
        llena, pide una más para confirmar que no quedan filas.
        """
        propios = [p for p in _PARAMETROS_DE_PAGINACION if p in parametros]
        if propios:
            raise ValueError(f"paginas_csv maneja {', '.join(propios)} por su cuenta; no los pases")
        if tam_pagina < 1:
            raise ValueError(f"tam_pagina debe ser positivo, no {tam_pagina}")
        offset = 0
        while True:
            pagina = {
                **parametros,
                "$order": ":id",
                "$limit": str(tam_pagina),
                "$offset": str(offset),
            }
            texto = self.csv(dataset_id, pagina)
            filas = contar_filas_csv(texto)
            if filas or incluir_vacias:
                yield texto
            if filas < tam_pagina:
                return
            offset += tam_pagina

    def cerrar(self) -> None:
        self._http.close()

    def __enter__(self) -> ClienteSocrata:
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        valor: BaseException | None,
        traza: TracebackType | None,
    ) -> None:
        self.cerrar()

    def _get(self, ruta: str, parametros: Mapping[str, str], dataset_id: str) -> httpx.Response:
        """Hace la petición y, si la falla es pasajera, espera y la repite."""
        if self._token and any(self._token in valor for valor in parametros.values()):
            raise ErrorDeSocrata("El token solo puede viajar en el encabezado.")
        intentos = 0
        while True:
            intentos += 1
            self.peticiones += 1
            try:
                respuesta = self._intentar(ruta, parametros, dataset_id)
            except _FallaPasajera as error:
                falla = error
            else:
                self._vigilar_version(respuesta, dataset_id)
                return respuesta
            espera = segundos_de_espera(intentos, falla.retry_after)
            if espera is None:
                raise ErrorDeSocrata(
                    f"No se pudo consultar {dataset_id} en datos.gov.co tras {intentos} intentos: "
                    f"{falla.motivo}. {falla.pista}"
                )
            log.warning("%s: %s. Se repite en %g s.", dataset_id, falla.motivo, espera)
            self.reintentos += 1
            self._dormir(espera)

    def _intentar(
        self, ruta: str, parametros: Mapping[str, str], dataset_id: str
    ) -> httpx.Response:
        """Un solo intento. Los errores no llevan la URL, el cuerpo ni el token."""
        try:
            respuesta = self._http.get(ruta, params=dict(parametros))
        except (httpx.TransportError, httpx.DecodingError) as error:
            raise _FallaPasajera(
                f"falló la conexión ({type(error).__name__})",
                "Revisa tu conexión y vuelve a correr.",
            ) from None
        estado = respuesta.status_code
        if estado in ESTADOS_PASAJEROS:
            raise _FallaPasajera(
                f"la API respondió {estado}",
                self._pista(estado),
                respuesta.headers.get("Retry-After"),
            )
        if estado != 200:
            raise ErrorDeSocrata(
                f"La API respondió {estado} al consultar {dataset_id}. {self._pista(estado)}"
            )
        if ruta.endswith(".csv"):
            # respuesta.text sustituye los bytes ilegibles y podría cambiar un ID.
            try:
                texto = respuesta.content.decode(respuesta.encoding or "utf-8")
            except UnicodeDecodeError:
                raise _FallaPasajera("el CSV llegó dañado", "Inténtalo más tarde.") from None
            # Todo CSV de la API termina en salto de línea. Si se corta tras una coma, la última
            # fila parece completa, con su última columna vacía, y el conteo de filas cuadra.
            if not texto.endswith("\n"):
                raise _FallaPasajera("el CSV llegó cortado", "Inténtalo más tarde.")
        return respuesta

    def _pista(self, estado: int) -> str:
        """Qué hacer ante un estado HTTP de error."""
        if estado in (401, 403) and self.con_token:
            return "Rechazó el token: revisa SOCRATA_APP_TOKEN en .env o en los secrets de GitHub."
        if estado == 414:
            return "La URL es demasiado larga: usa lotes más pequeños (--tam-lote)."
        if estado == 429:
            return (
                "Limitó las peticiones. Sin token la cuota es menor: agrega SOCRATA_APP_TOKEN a "
                ".env o a los secrets de GitHub, o espera unos minutos si ya lo usas."
            )
        if estado in ESTADOS_PASAJEROS:
            return "Inténtalo más tarde."
        return "Revisa la consulta o inténtalo más tarde."

    def _vigilar_version(self, respuesta: httpx.Response, dataset_id: str) -> None:
        """Falla si los datos cambiaron desde la primera respuesta de esta descarga."""
        version = respuesta.headers.get(_ENCABEZADO_DE_VERSION)
        if version is None:
            return
        if self._versiones.setdefault(dataset_id, version) != version:
            raise ErrorDeSocrata(
                f"La fuente {dataset_id} se actualizó durante la descarga y las filas ya bajadas "
                "son de la versión anterior. Vuelve a correrla."
            )

    def _sin_token(self, texto: str) -> str:
        """Borra el token del diagnóstico completo antes de recortarlo. Se omite el cuerpo."""
        return texto.replace(self._token, "[token]") if self._token else texto
