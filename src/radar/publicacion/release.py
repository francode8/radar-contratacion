"""El release de los datos: sale con todos sus archivos o no sale.

``latest`` es lo que lee el tablero, así que nunca puede quedar a medias. El orden es:

1. **Comparar** la foto nueva con la del último release que trae datos (``revisar``). Si hay un
   impedimento, no se toca nada.
2. **Subir a un borrador,** que solo ve quien puede escribir en el repositorio, y comprobar el
   SHA-256 de cada archivo. Antes se borran los borradores de datos que dejó otra corrida.
3. **Publicar** con un solo cambio, que lo hace visible y lo marca como *latest*.
4. **Bajar cada archivo desde latest,** sin sesión, y comprobar que es el que se subió.

Si algo falla antes del paso 3, ``latest`` sigue igual. Repetir la corrida no hace daño: una foto
que ya está publicada no se vuelve a publicar, y una más vieja no puede tapar a una nueva.

Si los datos de hoy ya salieron, pero ``latest`` lleva a otro release, falla y dice cómo corregirlo.
No lo cambia sola: alguien pudo hacerlo a propósito.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from radar.export.parquet import ATRIBUCION, EXPORTABLES, LICENCIA
from radar.extract.manifiesto import sha256
from radar.publicacion.github import WEB, ClienteGitHub, ErrorDeGitHub, Release
from radar.publicacion.novedades import Novedades, comparar, en_markdown, impedimentos

ARCHIVOS = tuple(f"{exportable.tabla}.parquet" for exportable in EXPORTABLES)
# Los que hacen falta para comparar. No se exigen todos: el día que se agregue una tabla, ningún
# release anterior la tendrá.
COMPARADOS = frozenset({"fct_contratos.parquet", "fct_modificaciones.parquet"})
# Los releases de datos se llaman datos-AAAA-MM-DD. Los de código, vX.Y.Z.
PREFIJO = "datos-"

# El de cada página del tablero (docs/diseno_tecnico.md, §11). Va completo donde haya alertas.
AVISO = (
    "Las alertas son señales calculadas con reglas sobre datos públicos de SECOP II. "
    "No constituyen prueba ni indicio de irregularidad: pueden tener causas legítimas o deberse a "
    "errores de captura en la fuente. Verifique siempre el expediente en SECOP II antes de sacar "
    "conclusiones. Fuente: Colombia Compra Eficiente, datos.gov.co (CC BY-SA 4.0)."
)

INTENTOS = 3
ESPERA_ENTRE_INTENTOS = 30.0
# GitHub puede tardar en mostrar el cambio en latest: cinco minutos en total.
ESPERAS_DE_LATEST = (5.0, 10.0, 15.0, 30.0, 60.0, 60.0, 120.0)


class ErrorDePublicacion(RuntimeError):
    """La foto no se puede publicar, o no se pudo comprobar lo publicado."""


@dataclass(frozen=True)
class Revision:
    """La foto nueva frente a la publicada. Sin ``motivos``, se puede publicar."""

    anterior: Release
    novedades: Novedades
    motivos: tuple[str, ...]

    @property
    def ya_publicada(self) -> bool:
        return self.novedades.hasta == self.novedades.desde


def fecha_de_la_foto(carpeta: Path) -> date:
    """La fecha de extracción de los archivos de ``carpeta``: están todos y es la misma."""
    faltan = [nombre for nombre in ARCHIVOS if not (carpeta / nombre).is_file()]
    if faltan:
        raise ErrorDePublicacion(f"Falta {', '.join(faltan)} en {carpeta}; corre make export.")
    fechas = sorted({_fecha_de(carpeta / nombre) for nombre in ARCHIVOS})
    if len(fechas) > 1:
        raise ErrorDePublicacion(
            f"Los archivos no son de la misma foto: hay de {' y '.join(fechas)}. Corre make export."
        )
    return date.fromisoformat(fechas[0])


def anterior(releases: Iterable[Release]) -> Release:
    """El de la foto más reciente que trae con qué comparar, aunque *latest* sea otro."""
    con_datos = [
        r for r in releases if r.publicado and not r.previo and set(r.archivos) >= COMPARADOS
    ]
    if not con_datos:
        raise ErrorDePublicacion(
            "No hay un release publicado con el cual comparar. El primero se publica a mano."
        )
    return max(con_datos, key=_de_cuando_es)


def hace_falta(github: ClienteGitHub, evento: str, hoy: date) -> bool:
    """Si esta corrida debe trabajar: siempre a mano, y sola si la semana aún no tiene datos."""
    if evento != "schedule":
        return True
    lunes = hoy - timedelta(days=hoy.weekday())
    de_la_semana = [
        release
        for release in github.releases()
        if release.publicado
        and not release.previo
        and not _faltan(release)
        and (dia := _dia_de_la_etiqueta(release))
        and lunes <= dia <= hoy
    ]
    if not de_la_semana:
        return True
    _exigir_que_se_lea(github, max(de_la_semana, key=_de_cuando_es))
    return False


def revisar(github: ClienteGitHub, carpeta: Path) -> Revision:
    """Compara la foto de ``carpeta`` con la publicada. No cambia nada."""
    fecha_de_la_foto(carpeta)
    previo = anterior(github.releases())
    with TemporaryDirectory() as temporal:
        for nombre in COMPARADOS:
            github.descargar(previo.archivos[nombre], Path(temporal) / nombre)
        novedades = comparar(Path(temporal), carpeta)
    motivos = impedimentos(novedades)
    if novedades.hasta < novedades.desde:
        motivos.insert(
            0,
            f"La foto es del {novedades.hasta}, más vieja que la publicada en {previo.etiqueta}, "
            f"del {novedades.desde}.",
        )
    return Revision(previo, novedades, tuple(motivos))


def publicar(
    github: ClienteGitHub, carpeta: Path, *, commit: str | None, borrador: bool = False
) -> str:
    """Publica la foto de ``carpeta``, o la deja en un borrador. Devuelve qué hizo."""
    revision = revisar(github, carpeta)
    fecha = revision.novedades.hasta
    if revision.motivos:
        raise ErrorDePublicacion(f"No se publica nada. {' '.join(revision.motivos)}")
    if revision.ya_publicada:
        _exigir_que_se_lea(github, revision.anterior)
        return f"La foto del {fecha} ya está publicada en {revision.anterior.etiqueta}."
    etiqueta = f"{PREFIJO}{fecha}"
    if github.existe_la_etiqueta(etiqueta):
        raise ErrorDePublicacion(
            f"Ya existe la etiqueta {etiqueta}, de un release borrado o sin terminar. GitHub no la "
            "movería, y los datos quedarían con el código de esa vez. Bórrala y repite la corrida: "
            f"gh release delete {etiqueta} --cleanup-tag. Si el release ya no está: "
            f"git push origin --delete {etiqueta}"
        )
    huellas = {nombre: sha256(carpeta / nombre) for nombre in ARCHIVOS}
    notas = _notas(github.repositorio, revision.novedades, commit)
    nuevo = _borrador_completo(github, carpeta, huellas, etiqueta, notas, commit)
    if borrador:
        return f"Quedó el borrador {etiqueta}, con {len(huellas)} archivos comprobados."
    _hacer_visible(github, nuevo)
    _comprobar_latest(github, etiqueta, huellas)
    return f"Publicado {etiqueta}, con {len(huellas)} archivos, y latest ya lleva a ellos."


def _borrador_completo(
    github: ClienteGitHub,
    carpeta: Path,
    huellas: Mapping[str, str],
    etiqueta: str,
    notas: str,
    commit: str | None,
) -> Release:
    """Un borrador con todos los archivos, comprobados. Si algo falla, empieza otro desde cero."""
    intento = 1
    while True:
        for release in github.releases():
            if release.borrador and _dia_de_la_etiqueta(release):
                github.borrar(release)
        try:
            nuevo = github.crear_borrador(
                etiqueta, f"Datos del {etiqueta.removeprefix(PREFIJO)}", notas, commit
            )
            for nombre, huella in huellas.items():
                if github.subir(nuevo, carpeta / nombre) != huella:
                    raise ErrorDeGitHub(
                        f"GitHub no confirmó que {nombre} quedó igual.", pasajero=True
                    )
            return nuevo
        except ErrorDeGitHub as error:
            if not error.pasajero or intento == INTENTOS:
                raise
        github.dormir(ESPERA_ENTRE_INTENTOS * intento)
        intento += 1


def _hacer_visible(github: ClienteGitHub, borrador: Release) -> None:
    """Publica el borrador. Si da un error, mira si GitHub alcanzó a hacerlo sin avisar."""
    try:
        github.publicar(borrador)
    except ErrorDeGitHub:
        try:
            visibles = {release.id for release in github.releases() if release.publicado}
        except ErrorDeGitHub:
            raise ErrorDePublicacion(
                f"GitHub dejó de responder, y no se sabe si {borrador.etiqueta} quedó publicado. "
                "Mira en GitHub cuál dice «Latest» antes de repetir la corrida."
            ) from None
        if borrador.id not in visibles:
            raise


def _exigir_que_se_lea(github: ClienteGitHub, release: Release) -> None:
    """Falla si a un release ya publicado le falta un archivo, o si ``latest`` lleva a otro."""
    if faltan := _faltan(release):
        raise ErrorDePublicacion(
            f"{release.etiqueta} ya está publicado, pero le falta {', '.join(faltan)}. Bórralo y "
            f"repite la corrida: gh release delete {release.etiqueta} --cleanup-tag"
        )
    actual = github.latest()
    if actual.id != release.id:
        raise ErrorDePublicacion(
            f"Los datos ya están en {release.etiqueta}, pero latest lleva a {actual.etiqueta}. Si "
            f"nadie lo cambió a propósito, corre gh release edit {release.etiqueta} --latest"
        )


def _comprobar_latest(github: ClienteGitHub, etiqueta: str, huellas: Mapping[str, str]) -> None:
    """Cualquiera baja de latest, sin sesión, los mismos archivos que se subieron."""
    esperas = iter(ESPERAS_DE_LATEST)
    with TemporaryDirectory() as temporal:
        for nombre, huella in huellas.items():
            while not _es_el_mismo(github, nombre, huella, Path(temporal) / nombre):
                espera = next(esperas, None)
                if espera is None:
                    raise ErrorDePublicacion(
                        f"El release {etiqueta} ya está publicado, pero no se pudo comprobar que "
                        f"latest lleve a él ({nombre}). No hace falta repetir la corrida: mira en "
                        "GitHub cuál dice «Latest». Si no es ese, corre "
                        f"gh release edit {etiqueta} --latest"
                    )
                github.dormir(espera)


def _es_el_mismo(github: ClienteGitHub, nombre: str, huella: str, destino: Path) -> bool:
    try:
        # Sin repetir: ya insiste quien llama, y los dos a la vez pasarían de los cinco minutos.
        github.descargar(github.url_de_latest(nombre), destino, repetir=False)
    except ErrorDeGitHub:  # un 404, por ejemplo: latest todavía es otro, que no trae este archivo
        return False
    return sha256(destino) == huella


def _fecha_de(archivo: Path) -> str:
    """La fecha de la foto, que ``make export`` deja en los metadatos de cada archivo."""
    try:
        with duckdb.connect() as con:
            fila = con.execute(
                "SELECT decode(value) FROM parquet_kv_metadata(?) "
                "WHERE decode(key) = 'fecha_extraccion'",
                [str(archivo)],
            ).fetchone()
    except duckdb.Error as error:
        raise ErrorDePublicacion(
            f"No se pudo leer {archivo.name} ({type(error).__name__}); corre make export."
        ) from None
    if fila is None:
        raise ErrorDePublicacion(f"{archivo.name} no dice de qué foto es; corre make export.")
    return fila[0]


def _faltan(release: Release) -> list[str]:
    return [nombre for nombre in ARCHIVOS if nombre not in release.archivos]


def _de_cuando_es(release: Release) -> tuple[date, datetime]:
    """El día de la foto, no cuándo se publicó: un release viejo se puede volver a publicar.

    La v0.3.0 trae datos y no dice el día en su etiqueta: se usa el de su publicación.
    """
    return _dia_de_la_etiqueta(release) or release.publicado.date(), release.publicado


def _dia_de_la_etiqueta(release: Release) -> date | None:
    """El día de ``datos-AAAA-MM-DD``. Nada si la etiqueta es otra, o si ese día no existe."""
    partes = re.fullmatch(rf"{PREFIJO}(\d{{4}}-\d{{2}}-\d{{2}})", release.etiqueta)
    try:
        return date.fromisoformat(partes[1]) if partes else None
    except ValueError:
        return None


def _notas(repositorio: str, novedades: Novedades, commit: str | None) -> str:
    """El texto del release: qué cambió, cómo usarlo, con qué código salió y bajo qué licencia."""
    web = f"{WEB}/{repositorio}"
    codigo = f"{web}/blob/{commit or 'main'}"
    origen = f"con el código de [`{commit[:7]}`]({web}/tree/{commit})" if commit else "en un ensayo"
    return "\n".join(
        [
            en_markdown(novedades),
            "",
            "## Las alertas",
            "",
            f"{AVISO} [Qué mira cada regla]({codigo}/docs/alertas.md)",
            "",
            "## Los archivos",
            "",
            f"Los {len(ARCHIVOS)} Parquet salen de la misma corrida y sus claves cruzan entre "
            f"ellos: descárgalos juntos. [Cómo leerlos en Power BI]({codigo}/powerbi/README.md) · "
            f"[Qué se revisa en cada corrida]({codigo}/docs/calidad_datos.md)",
            "",
            "Las personas aparecen con un seudónimo, que no es anonimato "
            f"([ADR-005]({codigo}/docs/decisiones/ADR-005-seudonimos-para-las-personas.md)).",
            "",
            f"Lo publicó [Actualización semanal]({web}/actions/workflows/"
            f"actualizacion_semanal.yml), {origen}.",
            "",
            f"**Fuente y licencia:** SECOP II, publicado por la {ATRIBUCION}, bajo {LICENCIA}. "
            "Estos archivos conservan esa licencia.",
        ]
    )
