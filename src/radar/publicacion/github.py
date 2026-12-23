"""Cliente mínimo de los releases de GitHub: lo justo para publicar los datos.

- **Reintentos.** Lo pasajero se repite solo donde repetir no hace daño: leer, borrar y publicar.
  Crear y subir no se repiten aquí, porque si la respuesta se pierde no se sabe si quedó hecho:
  ``radar.publicacion.release`` empieza otro borrador desde cero.
- **Token.** Viaja solo en el encabezado y solo a la API. Los archivos publicados se bajan sin
  sesión, como los baja cualquiera. Ningún error lo muestra.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx

from radar import __version__
from radar.extract.reintentos import ESTADOS_PASAJEROS, segundos_de_espera

API = "https://api.github.com"
SUBIDAS = "https://uploads.github.com"
WEB = "https://github.com"
VERSION_DE_LA_API = "2022-11-28"
# Un archivo pesa hasta 13 MB; establecer la conexión no debe tardar.
TIEMPO_LIMITE = httpx.Timeout(120.0, connect=15.0)
_POR_PAGINA = 100


class ErrorDeGitHub(RuntimeError):
    """GitHub no hizo lo que se le pidió. ``pasajero`` dice si puede salir bien al repetirlo."""

    def __init__(self, mensaje: str, *, estado: int | None = None, pasajero: bool = False) -> None:
        super().__init__(mensaje)
        self.estado = estado
        self.pasajero = pasajero


@dataclass(frozen=True)
class Release:
    """``archivos`` va de nombre a URL, y solo trae los que terminaron de subir.

    ``publicado`` falta en los borradores.
    """

    id: int
    etiqueta: str
    borrador: bool
    previo: bool
    publicado: datetime | None
    archivos: Mapping[str, str]


class ClienteGitHub:
    """Los releases de un repositorio. Sin ``token`` solo lee lo público."""

    def __init__(
        self,
        repositorio: str,
        token: str | None = None,
        *,
        transporte: httpx.BaseTransport | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self.repositorio = repositorio
        self.dormir = dormir
        comunes = {"User-Agent": f"radar-contratacion/{__version__}"}
        de_la_api = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": VERSION_DE_LA_API,
        }
        if token:
            de_la_api["Authorization"] = f"Bearer {token}"
        self._api = httpx.Client(
            headers={**comunes, **de_la_api}, timeout=TIEMPO_LIMITE, transport=transporte
        )
        self._web = httpx.Client(
            headers=comunes, timeout=TIEMPO_LIMITE, transport=transporte, follow_redirects=True
        )

    def releases(self) -> list[Release]:
        """Todos, también los borradores si el token puede escribir."""
        releases: list[Release] = []
        pagina = 1
        while True:
            datos = self._pedir(
                "leer los releases",
                "GET",
                self._ruta(),
                params={"per_page": _POR_PAGINA, "page": pagina},
            )
            releases += [_release(uno) for uno in datos]
            if len(datos) < _POR_PAGINA:
                return releases
            pagina += 1

    def latest(self) -> Release:
        """El release al que lleva ``releases/latest``, que es de donde lee el tablero."""
        return _release(self._pedir("leer latest", "GET", f"{self._ruta()}/latest"))

    def existe_la_etiqueta(self, etiqueta: str) -> bool:
        """Si git ya la tiene. Borrar un release no borra la suya, y los borradores no la crean."""
        ruta = f"{API}/repos/{self.repositorio}/git/ref/tags/{etiqueta}"
        try:
            self._pedir("buscar la etiqueta", "GET", ruta)
        except ErrorDeGitHub as error:
            if error.estado != 404:
                raise
            return False
        return True

    def crear_borrador(self, etiqueta: str, titulo: str, notas: str, commit: str | None) -> Release:
        """Un release que solo ve quien puede escribir en el repositorio.

        Sin ``commit``, la etiqueta quedaría en ``main``. GitHub responde 404 si los flujos de
        ``commit`` no son los de ``main``, y por eso un ensayo desde otra rama no lo da.
        """
        datos = {"tag_name": etiqueta, "name": titulo, "body": notas, "draft": True}
        if commit is not None:
            datos["target_commitish"] = commit
        return _release(
            self._pedir("crear el borrador", "POST", self._ruta(), repetir=False, json=datos)
        )

    def subir(self, release: Release, archivo: Path) -> str:
        """Sube un archivo y devuelve el SHA-256 de lo que guardó GitHub."""
        datos = self._pedir(
            f"subir {archivo.name}",
            "POST",
            f"{SUBIDAS}/repos/{self.repositorio}/releases/{release.id}/assets",
            repetir=False,
            params={"name": archivo.name},
            headers={"Content-Type": "application/vnd.apache.parquet"},
            content=archivo.read_bytes(),
        )
        return (datos.get("digest") or "").removeprefix("sha256:")

    def publicar(self, release: Release) -> None:
        """Hace visible el borrador y lo marca como *latest*, en un solo cambio."""
        datos = {"draft": False, "make_latest": "true"}
        self._pedir("publicar el release", "PATCH", self._ruta(release), json=datos)

    def borrar(self, release: Release) -> None:
        try:
            self._pedir("borrar un borrador", "DELETE", self._ruta(release))
        except ErrorDeGitHub as error:
            if error.estado != 404:  # si ya no está, lo borró un intento sin respuesta
                raise

    def descargar(self, url: str, destino: Path, *, repetir: bool = True) -> None:
        """Baja un archivo publicado, sin sesión."""
        respuesta = self._repetir(f"bajar {destino.name}", self._web, "GET", url, repetir=repetir)
        destino.write_bytes(respuesta.content)

    def url_de_latest(self, archivo: str) -> str:
        """La que usa Power BI: siempre lleva al último release."""
        return f"{WEB}/{self.repositorio}/releases/latest/download/{archivo}"

    def _ruta(self, release: Release | None = None) -> str:
        ruta = f"{API}/repos/{self.repositorio}/releases"
        return ruta if release is None else f"{ruta}/{release.id}"

    def _pedir(self, que: str, metodo: str, url: str, *, repetir: bool = True, **opciones):
        """Una petición a la API. Devuelve su JSON, o ``None`` si responde vacía."""
        respuesta = self._repetir(que, self._api, metodo, url, repetir=repetir, **opciones)
        if respuesta.status_code == 204:
            return None
        try:
            return respuesta.json()
        except ValueError:
            raise ErrorDeGitHub(
                f"No se pudo {que}: GitHub respondió algo que no es JSON.", pasajero=True
            ) from None

    def _repetir(
        self,
        que: str,
        cliente: httpx.Client,
        metodo: str,
        url: str,
        *,
        repetir: bool = True,
        **opciones,
    ) -> httpx.Response:
        intentos = 0
        while True:
            intentos += 1
            retry_after = None
            try:
                respuesta = cliente.request(metodo, url, **opciones)
            except (httpx.TransportError, httpx.DecodingError) as error:
                falla = ErrorDeGitHub(
                    f"No se pudo {que}: falló la conexión con GitHub ({type(error).__name__}).",
                    pasajero=True,
                )
            else:
                if respuesta.is_success:
                    return respuesta
                falla = _falla(que, metodo, respuesta.status_code)
                retry_after = respuesta.headers.get("Retry-After")
            espera = segundos_de_espera(intentos, retry_after)
            if not (repetir and falla.pasajero) or espera is None:
                raise falla
            self.dormir(espera)


def _falla(que: str, metodo: str, estado: int) -> ErrorDeGitHub:
    """El error de una respuesta, sin su cuerpo: solo qué se pedía, el estado y qué hacer."""
    pasajero = estado in ESTADOS_PASAJEROS
    if pasajero:
        pista = " Inténtalo más tarde."
    elif metodo in ("POST", "PATCH") and estado in (403, 404):
        pista = (
            " Pasa si main cambió un flujo de .github/workflows/ durante la corrida. Repetirla usa "
            "el mismo código: lanza una corrida nueva desde main, con hasta=publicar. Si pasa otra "
            "vez, revisa que el job tenga contents: write."
        )
    else:
        pista = ""
    return ErrorDeGitHub(
        f"No se pudo {que}: GitHub respondió {estado}.{pista}", estado=estado, pasajero=pasajero
    )


def _release(datos: dict) -> Release:
    publicado = datos["published_at"]
    return Release(
        id=datos["id"],
        etiqueta=datos["tag_name"],
        borrador=datos["draft"],
        previo=datos["prerelease"],
        publicado=datetime.fromisoformat(publicado) if publicado else None,
        archivos={
            uno["name"]: uno["browser_download_url"]
            for uno in datos["assets"]
            if uno["state"] == "uploaded"
        },
    )
