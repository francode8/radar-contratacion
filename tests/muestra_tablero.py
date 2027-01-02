"""Datos inventados para ver el tablero: 48 entidades, 400 proveedores y 6.000 contratos firmados.

La muestra de las pruebas (``muestra_sintetica.py``) trae un caso por problema, y con ella las
páginas salen casi vacías. Esta se parece a los datos de verdad en tamaño y en forma, y trae a
propósito lo que una página tiene que saber mostrar: ``que_falta`` lo busca en lo ya exportado.
Ningún nombre ni número es de alguien. La arma y la revisa ``make datos-tablero``, que corre::

    python tests/muestra_tablero.py generar data/ci/tablero/raw
    python tests/muestra_tablero.py revisar data/ci/tablero/export
"""

import math
import random
import sys
from collections.abc import Sequence
from datetime import date, timedelta
from itertools import count, cycle
from pathlib import Path
from typing import NamedTuple

import duckdb

from muestra_sintetica import adicion, contrato, escribir_raw, modificacion, proceso, proveedor
from radar.export.parquet import EXPORTABLES

Filas = dict[str, list[dict[str, str]]]

FOTO = "2027-01-11"
HOY = date.fromisoformat(FOTO)
FIRMADOS, SIN_FIRMAR = 6_000, 150
# SECOP II va por el contrato 10 millones: desde aquí, ningún número es de uno de verdad.
PRIMERO = 90_000_000

LUGARES = (
    "del Norte",
    "del Sur",
    "del Mar",
    "del Río",
    "de la Sabana",
    "del Valle",
    "de la Loma",
    "del Puerto",
)


# --- A quién se le compra -----------------------------------------------------------------------


class Proveedor(NamedTuple):
    numero: int
    nombre: str
    tipo_empresa: str
    tipo_documento: str = "NIT"
    es_grupo: str = "No"

    @property
    def documento(self) -> str:
        base = 995_000_000 if self.tipo_documento == "NIT" else 1_990_000_000
        return str(base + self.numero)


PERSONAS = 216
# De cada grupo, qué hacen. Hay una de cada una en cada lugar.
GIROS = {
    "obra": ("Constructora", "Pavimentos", "Ingeniería"),
    "suministros": ("Suministros", "Distribuidora", "Papelería", "Alimentos"),
    "servicios": ("Servicios", "Mantenimientos", "Transportes", "Vigilancia"),
    "consultoría": ("Consultores", "Interventorías"),
    "salud": ("Dotaciones Médicas", "Servicios Hospitalarios"),
    "social": ("Fundación", "Corporación"),
    "pública": ("Universidad Pública",),
    "consorcio": ("Consorcio", "Consorcio Vías", "Unión Temporal"),
    "con duda": ("Taller", "Ferretería"),
}
TIPOS_DE_EMPRESA = {
    "Fundación": ("Fundaciones", ""),
    "Corporación": ("Corporaciones", ""),
    "Universidad Pública": ("Universidades", ""),
    "Consorcio": ("Consorcio", ""),
    "Consorcio Vías": ("Consorcio", ""),
    "Unión Temporal": ("Unión Temporal", ""),
    "Taller": ("Empresa unipersonal colombiana", " E.U."),
    "Ferretería": ("Otro", ""),
}
SOCIEDADES = (
    ("Sociedad por acciones simplificada", " S.A.S."),
    ("Sociedad por acciones simplificada", " S.A.S."),
    ("Sociedad de Responsabilidad Limitada colombiana", " Ltda."),
    ("Sociedad Anónima Cerrada Colombiana", " S.A."),
)


def _proveedores() -> dict[str, list[Proveedor]]:
    """Los 400, por grupo."""
    numeros = count(1)
    grupos = {
        "persona": [
            Proveedor(
                next(numeros),
                f"Persona Ejemplo {n}",
                "Persona Natural colombiana",
                "Cédula de Ciudadanía",
            )
            for n in range(1, PERSONAS + 1)
        ]
    }
    for grupo, giros in GIROS.items():
        grupos[grupo] = []
        for giro in giros:
            for lugar, sociedad in zip(LUGARES, cycle(SOCIEDADES), strict=False):
                tipo, sufijo = TIPOS_DE_EMPRESA.get(giro, sociedad)
                nombre = f"{giro} Ejemplo {lugar}{sufijo}"
                es_grupo = "Si" if grupo == "consorcio" else "No"
                grupos[grupo].append(Proveedor(next(numeros), nombre, tipo, "NIT", es_grupo))
    return grupos


# --- Quién contrata -----------------------------------------------------------------------------


class Entidad(NamedTuple):
    numero: int
    nombre: str
    sector: str
    tamano: str


