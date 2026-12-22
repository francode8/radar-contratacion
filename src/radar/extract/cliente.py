"""Cliente mínimo de la API Socrata (SODA 2.1) de datos.gov.co.

Hace tres cosas: pide CSV con los parámetros SoQL que recibe, cuenta filas con ``count(*)`` y
pagina con ``$limit`` y ``$offset``, ordenando por ``:id``. Ese es el identificador interno de
cada fila: es único y estable, así que las páginas no repiten ni saltan filas.

El token de aplicación viaja solo en el encabezado ``X-App-Token``: nunca en la URL, en un log
ni en un mensaje de error. Sin token la API responde igual, pero con una cuota menor.

Falta a propósito, y llega en la F3: reintentos con espera exponencial, manifiesto y contrato
de esquema. Si la API falla, el error lo dice claramente y basta con volver a correr.
"""

from __future__ import annotations

import csv
import io
import os
from collections.abc import Iterator, Mapping
from types import TracebackType

import httpx

from radar import __version__

URL_BASE = "https://www.datos.gov.co"
TAM_PAGINA = 50_000
_PARAMETROS_DE_PAGINACION = ("$limit", "$offset", "$order")
_PISTAS = {
    414: "la URL es demasiado larga; usa lotes más pequeños (--tam-lote)",
    429: (
        "la API limitó las peticiones. Sin token la cuota es menor: agrega SOCRATA_APP_TOKEN "
        "a .env, o espera unos minutos si ya lo usas"
    ),
}


class ErrorDeSocrata(RuntimeError):
    """La consulta no está permitida o la API no pudo responder correctamente."""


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
        timeout: float = 120.0,
        transporte: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = token.strip() if token and token.strip() else None
        encabezados = {"User-Agent": f"radar-contratacion/{__version__}"}
        if self._token is not None:
            encabezados["X-App-Token"] = self._token
        self._http = httpx.Client(
            base_url=url_base, timeout=timeout, headers=encabezados, transport=transporte
        )
        self.peticiones = 0  # peticiones HTTP hechas, para el resumen de cada descarga

    @classmethod
    def desde_entorno(cls, **opciones) -> ClienteSocrata:
        """Crea el cliente con el token de ``SOCRATA_APP_TOKEN``, si existe."""
        return cls(os.environ.get("SOCRATA_APP_TOKEN"), **opciones)

    @property
    def con_token(self) -> bool:
        return self._token is not None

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
        if self._token and any(self._token in valor for valor in parametros.values()):
            raise ErrorDeSocrata("El token solo puede viajar en el encabezado.")
        self.peticiones += 1
        try:
            respuesta = self._http.get(ruta, params=dict(parametros))
        except httpx.TransportError as error:
            mensaje = (
                f"No se pudo consultar {dataset_id} en datos.gov.co ({type(error).__name__}). "
                "Revisa la conexión y vuelve a correr."
            )
            raise ErrorDeSocrata(self._sin_token(mensaje)) from None
        estado = respuesta.status_code
        if estado != 200:
            pista = _PISTAS.get(estado, "revisa la consulta o inténtalo más tarde")
            mensaje = f"La API respondió {estado} al consultar {dataset_id}: {pista}."
            raise ErrorDeSocrata(self._sin_token(mensaje)[:300]) from None
        return respuesta

    def _sin_token(self, texto: str) -> str:
        """Borra el token del diagnóstico completo antes de recortarlo. Se omite el cuerpo."""
        return texto.replace(self._token, "[token]") if self._token else texto
