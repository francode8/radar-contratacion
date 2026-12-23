"""Un GitHub inventado, en memoria, para probar la publicación sin salir a internet.

Guarda releases y archivos, y sirve lo que ve cualquiera en ``releases/latest/download/``. Con
``fallas`` se le pide que falle en un punto exacto: ``"listar"``, ``"etiqueta"``, ``"crear"``,
``"subir <archivo>"``, ``"publicar"``, ``"borrar"``, ``"bajar"`` o ``"bajar de latest"``.

Las etiquetas de git viven aparte, como en GitHub: publicar un release crea la suya, y borrarlo no
la borra.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import httpx

REPOSITORIO = "alguien/radar"
TOKEN = "token-inventado-para-las-pruebas"
_API = f"/repos/{REPOSITORIO}/releases"
_ETIQUETAS = f"/repos/{REPOSITORIO}/git/ref/tags/"
_WEB = f"/{REPOSITORIO}/releases"


@dataclass
class Falla:
    """Cómo falla una operación, y cuántas veces. Después responde bien.

    - ``caída``: no hace nada y responde 502.
    - ``se pierde``: lo hace, y la respuesta no llega.
    - ``se cae``: lo hace, la respuesta no llega y desde ahí tampoco lista los releases.
    - ``404``: lo que responde GitHub si el token no puede hacerlo.
    - ``a medias``: el archivo queda vacío y sin terminar, y responde 502.
    - ``otro contenido``: guarda algo distinto de lo que se le mandó.
    """

    modo: str
    veces: int = 10**6


@dataclass
class GitHubFalso:
    fallas: dict[str, Falla] = field(default_factory=dict)
    latest_atrasado: int = 0  # cuántas descargas de latest traen todavía el release de antes
    releases: dict[int, dict] = field(default_factory=dict)
    latest: int | None = None
    etiquetas_de_git: set[str] = field(default_factory=set)
    pedidos: list[str] = field(default_factory=list)
    _latest_antes: int | None = None
    _reloj: datetime = datetime(2026, 12, 23, 2, 27, tzinfo=UTC)

    def agregar(
        self,
        etiqueta: str,
        archivos: dict[str, bytes] | None = None,
        *,
        borrador: bool = False,
        previo: bool = False,
        latest: bool = False,
    ) -> dict:
        """Un release que ya estaba en el repositorio."""
        release = self._crear({"tag_name": etiqueta, "draft": True, "prerelease": previo})
        for nombre, contenido in (archivos or {}).items():
            release["archivos"][nombre] = ("uploaded", contenido)
        if not borrador:
            self._publicar(release, latest=latest)
        return release

    def etiquetas(self, *, borrador: bool) -> list[str]:
        return [r["tag_name"] for r in self.releases.values() if r["draft"] is borrador]

    @property
    def etiqueta_latest(self) -> str:
        return self.releases[self.latest]["tag_name"]

    @property
    def escrituras(self) -> list[str]:
        """Los pedidos que cambian algo."""
        return [pedido for pedido in self.pedidos if not pedido.startswith("GET ")]

    # --- Lo que responde ------------------------------------------------------------------------

    def atender(self, pedido: httpx.Request) -> httpx.Response:
        ruta = pedido.url.path
        self.pedidos.append(f"{pedido.method} {pedido.url.host}{ruta}")
        if pedido.url.host == "github.com":
            # Lo que baja cualquiera se baja sin sesión: el token no hace falta y no debe viajar.
            assert "Authorization" not in pedido.headers
            de_latest = " de latest" if "/latest/" in ruta else ""
            return self._con_fallas(f"bajar{de_latest}", lambda: self._bajar(ruta))
        con_permiso = pedido.headers.get("Authorization") == f"Bearer {TOKEN}"
        if pedido.method == "GET" and ruta == _API:
            pagina = int(pedido.url.params.get("page", 1)), int(pedido.url.params["per_page"])
            return self._con_fallas("listar", lambda: self._listar(con_permiso, *pagina))
        if pedido.method == "GET" and ruta == f"{_API}/latest":
            return httpx.Response(200, json=self._json(self.releases[self.latest]))
        if pedido.method == "GET" and ruta.startswith(_ETIQUETAS):
            existe = ruta.removeprefix(_ETIQUETAS) in self.etiquetas_de_git
            return self._con_fallas(
                "etiqueta", lambda: httpx.Response(200 if existe else 404, json={})
            )
        if not con_permiso:
            return httpx.Response(401, json={"message": "Bad credentials"})
        if pedido.method == "POST" and pedido.url.host == "uploads.github.com":
            numero, nombre = int(ruta.split("/")[-2]), pedido.url.params["name"]
            return self._subir(self.releases[numero], nombre, pedido.content)
        datos = json.loads(pedido.content) if pedido.content else {}
        if pedido.method == "POST" and ruta == _API:
            return self._con_fallas(
                "crear", lambda: httpx.Response(201, json=self._json(self._crear(datos)))
            )
        release = self.releases.get(int(ruta.rsplit("/", 1)[1]))
        if release is None:
            return httpx.Response(404, json={"message": "Not Found"})
        if pedido.method == "DELETE":
            return self._con_fallas("borrar", lambda: self._borrar(release))
        assert (pedido.method, datos) == ("PATCH", {"draft": False, "make_latest": "true"})
        return self._con_fallas("publicar", lambda: self._publicar(release, latest=True))

    def _con_fallas(self, operacion: str, hacer: Callable[[], httpx.Response]) -> httpx.Response:
        falla = self.fallas.get(operacion)
        if falla is None or falla.veces == 0:
            return hacer()
        falla.veces -= 1
        if falla.modo in ("se pierde", "se cae"):
            hacer()
            if falla.modo == "se cae":
                self.fallas["listar"] = Falla("caída")
            # El texto de un error de httpx puede traer un encabezado, y con él el token.
            raise httpx.ReadTimeout(f"la respuesta no llegó: Bearer {TOKEN}")
        estado = {"caída": 502, "404": 404}[falla.modo]
        return httpx.Response(estado, json={"message": "algo salió mal"})

    def _listar(self, con_permiso: bool, pagina: int, por_pagina: int) -> httpx.Response:
        visibles = [r for r in self.releases.values() if con_permiso or not r["draft"]]
        desde = (pagina - 1) * por_pagina
        return httpx.Response(
            200, json=[self._json(r) for r in visibles[::-1][desde : desde + por_pagina]]
        )

    def _subir(self, release: dict, nombre: str, contenido: bytes) -> httpx.Response:
        if nombre in release["archivos"]:
            return httpx.Response(422, json={"errors": [{"code": "already_exists"}]})

        def guardar(estado: str = "uploaded", contenido: bytes = contenido) -> httpx.Response:
            release["archivos"][nombre] = (estado, contenido)
            (archivo,) = [a for a in self._json(release)["assets"] if a["name"] == nombre]
            return httpx.Response(201, json=archivo)

        falla = self.fallas.get(f"subir {nombre}")
        if falla and falla.veces and falla.modo in ("a medias", "otro contenido"):
            falla.veces -= 1
            if falla.modo == "otro contenido":
                return guardar(contenido=contenido + b"!")
            guardar("starter", b"")
            return httpx.Response(502)
        return self._con_fallas(f"subir {nombre}", guardar)

    def _bajar(self, ruta: str) -> httpx.Response:
        *_, etiqueta, nombre = ruta.split("/")
        if ruta.startswith(f"{_WEB}/latest/download/"):
            numero = self.latest
            if self.latest_atrasado and self._latest_antes is not None:
                self.latest_atrasado -= 1
                numero = self._latest_antes
            release = self.releases.get(numero)
        else:
            publicados = [r for r in self.releases.values() if not r["draft"]]
            release = next((r for r in publicados if r["tag_name"] == etiqueta), None)
        if release is None or nombre not in release["archivos"]:
            return httpx.Response(404)
        return httpx.Response(200, content=release["archivos"][nombre][1])

    def _crear(self, datos: dict) -> dict:
        numero = len(self.pedidos) * 1000 + len(self.releases) + 1
        self.releases[numero] = {
            "id": numero,
            "prerelease": False,
            "published_at": None,
            "archivos": {},
            **datos,
        }
        return self.releases[numero]

    def _borrar(self, release: dict) -> httpx.Response:
        del self.releases[release["id"]]
        return httpx.Response(204)

    def _publicar(self, release: dict, *, latest: bool) -> httpx.Response:
        self._reloj += timedelta(days=1)
        if release["draft"]:
            release.update(draft=False, published_at=self._reloj.strftime("%Y-%m-%dT%H:%M:%SZ"))
            self.etiquetas_de_git.add(release["tag_name"])
        if latest:
            if self.latest != release["id"]:
                self._latest_antes = self.latest
            self.latest = release["id"]
        return httpx.Response(200, json=self._json(release))

    def _json(self, release: dict) -> dict:
        assets = [
            {
                "name": nombre,
                "state": estado,
                "size": len(contenido),
                "digest": f"sha256:{hashlib.sha256(contenido).hexdigest()}",
                "browser_download_url": (
                    f"https://github.com{_WEB}/download/{release['tag_name']}/{nombre}"
                ),
            }
            for nombre, (estado, contenido) in release["archivos"].items()
        ]
        return {**{k: v for k, v in release.items() if k != "archivos"}, "assets": assets}