# Cuántos contratos firma cada año una entidad de cada tamaño. «Especial» es la que contrata casi
# todo por régimen especial: un hospital o una universidad.
RITMO = {
    "grande": {2019: 6, 2020: 10, 2021: 22, 2022: 33, 2023: 45, 2024: 60, 2025: 80, 2026: 104},
    "mediana": {2021: 7, 2022: 13, 2023: 20, 2024: 27, 2025: 33, 2026: 42},
    "especial": {2021: 7, 2022: 14, 2023: 21, 2024: 28, 2025: 34, 2026: 42},
    "pequeña": {2022: 2, 2023: 3, 2024: 4, 2025: 5, 2026: 9},
}
SERVICIO, SALUD, EDUCACION = "Servicio Público", "Salud y Protección Social", "Educación Nacional"
NOMBRES = {
    "grande": (
        ("Gobernación de Ejemplo", SERVICIO),
        ("Alcaldía Distrital de Ejemplo", SERVICIO),
        ("Alcaldía Municipal de Ejemplo del Norte", SERVICIO),
        ("Alcaldía Municipal de Ejemplo del Sur", SERVICIO),
        ("Secretaría de Educación de Ejemplo", EDUCACION),
        ("Agencia de Infraestructura de Ejemplo", "Transporte"),
        ("Instituto de Bienestar de Ejemplo", "No aplica/No pertenece"),
    ),
    "mediana": (
        ("Alcaldía Municipal de Ejemplo del Mar", SERVICIO),
        ("Alcaldía Municipal de Ejemplo del Río", SERVICIO),
        ("Alcaldía Municipal de Ejemplo de la Sabana", SERVICIO),
        ("Instituto de Tránsito de Ejemplo", "Transporte"),
        ("Instituto Municipal de Deportes de Ejemplo", "Deportes"),
        ("Corporación Ambiental de Ejemplo", "Ambiente y Desarrollo Sostenible"),
        ("Secretaría de Salud de Ejemplo", SALUD),
        ("Área Metropolitana de Ejemplo", SERVICIO),
        ("Servicio Regional de Formación de Ejemplo", "Trabajo"),
    ),
    "especial": (
        ("E.S.E. Hospital Departamental de Ejemplo", SALUD),
        ("E.S.E. Hospital Municipal de Ejemplo del Norte", SALUD),
        ("E.S.E. Hospital Municipal de Ejemplo del Sur", SALUD),
        ("E.S.E. Hospital Materno Infantil de Ejemplo", SALUD),
        ("E.S.E. Centro de Salud de Ejemplo", SALUD),
        ("Universidad de Ejemplo", EDUCACION),
        ("Empresa de Acueducto de Ejemplo", "Vivienda, Ciudad y Territorio"),
        ("Empresa de Transporte Masivo de Ejemplo", "Transporte"),
    ),
    "pequeña": (
        # Dos colegios que se llaman igual.
        ("Institución Educativa Técnica de Ejemplo", EDUCACION),
        ("Institución Educativa Técnica de Ejemplo", EDUCACION),
        *((f"Institución Educativa Ejemplo {lugar}", EDUCACION) for lugar in LUGARES[:6]),
        ("Concejo Municipal de Ejemplo del Norte", "No aplica/No pertenece"),
        ("Concejo Municipal de Ejemplo del Sur", "No aplica/No pertenece"),
        ("Personería Municipal de Ejemplo", "No aplica/No pertenece"),
        ("Personería Distrital de Ejemplo", "No aplica/No pertenece"),
        ("Contraloría Departamental de Ejemplo", "No aplica/No pertenece"),
        ("Fondo de Cooperación de Ejemplo", "Planeación"),
        ("Instituto de Cultura de Ejemplo", "Cultura"),
        ("Biblioteca Pública de Ejemplo", "Cultura"),
        ("Batallón de Apoyo de Ejemplo", "Defensa"),
        ("Comando de Policía de Ejemplo", "Defensa"),
        ("Registraduría Regional de Ejemplo", "No aplica/No pertenece"),
        ("Dirección Seccional de Justicia de Ejemplo", "Ley de Justicia"),
        ("Alcaldía Municipal de Ejemplo del Valle", SERVICIO),
        ("Alcaldía Municipal de Ejemplo de la Loma", SERVICIO),
        ("Escuela de Bellas Artes de Ejemplo", EDUCACION),
        ("Parque Natural de Ejemplo", "Ambiente y Desarrollo Sostenible"),
    ),
}
ENTIDADES = tuple(
    Entidad(numero, nombre, sector, tamano)
    for numero, (tamano, nombre, sector) in enumerate(
        ((tamano, *datos) for tamano, todas in NOMBRES.items() for datos in todas), start=1
    )
)
# Las que no siguen el ritmo de su tamaño: una con un solo contrato, una con 12 y una que en 2024
# solo firmó convenios sin valor.
DE_UN_CONTRATO, DE_DOCE = (
    "Personería Municipal de Ejemplo",
    "Concejo Municipal de Ejemplo del Norte",
)
SIN_VALOR = "Fondo de Cooperación de Ejemplo"
CUPOS_PROPIOS = {DE_UN_CONTRATO: {2026: 1}, DE_DOCE: {2026: 12}, SIN_VALOR: {2024: 32, 2026: 5}}
# La que casi no contrata de forma directa: se aparta de sus pares.
DISTINTA = "Instituto Municipal de Deportes de Ejemplo"


# --- Qué se contrata ----------------------------------------------------------------------------


class Linea(NamedTuple):
    """Algo que se contrata: cuántas veces, cómo, qué, a quién, cuánto vale y cuánto dura."""

    de_cien: float  # de cada 100 contratos de una entidad corriente
    en_especial: float  # y de una de régimen especial
    modalidad: str
    tipo: str
    clase: str
    quien: str
    millones: float  # lo que vale el del medio, en pesos de diciembre de 2025
    dias: int
    causal: str = "No Definido"


DIRECTA, ESPECIAL = "Contratación directa", "Contratación régimen especial"
DIRECTA_CON, ESPECIAL_CON = (
    "Contratación Directa (con ofertas)",
    "Contratación régimen especial (con ofertas)",
)
MINIMA, MENOR = "Mínima cuantía", "Selección Abreviada de Menor Cuantía"
SIN_MANIFESTACION = "Seleccion Abreviada Menor Cuantia Sin Manifestacion Interes"
SUBASTA, CONCURSO = "Selección abreviada subasta inversa", "Concurso de méritos abierto"
LICITACION, LICITACION_DE_OBRA = "Licitación pública", "Licitación pública Obra Publica"
VENTA_CON_SUBASTA, VENTA_CON_SOBRE = (
    "Enajenación de bienes con subasta",
    "Enajenación de bienes con sobre cerrado",
)
SERVICIOS, APOYO = "Prestación de servicios", "Servicios profesionales y apoyo a la gestión"
ARRIENDO, UNICO = (
    "Arrendamiento de inmuebles",
    "No existe pluralidad de oferentes en el mercado",
)
CONVENIO = "Contratos o convenios Interadministrativos ({})"
# El mínimo de días hábiles para ofertar en cada modalidad competitiva (seed plazos_minimos).
MINIMO_DE_DIAS = {
    MINIMA: 2,
    MENOR: 5,
    SIN_MANIFESTACION: 5,
    SUBASTA: 5,
    CONCURSO: 5,
    LICITACION: 10,
    LICITACION_DE_OBRA: 10,
}

