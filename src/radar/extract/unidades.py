"""En qué partes se pide cada tabla: una consulta por parte, con su propio conteo.

- **Contratos:** una partición por departamento y año de firma. La foto completa agrega, por
  departamento, la de los contratos sin fecha de firma en esos años: así no se pierde ninguno.
- **Lo que cuelga de los contratos:** lotes de IDs de esos contratos (ADR-003).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from radar.alcance import Alcance
from radar.extract.soql import en_anio, en_lista, fuera_de_anios, lotes, todas

# Tabla dependiente → (columna de contratos con los IDs, columna del dataset que se filtra).
CRUCES = {
    "procesos": ("proceso_de_compra", "id_del_portafolio"),
    "adiciones": ("id_contrato", "id_contrato"),
    "modificaciones": ("id_contrato", "id_contrato"),
    "proveedores": ("codigo_proveedor", "codigo"),
}
FECHA_DE_FIRMA = "fecha_de_firma"


@dataclass(frozen=True)
class Unidad:
    """Una consulta y cómo reconocer sus filas al recibirlas.

    ``pertenece`` recibe los valores de las columnas ``control`` de una fila. Es la segunda
    comprobación: un conteo que cuadra no prueba que las filas sean las que se pidieron.
    """

    nombre: str
    where: str
    control: tuple[str, ...]
    pertenece: Callable[..., bool]


def particiones_de_contratos(
    alcance: Alcance, desde: int, hasta: int, *, con_resto: bool
) -> tuple[Unidad, ...]:
    """Una partición por departamento y año; ``con_resto`` agrega lo que no cae en ninguno."""
    filtro = alcance.datasets["contratos"].filtro_departamento
    control = (filtro, FECHA_DE_FIRMA)
    anios = range(desde, hasta + 1)
    unidades = []
    for departamento in alcance.departamentos:
        del_departamento = en_lista(filtro, [departamento])
        for anio in anios:
            where = todas(del_departamento, en_anio(FECHA_DE_FIRMA, anio))
            pertenece = _firmados(departamento, [anio], dentro=True)
            unidades.append(Unidad(f"{departamento} {anio}", where, control, pertenece))
        if con_resto:
            nombre = f"{departamento} sin firma entre {desde} y {hasta}"
            where = todas(del_departamento, fuera_de_anios(FECHA_DE_FIRMA, desde, hasta))
            pertenece = _firmados(departamento, anios, dentro=False)
            unidades.append(Unidad(nombre, where, control, pertenece))
    return tuple(unidades)


def lotes_de_ids(columna: str, ids: Iterable[str | None], tam_lote: int) -> tuple[Unidad, ...]:
    """Lotes de ``tam_lote`` IDs para ``columna in(...)``, sin vacíos ni repetidos."""
    return tuple(
        Unidad(
            f"lote {numero}", en_lista(columna, grupo), (columna,), frozenset(grupo).__contains__
        )
        for numero, grupo in enumerate(lotes(ids, tam_lote), start=1)
    )


def _firmados(
    departamento: str, anios: Iterable[int], *, dentro: bool
) -> Callable[[str | None, str | None], bool]:
    """Acepta las filas del departamento firmadas en ``anios`` o, sin ``dentro``, las demás."""
    prefijos = {f"{anio:04d}" for anio in anios}

    def pertenece(departamento_de_la_fila: str | None, fecha: str | None) -> bool:
        # La API escribe las fechas como 2025-03-04T10:15:00.000, y deja vacía la que falta.
        return departamento_de_la_fila == departamento and (
            ((fecha or "")[:4] in prefijos) is dentro
        )

    return pertenece