LINEAS = {
    "apoyo": Linea(38, 4, DIRECTA, SERVICIOS, "801116", "persona", 20, 170, APOYO),
    "gestión": Linea(10, 1, DIRECTA, SERVICIOS, "801615", "persona", 15, 150, APOYO),
    "brigada": Linea(4, 2, DIRECTA, SERVICIOS, "851016", "persona", 24, 150, APOYO),
    "asesoría": Linea(4, 1, DIRECTA, SERVICIOS, "801116", "servicios", 160, 200, APOYO),
    "sede": Linea(2, 0.5, DIRECTA, ARRIENDO, "801315", "servicios", 150, 300, ARRIENDO),
    "local": Linea(1.5, 0.5, DIRECTA, ARRIENDO, "801315", "persona", 32, 300, ARRIENDO),
    "convenio": Linea(
        2.5, 0.5, DIRECTA, "Otro", "931415", "pública", 900, 210, CONVENIO.format("con valor")
    ),
    "repuestos": Linea(1, 0.5, DIRECTA, "Compraventa", "432115", "suministros", 48, 60, UNICO),
    "buses": Linea(1, 0, DIRECTA_CON, SERVICIOS, "781118", "servicios", 130, 120, APOYO),
    "tóner": Linea(5, 1, MINIMA, "Suministros", "441031", "suministros", 36, 90),
    "papel": Linea(3, 0.5, MINIMA, "Suministros", "141115", "suministros", 50, 90),
    "vehículos": Linea(4, 0.5, MINIMA, SERVICIOS, "781815", "servicios", 55, 120),
    "reparaciones": Linea(3, 0.5, MINIMA, SERVICIOS, "721015", "servicios", 45, 90),
    "seguros": Linea(1.5, 0.5, MINIMA, "Seguros", "841315", "servicios", 22, 330),
    "computadores": Linea(2, 0.2, MINIMA, "Compraventa", "432115", "suministros", 48, 45),
    "arreglos": Linea(2.2, 0.3, MENOR, "Obra", "721015", "obra", 320, 120),
    "aires": Linea(1.6, 0, MENOR, "Compraventa", "401017", "suministros", 180, 60),
    "transporte": Linea(1.2, 0, MENOR, SERVICIOS, "781118", "servicios", 260, 180),
    "parques": Linea(0.5, 0, SIN_MANIFESTACION, "Obra", "721029", "obra", 420, 120),
    "refrigerios": Linea(1.5, 0, SUBASTA, "Suministros", "901016", "suministros", 380, 150),
    "equipos": Linea(1, 0, SUBASTA, "Compraventa", "432115", "suministros", 150, 60),
    "comedores": Linea(0.8, 0, LICITACION, "Suministros", "901017", "suministros", 1_500, 180),
    "vigilancia": Linea(0.7, 0, LICITACION, SERVICIOS, "801116", "servicios", 1_200, 270),
    "vías": Linea(1.6, 0, LICITACION_DE_OBRA, "Obra", "721410", "obra", 2_600, 210),
    "pavimento": Linea(0.7, 0, LICITACION_DE_OBRA, "Obra", "721411", "obra", 5_200, 270),
    "interventoría": Linea(1.6, 0.2, CONCURSO, "Interventoría", "811015", "consultoría", 260, 210),
    "gerencia": Linea(0.6, 0, CONCURSO, "Interventoría", "801016", "consultoría", 520, 240),
    "infancia": Linea(2.5, 0, ESPECIAL, "Decreto 092 de 2017", "931415", "social", 520, 240),
    "programas": Linea(1, 3, ESPECIAL, "Otro", "801116", "social", 450, 180),
    "asistencial": Linea(0, 34, ESPECIAL, SERVICIOS, "851016", "persona", 24, 90),
    "administrativo": Linea(0.5, 18, ESPECIAL, SERVICIOS, "801116", "persona", 20, 90),
    "clínica": Linea(0, 9, ESPECIAL, SERVICIOS, "851015", "salud", 180, 120),
    "especialistas": Linea(0, 7, ESPECIAL, SERVICIOS, "851217", "salud", 140, 120),
    "nutrición": Linea(0, 9, ESPECIAL, "Suministros", "931316", "salud", 75, 90),
    "insumos": Linea(0.2, 4, ESPECIAL_CON, "Suministros", "141115", "suministros", 95, 90),
    "adecuaciones": Linea(0.1, 1.5, ESPECIAL_CON, "Obra", "721015", "obra", 300, 120),
    # Estas tres solo salen en los casos.
    "sin valor": Linea(
        0, 0, DIRECTA, "Otro", "931415", "social", 0, 200, CONVENIO.format("valor cero")
    ),
    "subasta": Linea(0, 0, VENTA_CON_SUBASTA, "Venta muebles", "251015", "servicios", 60, 30),
    "sobre": Linea(0, 0, VENTA_CON_SOBRE, "Venta muebles", "251015", "servicios", 60, 30),
}

# De cada 100 contratos directos del año, cuántos se firman cada mes. El segundo es el de un año con
# la restricción de la Ley de Garantías: se adelantan a enero. El tercero es el de los demás.
MESES_DIRECTA = (24, 14, 8, 7, 6, 6, 8, 8, 6, 5, 5, 3)
MESES_RESTRINGIDOS = (46, 0.6, 0.4, 0.4, 0.4, 3, 12, 14, 8, 7, 6, 2.2)
MESES_DEMAS = (3, 6, 8, 9, 9, 9, 10, 10, 10, 10, 9, 7)
CON_RESTRICCION = (2022, 2026)
# Lo que valían en cada año cien pesos de diciembre de 2025.
PRECIOS = {
    2019: 67,
    2020: 69,
    2021: 72,
    2022: 78,
    2023: 87,
    2024: 93,
    2025: 98,
    2026: 103,
    2027: 106,
}


# De los contratos de cada grupo, qué parte sube de valor y qué parte solo se alarga. De los que
# suben, seis de cada diez también se alargan.
CAMBIAN = {"Directa": (0.11, 0.12), "Especial": (0.19, 0.04), "Competitiva": (0.3, 0.08)}
# Cuántos aumentos caen en cada decena, de «0 a 10 %» a «90 a 100 %», y los de más de 100 %.
AUMENTOS = (12, 10, 10, 11, 48, 3, 2, 1, 1, 1, 1)
DIAS = {(1, 30): 35, (31, 60): 28, (61, 90): 14, (91, 180): 17, (181, 300): 6}
# Cuántos procesos tienen 1, 2, … 9 oferentes, y cuántos 10 o más.
OFERENTES = (34, 18, 13, 9, 7, 5, 4, 3, 2, 5)

# Los errores que la fuente trae de verdad: en cuántos contratos con personas, y cómo quedan.
PROBLEMAS: tuple[tuple[int, dict[str, str | None]], ...] = (
    (4, {"modalidad_de_contratacion": "No Definido"}),
    (3, {"tipo_de_contrato": "No Definido"}),
    (60, {"codigo_de_categoria_principal": "UNSPECIFIED"}),
    (20, {"ciudad": "No Definido"}),
    (90, {"fecha_de_fin_del_contrato": None}),
    (1, {"fecha_de_fin_del_contrato": "2206-01-31T00:00:00.000"}),
    (3, {"fecha_de_fin_del_contrato": "2018-12-31T00:00:00.000"}),
    (5, {"valor_del_contrato": "20000"}),
    (4, {"valor_de_pago_adelantado": "3000000"}),
    (30, {"estado_contrato": "terminado"}),
    (12, {"documento_proveedor": "No Definido"}),
)


# --- La fábrica ---------------------------------------------------------------------------------


def generar(semilla: int = 9) -> Filas:
    """Las cinco tablas de la fuente, como las baja el extractor."""
    return _Fabrica(semilla).filas


def _hora(dia: date, hora: str = "00:00") -> str:
    return f"{dia}T{hora}:00.000"


class _Fabrica:
    """Firma los contratos uno por uno. Todo lo que es al azar sale de una sola semilla."""

    def __init__(self, semilla: int) -> None:
        self.azar = random.Random(semilla)
        self.filas: Filas = {
            tabla: []
            for tabla in ("contratos", "procesos", "adiciones", "modificaciones", "proveedores")
        }
        self.numeros, self.versiones = count(PRIMERO + 1), count(PRIMERO + 1)
        self.grupos = _proveedores()
        self.todos = [proveedor_ for grupo in self.grupos.values() for proveedor_ in grupo]
        # Tres empresas que no salen al azar: la recién registrada, la que solo tiene convenios sin
        # valor y la que no alcanzó a firmar.
        self.nueva, self.gratuita, self.sin_contrato = (
            self.grupos[grupo].pop() for grupo in ("servicios", "social", "suministros")
        )
        self.por_estrenar = {
            grupo: self.azar.sample(todos, len(todos)) for grupo, todos in self.grupos.items()
        }
        self.conocidos: dict[tuple[Entidad, str], list[Proveedor]] = {}
        self.cupos = self._cupos()
        self.turno = cycle([entidad for entidad in ENTIDADES if entidad.tamano == "grande"])
        self._casos()
        self._corrientes()
        self._sin_firma()
        self._problemas()
        self._registro()

    def _cupos(self) -> dict[tuple[Entidad, int], int]:
        """Cuántos contratos firma cada entidad cada año: entre todas, ``FIRMADOS``."""
        cupos = {}
        for entidad in ENTIDADES:
            propio = CUPOS_PROPIOS.get(entidad.nombre)
            veces = self.azar.uniform(*((0.4, 1.8) if entidad.tamano == "pequeña" else (0.95, 1.2)))
            for anio, contratos in (propio or RITMO[entidad.tamano]).items():
                cupos[entidad, anio] = contratos if propio else max(1, round(contratos * veces))
            # Enero de 2027 ya empezó cuando se toma la foto.
            if entidad.tamano == "grande":
                cupos[entidad, HOY.year] = 2
        # Lo que sobre o falte se lo reparten las grandes, año por año.
        grandes = cycle(
            [(e, anio) for e, anio in cupos if e.tamano == "grande" and 2020 < anio < HOY.year]
        )
        diferencia = FIRMADOS - sum(cupos.values())
        for _ in range(abs(diferencia)):
            cupos[next(grandes)] += 1 if diferencia > 0 else -1
        return cupos

    # Los casos que no se pueden dejar al azar. Casi todos van en 2026, el año con el que abre el
    # tablero, y se los reparten las entidades grandes.

    def _caso(
        self, linea: str, firma: date, entidad: Entidad | None = None, **detalle
    ) -> dict[str, str]:
        entidad = entidad or next(self.turno)
        self.cupos[entidad, firma.year] -= 1
        return self._firmar(entidad, linea, firma, **detalle)

    def _casos(self) -> None:
        persona = self.grupos["persona"][0]
        obra, suministros = self.grupos["obra"], self.grupos["suministros"]
        # Todos los tamaños de aumento y de días, y de uno a doce oferentes.
        for sube in (5, 15, 25, 35, 45, 50, 55, 65, 75, 85, 95, 150):
            self._caso("arreglos", date(2026, 7, 6), aumentos=(sube,), oferentes=3)
        for dias in (20, 45, 75, 120, 200):
            self._caso("vehículos", date(2026, 3, 9), plazo=60, alarga=dias, oferentes=4)
        for oferentes in range(1, 13):
            self._caso("papel", date(2026, 5, 12), oferentes=oferentes)
        for dia in (17, 18, 19, 20):
            self._caso("apoyo", date(2026, 2, dia), cambio="Cesion")
            self._caso("reparaciones", date(2026, 3, dia), cambio="Suspensión", oferentes=2)
        # Alertas de cada regla en una empresa. Las que dicen «en plazo» terminan en 2027.
        # R01, R02 y R03.
        self._caso(
            "vías",
            date(2026, 2, 10),
            proveedor=obra[1],
            oferentes=1,
            aumentos=(20, 25),
            plazo=120,
            alarga=90,
        )
        # R02 y R04, en plazo.
        self._caso(
            "arreglos",
            date(2026, 8, 18),
            proveedor=obra[2],
            habiles=2,
            oferentes=3,
            plazo=110,
            alarga=70,
        )
        # R05 y R08, en plazo.
        self._caso(
            "repuestos", date(2026, 7, 14), proveedor=suministros[5], millones=2_600, plazo=240
        )
        # R03, R07 y R08, en plazo.
        self._caso(
            "equipos",
            date(2026, 9, 15),
            proveedor=self.nueva,
            millones=2_400,
            oferentes=1,
            plazo=160,
        )
        # R03 y R09.
        self._caso(
            "parques", date(2026, 4, 14), proveedor=obra[4], oferentes=1, adelanto=45, plazo=100
        )
        # R06.
        una = next(self.turno)
        for dia in (3, 10, 18):
            self._caso("papel", date(2026, 8, dia), una, proveedor=suministros[1], oferentes=2)
        # Dos valores extremos, y una persona entre los mayores proveedores.
        self._caso("convenio", date(2026, 1, 20), millones=135_000, plazo=330)
        self._caso("vías", date(2026, 10, 20), millones=101_000, oferentes=2, plazo=300)
        for mes in (4, 9):
            self._caso("vías", date(2026, mes, 7), proveedor=persona, millones=6_500, oferentes=5)
        # Las modalidades que casi nadie usa.
        for linea in ("subasta", "subasta", "sobre", "parques"):
            self._caso(linea, date(2026, 6, 10), oferentes=3)
        # Procesos de los que salen dos contratos.
        for mes in range(5, 11):
            entidad = next(self.turno)
            primero = self._caso("tóner", date(2026, mes, 13), entidad, oferentes=2)
            self._caso("tóner", date(2026, mes, 14), entidad, mismo_proceso=primero)
        # Una entidad que en un año solo firma convenios sin valor.
        (fondo,) = (entidad for entidad in ENTIDADES if entidad.nombre == SIN_VALOR)
        for n in range(CUPOS_PROPIOS[SIN_VALOR][2024]):
            firma = date(2024, 2, 5) + timedelta(days=7 * n)
            self._caso("sin valor", firma, fondo, proveedor=self.gratuita)
        self._caso("sin valor", date(2026, 7, 21), proveedor=self.gratuita)

    # Los que salen al azar

    def _corrientes(self) -> None:
        """Llena el cupo de cada entidad."""
        self.con_personas: list[tuple[dict[str, str], dict[str, str]]] = []
        pesos = {
            entidad: [self._peso(entidad, linea) for linea in LINEAS.values()]
            for entidad in ENTIDADES
        }
        for (entidad, anio), faltan in sorted(self.cupos.items(), key=lambda cupo: cupo[0][::-1]):
            for nombre in self.azar.choices(list(LINEAS), pesos[entidad], k=faltan):
                self._al_azar(entidad, nombre, self._dia(anio, LINEAS[nombre]))

    def _peso(self, entidad: Entidad, linea: Linea) -> float:
        """Cuánto contrata esa entidad de esa forma. Ninguna es igual a otra."""
        peso = linea.en_especial if entidad.tamano == "especial" else linea.de_cien
        if entidad.nombre == DISTINTA and linea.modalidad == DIRECTA:
            peso *= 0.35
        return peso * self.azar.uniform(0.75, 1.25)

    def _dia(self, anio: int, linea: Linea) -> date:
        """Un día hábil. Los directos se firman sobre todo en enero, y más si hay restricción."""
        if anio == HOY.year:
            return date(anio, 1, self.azar.randint(4, 7))
        meses = MESES_DEMAS
        if linea.modalidad in (DIRECTA, DIRECTA_CON):
            meses = MESES_RESTRINGIDOS if anio in CON_RESTRICCION else MESES_DIRECTA
        (mes,) = self.azar.choices(range(1, 13), meses)
        while (dia := date(anio, mes, self.azar.randint(2, 28))).weekday() > 4:
            pass
        return dia

    def _al_azar(self, entidad: Entidad, nombre: str, firma: date) -> None:
        linea, detalle = LINEAS[nombre], {}
        sube, solo_se_alarga = CAMBIAN[
            "Competitiva"
            if linea.modalidad in MINIMO_DE_DIAS
            else "Especial"
            if linea.modalidad in (ESPECIAL, ESPECIAL_CON)
            else "Directa"
        ]
        suerte = self.azar.random()
        if firma < HOY - timedelta(days=30) and suerte < sube + solo_se_alarga:
            if suerte < sube:
                (decena,) = self.azar.choices(range(11), AUMENTOS)
                maximo = 10 if decena < 10 else 80
                detalle["aumentos"] = (10 * decena + self.azar.randint(1, maximo),)
            if suerte >= sube or self.azar.random() < 0.6:
                (entre,) = self.azar.choices(list(DIAS), list(DIAS.values()))
                detalle["alarga"] = self.azar.randint(*entre)
        if linea.tipo == "Obra" and self.azar.random() < 0.1:
            detalle["adelanto"] = self.azar.choice((10, 20, 30, 30, 50))
        fila = self._firmar(entidad, nombre, firma, **detalle)
        if linea.quien == "persona" and not detalle:
            self.con_personas.append((fila, self.filas["procesos"][-1]))

    # Cada contrato, con su proceso y sus modificaciones

    def _firmar(
        self,
        entidad: Entidad,
        nombre: str,
        firma: date,
        *,
        proveedor: Proveedor | None = None,
        millones: float | None = None,
        plazo: int | None = None,
        oferentes: int | None = None,
        habiles: int | None = None,
        aumentos: Sequence[int] = (),
        alarga: int = 0,
        cambio: str | None = None,
        adelanto: int = 0,
        mismo_proceso: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Un contrato. ``aumentos`` y ``adelanto`` van en porcentaje del valor al firmarse."""
        linea, numero = LINEAS[nombre], next(self.numeros)
        proveedor = proveedor or self._a_quien(entidad, linea)
        valor = self._pesos(linea, firma.year, millones)
        inicio = firma + timedelta(days=self.azar.randint(1, 7))
        fin = inicio + timedelta(days=plazo or self._plazo(linea, inicio))
        total, al_final = self._cambiar(numero, valor, (inicio, fin), aumentos, alarga, cambio)
        pagado = total if al_final < HOY else total // 2
        quien = {"nit_entidad": str(990_100_000 + entidad.numero)}
        quien["codigo_entidad"] = str(790_000_000 + entidad.numero)
        fila = contrato(
            numero,
            **quien,
            nombre_entidad=entidad.nombre,
            ciudad="Ejemplo",
            sector=entidad.sector,
            referencia_del_contrato=f"EJEMPLO-{numero - PRIMERO}-{firma.year}",
            estado_contrato=self._estado(al_final, bool(aumentos or alarga), cambio),
            codigo_de_categoria_principal=f"V1.{linea.clase}00",
            tipo_de_contrato=linea.tipo,
            modalidad_de_contratacion=linea.modalidad,
            justificacion_modalidad_de=linea.causal,
            fecha_de_firma=_hora(firma, "10:15"),
            fecha_de_inicio_del_contrato=_hora(inicio),
            fecha_de_fin_del_contrato=_hora(al_final),
            tipodocproveedor=proveedor.tipo_documento,
            documento_proveedor=proveedor.documento,
            proveedor_adjudicado=proveedor.nombre,
            codigo_proveedor=str(700_000_000 + PRIMERO + proveedor.numero),
            es_grupo=proveedor.es_grupo,
            habilita_pago_adelantado="Si" if adelanto else "No",
            valor_del_contrato=str(total),
            valor_de_pago_adelantado=str(valor * adelanto // 100),
            valor_facturado=str(pagado),
            valor_pagado=str(pagado),
            valor_pendiente_de_pago=str(total - pagado),
            valor_pendiente_de_ejecucion=str(total - pagado),
            dias_adicionados=str(alarga),
            duraci_n_del_contrato=f"{(fin - inicio).days} Dia(s)",
        )
        if mismo_proceso:
            fila |= {c: mismo_proceso[c] for c in ("proceso_de_compra", "urlproceso")}
        else:
            self._proceso(numero, linea, firma, valor, oferentes, habiles, quien, entidad.nombre)
        self.filas["contratos"].append(fila)
        return fila

    def _a_quien(self, entidad: Entidad, linea: Linea) -> Proveedor:
        """Cada entidad tiene sus proveedores de siempre, y a unos les compra más que a otros."""
        grupo, suerte = linea.quien, self.azar.random()
        if grupo in ("obra", "consultoría") and suerte < 0.3:
            grupo = "consorcio"
        elif grupo in ("suministros", "servicios") and suerte < 0.06:
            grupo = "con duda"
        if self.por_estrenar[grupo] and self.azar.random() < 0.5:
            return self.por_estrenar[grupo].pop()
        if (entidad, grupo) not in self.conocidos:
            cuantos = 6 if grupo != "persona" else 40 if entidad.tamano == "grande" else 12
            self.conocidos[entidad, grupo] = self.azar.sample(self.grupos[grupo], cuantos)
        conocidos = self.conocidos[entidad, grupo]
        pesos = [1 if grupo == "persona" else 1 / puesto for puesto, _ in enumerate(conocidos, 1)]
        return self.azar.choices(conocidos, pesos)[0]

    def _pesos(self, linea: Linea, anio: int, millones: float | None) -> int:
        """Lo que vale al firmarse, en pesos de ese año y de diez mil en diez mil."""
        if millones is None:
            lejos = max(-2.0, min(2.0, self.azar.gauss(0, 1)))
            millones = linea.millones * math.exp(0.55 * lejos)
            if linea.modalidad == MINIMA:
                millones = min(millones, 120)
        return round(millones * PRECIOS[anio]) * 10_000

    def _plazo(self, linea: Linea, inicio: date) -> int:
        """Salvo las obras, casi todo termina con el año."""
        plazo = round(linea.dias * self.azar.uniform(0.6, 1.4))
        quedan = (date(inicio.year, 12, 30) - inicio).days
        return plazo if linea.tipo == "Obra" or quedan < 15 else min(plazo, quedan)

    def _estado(self, fin: date, cambio_algo: bool, cambio: str | None) -> str:
        if cambio:
            return {"Cesion": "Cedido", "Suspensión": "Suspendido"}[cambio]
        if cambio_algo:
            return "Modificado"
        return (
            self.azar.choice(("Cerrado", "Terminado", "En ejecución"))
            if fin < HOY
            else "En ejecución"
        )

    def _cambiar(
        self,
        numero: int,
        valor: int,
        entre: tuple[date, date],
        aumentos: Sequence[int],
        alarga: int,
        cambio: str | None,
    ) -> tuple[int, date]:
        """Publica sus modificaciones, en orden. Devuelve cuánto vale y cuándo termina al final."""
        inicio, fin = entre
        versiones, total = [], valor
        for veces, sube in enumerate(aumentos):
            total += valor * sube // 100
            versiones.append((total, 0 if veces else alarga, "Modificacion General"))
        if alarga and not aumentos:
            versiones.append((total, alarga, "Modificacion General"))
        if aumentos and not alarga:
            versiones[0] = (versiones[0][0], 0, "Adicion en el valor")
        if cambio:
            versiones.append((total, 0, cambio))
        ultimo = min(fin, HOY - timedelta(days=4))
        dias = sorted(self.azar.sample(range(1, (ultimo - inicio).days), len(versiones)))
        al_final = fin + timedelta(days=alarga)
        for orden, (dia, (vale, extendidos, tipo)) in enumerate(
            zip(dias, versiones, strict=True), start=2
        ):
            self._version(numero, inicio + timedelta(days=dia), tipo)
            self.filas["modificaciones"][-1] |= {
                "fecha_inicio_contrato": _hora(inicio, "05:00"),
                "fecha_fin_contrato": _hora(al_final, "05:00"),
                "dias_extendidos": str(extendidos),
                "valor_modificacion": str(vale),
                "version_anterior_del_contrato": str(orden - 1),
                "numero_version": str(orden),
            }
        return total, al_final

    def _version(self, numero: int, dia: date, tipo: str, **modificada: str) -> None:
        """Una fila en adiciones y otra en modificaciones, que se unen por su identificador."""
        version, cuando = next(self.versiones), _hora(dia, "21:00")
        self.filas["adiciones"].append(
            adicion(version, numero, tipo=tipo, fecharegistro=_hora(dia, "20:00"))
        )
        fechas = ("fecha_de_aprobacion", "fecha_creacion", "fecha_de_carga", "fecha_version")
        self.filas["modificaciones"].append(
            modificacion(version, numero, **dict.fromkeys(fechas, cuando) | modificada)
        )

    def _proceso(
        self,
        numero: int,
        linea: Linea,
        firma: date,
        valor: int,
        oferentes: int | None,
        habiles: int | None,
        quien: dict[str, str],
        nombre: str,
    ) -> None:
        cierre = firma - timedelta(days=self.azar.randint(8, 30))
        minimo = MINIMO_DE_DIAS.get(linea.modalidad)
        if minimo and not habiles:
            # Cuatro de cada cien cierran antes de tiempo.
            corta = self.azar.random() < 0.04
            habiles = minimo - 1 if corta else minimo + self.azar.randint(2, 8)
        if not oferentes and (minimo or linea.modalidad in (DIRECTA_CON, ESPECIAL_CON)):
            (oferentes,) = self.azar.choices(range(1, 11), OFERENTES)
            oferentes += self.azar.randint(0, 9) if oferentes == 10 else 0
        publicacion = cierre
        for _ in range(habiles or 0):
            publicacion -= timedelta(days=3 if publicacion.weekday() == 0 else 1)
        self.filas["procesos"].append(
            proceso(
                numero,
                **quien,
                entidad=nombre,
                modalidad_de_contratacion=linea.modalidad,
                tipo_de_contrato=linea.tipo,
                adjudicado="Si",
                fecha_de_publicacion_del=_hora(publicacion, "09:00"),
                fecha_de_ultima_publicaci=_hora(publicacion, "09:00"),
                fecha_de_recepcion_de=_hora(cierre, "17:00"),
                precio_base=str(valor),
                valor_total_adjudicacion=str(valor),
                duracion=str(linea.dias),
                unidad_de_duracion="Dia(s)",
                respuestas_al_procedimiento=str(oferentes or 0),
                proveedores_unicos_con=str(oferentes or 0),
            )
        )

    # Lo que no es un contrato firmado y sin problemas

    def _sin_firma(self) -> None:
        """Los que siguen en trámite, también con los proveedores que nadie estrenó."""
        nuevos = [("papel", self.sin_contrato)]
        de_grupo = {linea.quien: nombre for nombre, linea in LINEAS.items()}
        nuevos += [
            (de_grupo.get(grupo, "tóner"), proveedor)
            for grupo, proveedores in self.por_estrenar.items()
            for proveedor in proveedores
        ]
        for n in range(SIN_FIRMAR):
            nombre, proveedor = nuevos[n] if n < len(nuevos) else ("apoyo", None)
            firma = self._dia(2026 - n % 3, LINEAS[nombre])
            fila = self._firmar(next(self.turno), nombre, firma, proveedor=proveedor)
            # Tres están en un estado al que solo se llega firmado.
            estados = (
                ("Modificado",) if n < 3 else ("enviado Proveedor", "Aprobado", "En aprobación")
            )
            fila |= {"fecha_de_firma": None, "estado_contrato": self.azar.choice(estados)}

    def _problemas(self) -> None:
        elegidos = iter(self.azar.sample(self.con_personas, len(self.con_personas)))
        for cuantos, columnas in PROBLEMAS:
            for _ in range(cuantos):
                next(elegidos)[0].update(columnas)
        # No se sabe de qué proceso salieron.
        sin_proceso = [next(elegidos)[1]["id_del_proceso"] for _ in range(60)]
        self.filas["procesos"] = [
            fila for fila in self.filas["procesos"] if fila["id_del_proceso"] not in sin_proceso
        ]
        # Se registró un cambio, y todavía falta su detalle.
        for _ in range(40):
            self._version(self._numero(next(elegidos)[0]), HOY - timedelta(days=9), "No definido")
            del self.filas["modificaciones"][-1]
        # Cambios que no se publicaron. Algunos traen una fecha de aprobación.
        for n in range(60):
            estado = ("Cancelado", "Rechazado", "En Edición")[n % 3]
            aprobada = {} if n % 4 == 0 else {"fecha_de_aprobacion": None}
            numero = self._numero(next(elegidos)[0])
            self._version(
                numero, HOY - timedelta(days=9), "Cesion", estado_modificacion=estado, **aprobada
            )
        competitivos = [
            fila
            for fila in self.filas["procesos"]
            if fila["modalidad_de_contratacion"] == MINIMA
            and "2024" in fila["fecha_de_publicacion_del"]
        ]
        for n, fila in enumerate(self.azar.sample(competitivos, 12)):
            if n < 8:
                fila |= {"respuestas_al_procedimiento": "0", "proveedores_unicos_con": "0"}
            else:
                fila["fecha_de_recepcion_de"] = None

    @staticmethod
    def _numero(fila: dict[str, str]) -> int:
        """El que recibieron ``contrato`` y ``proceso``."""
        return int(fila["id_contrato"].removeprefix("CO1.PCCNTR.")) - 1_000_000

    def _registro(self) -> None:
        """Los proveedores que están en el registro: casi todos."""
        personas = self.grupos["persona"]
        sin_registro = {*personas[-4:], *self.grupos["con duda"][-2:]}
        tarde = set(personas[20:23])
        for proveedor_ in sorted(self.todos):
            if proveedor_ in sin_registro:
                continue
            desde = date(2016, 1, 4) + timedelta(days=self.azar.randint(0, 1_000))
            if proveedor_ in tarde:
                desde = date(2023, 6, 1)
            if proveedor_ == self.nueva:
                desde = date(2026, 9, 3)
            fila = proveedor(
                PRIMERO + proveedor_.numero,
                fecha_creacion=_hora(desde, "16:00"),
                tipo_empresa=proveedor_.tipo_empresa,
                departamento="No Provisto" if proveedor_.numero % 80 == 0 else "Atlántico",
            )
            # A algunos la fuente los trae dos veces.
            self.filas["proveedores"] += [fila] * (2 if proveedor_.numero % 150 == 0 else 1)


# --- Lo que tiene que haber ---------------------------------------------------------------------

_MODALIDADES = Path(__file__).parents[1] / "transform" / "seeds" / "mapa_modalidades.csv"

# ``de_ese_anio`` son los contratos del último año completo, con el que abre el tablero.
_VISTAS = """
    CREATE VIEW ultimo AS
    SELECT max(anio) AS anio FROM ind_entidad_anual WHERE anio_completo;
    CREATE VIEW firmados AS
    SELECT
        contratos.*, fechas.anio, modalidades.modalidad, proveedores.tipo_proveedor,
        coalesce(NOT proveedores.protegido, false) AS es_empresa
    FROM fct_contratos AS contratos
    INNER JOIN dim_fecha AS fechas
        ON contratos.fecha_firma_key = fechas.fecha_key AND fechas.fecha_key > 0
    LEFT JOIN dim_modalidad AS modalidades USING (modalidad_key)
    LEFT JOIN dim_proveedor AS proveedores USING (proveedor_key);
    CREATE VIEW de_ese_anio AS
    SELECT firmados.* FROM firmados INNER JOIN ultimo USING (anio);
    CREATE VIEW procesos AS
    SELECT ind_proceso.*
    FROM ind_proceso
    INNER JOIN ultimo ON year(ind_proceso.fecha_publicacion) = ultimo.anio;
    CREATE VIEW por_anio AS
    SELECT * FROM ind_entidad_anual WHERE medida = 'contratos' AND ambito = 'Todos';
"""
_PARES = """
    SELECT 1 FROM ind_entidad_anual INNER JOIN ultimo USING (anio)
    WHERE medida = 'pct_contratos_regimen_especial' AND ambito = 'Todos' AND valor {}
    HAVING count(*) >= 6"""
_DE_UNA_EMPRESA = "SELECT 1 FROM firmados WHERE es_empresa GROUP BY proveedor_key HAVING "
_SUBE = "valor_adicionado * 100 > {} * valor_inicial_estimado"

# Cada caso, y una consulta que trae filas si está.
CASOS: dict[str, str] = {
    "seis entidades con 30 contratos o más, la mitad o más por régimen especial": _PARES.format(
        ">= 0.5"
    ),
    "seis entidades con 30 contratos o más, menos de la mitad por régimen especial": _PARES.format(
        "< 0.5"
    ),
    "una entidad con un solo contrato": "FROM por_anio WHERE anio_completo AND n_total = 1",
    "una entidad con 12 contratos": "FROM por_anio WHERE anio_completo AND n_total = 12",
    "una entidad con años de menos de 30 contratos y años de 30 o más": """
        SELECT 1 FROM por_anio WHERE anio_completo
        GROUP BY entidad_key HAVING min(n_total) < 30 AND max(n_total) >= 30""",
    "dos entidades con el mismo nombre": """
        SELECT 1 FROM dim_entidad GROUP BY nombre_entidad HAVING count(*) > 1""",
    "la modalidad «{}»": "FROM firmados WHERE modalidad = '{}'",
    "un contrato sin tipo": "FROM firmados WHERE tipo_de_contrato IS NULL",
    "un contrato sin firma": "FROM fct_contratos WHERE fecha_firma_key < 0",
    "un valor extremo": "FROM de_ese_anio WHERE valor_extremo",
    **{
        f"un aumento de {desde} a {desde + 10} %": (
            f"FROM de_ese_anio WHERE {_SUBE.format(desde)} AND NOT {_SUBE.format(desde + 10)}"
        )
        for desde in range(0, 100, 10)
    },
    "un aumento de más de 100 %": f"FROM de_ese_anio WHERE {_SUBE.format(100)}",
    **{
        f"un plazo que se alargó {cuantos} días": f"FROM de_ese_anio WHERE dias_adicionados {entre}"
        for cuantos, entre in {
            "de 1 a 30": "BETWEEN 1 AND 30",
            "de 31 a 60": "BETWEEN 31 AND 60",
            "de 61 a 90": "BETWEEN 61 AND 90",
            "de 91 a 180": "BETWEEN 91 AND 180",
            "de más de 180": "> 180",
        }.items()
    },
    "un contrato cedido": "FROM fct_modificaciones WHERE tipo = 'Cesion'",
    "un contrato suspendido": "FROM fct_modificaciones WHERE tipo = 'Suspensión'",
    "un proceso con 1 oferente": "FROM procesos WHERE n_oferentes = 1",
    **{
        f"un proceso con {n} oferentes": f"FROM procesos WHERE n_oferentes = {n}"
        for n in range(2, 10)
    },
    "un proceso con 10 oferentes o más": "FROM procesos WHERE n_oferentes >= 10",
    "una modalidad con menos de 30 procesos": """
        SELECT 1 FROM procesos GROUP BY modalidad_key HAVING count(*) < 30""",
    **{
        f"la regla R{n:02d} en una empresa": f"""
            FROM fct_alertas INNER JOIN dim_regla USING (regla_key) WHERE regla = 'R{n:02d}'"""
        for n in range(1, 10)
    },
    "una Alta que ya se venció": """
        FROM firmados WHERE prioridad = 'Alta' AND fecha_fin < fecha_extraccion""",
    "una Alta que sigue en plazo": """
        FROM firmados WHERE prioridad = 'Alta' AND fecha_fin >= fecha_extraccion""",
    "una empresa con tres entidades o más": _DE_UNA_EMPRESA + "count(DISTINCT entidad_key) >= 3",
    "una empresa con una sola entidad": _DE_UNA_EMPRESA + "count(DISTINCT entidad_key) = 1",
    "una empresa sin contratos firmados": """
        FROM dim_proveedor
        WHERE NOT protegido AND proveedor_key NOT IN (SELECT proveedor_key FROM firmados)""",
    "una empresa con contratos que suman cero": (
        _DE_UNA_EMPRESA + "sum(valor_contrato_constante) = 0"
    ),
    "una persona entre los 10 mayores proveedores": """
        FROM (
            SELECT any_value(tipo_proveedor) AS tipo_proveedor FROM de_ese_anio
            WHERE NOT valor_extremo AND proveedor_key <> '-1'
            GROUP BY proveedor_key ORDER BY sum(valor_contrato_constante) DESC LIMIT 10
        ) WHERE tipo_proveedor = 'Persona natural'""",
    **{
        f"la nota «{nota}»": f"FROM ind_entidad_anual WHERE nota = '{nota}'"
        for nota in (
            "Por privacidad",
            "Año sin restricción",
            "Año incompleto",
            "Menos de 30 contratos",
            "Menos de 30 procesos",
            "El denominador es cero",
            "IPC provisional",
        )
    },
}


def que_falta(export: Path) -> list[str]:
    """Los casos que alguna página no podría mostrar con los Parquet de esa carpeta."""
    with duckdb.connect() as con:
        for exportable in EXPORTABLES:
            archivo = export / f"{exportable.tabla}.parquet"
            con.execute(f"CREATE VIEW {exportable.tabla} AS FROM read_parquet('{archivo}')")
        con.execute(_VISTAS)
        modalidades = con.execute("SELECT modalidad FROM read_csv(?)", [str(_MODALIDADES)])
        todas = [(modalidad,) for (modalidad,) in modalidades.fetchall()]
        casos = [
            (caso.format(*valores), consulta.format(*valores))
            for caso, consulta in CASOS.items()
            for valores in (todas if "{}" in caso else [()])
        ]
        return [
            caso
            for caso, consulta in casos
            if not con.execute(f"SELECT EXISTS ({consulta})").fetchone()[0]
        ]


def main(argumentos: Sequence[str]) -> int:
    match argumentos:
        case ["generar", carpeta]:
            filas = generar()
            escribir_raw(Path(carpeta), filas, dia=FOTO)
            print(f"Datos inventados en {carpeta}: {sum(map(len, filas.values()))} filas.")
            return 0
        case ["revisar", export]:
            faltan = que_falta(Path(export))
            for caso in faltan:
                print(f"Error: entre los datos inventados falta {caso}.", file=sys.stderr)
            return 1 if faltan else 0
    print("Uso: python tests/muestra_tablero.py generar|revisar <carpeta>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
