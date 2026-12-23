"""El contrato de esquema: la lista blanca frente a las columnas y tipos que publica la fuente."""

import pytest

from radar.extract.carga import ErrorDeCarga
from radar.extract.esquema import ErrorDeEsquema, comprobar_esquema

DATASETS = ["contratos", "procesos", "adiciones", "modificaciones", "proveedores"]


@pytest.mark.parametrize("clave", DATASETS)
def test_esquema_igual_no_falla(alcance, crear_api, clave):
    cliente, _ = crear_api()
    dataset = alcance.datasets[clave]
    comprobar_esquema(dataset, cliente.esquema(dataset.id))


def test_columna_que_falta_falla(alcance):
    """Una columna renombrada se ve igual: falta la vieja y sobra la nueva."""
    contratos = alcance.datasets["contratos"]
    fuente = dict(contratos.tipos)
    fuente["valor_contrato"] = fuente.pop("valor_del_contrato")
    with pytest.raises(ErrorDeEsquema) as error:
        comprobar_esquema(contratos, fuente)
    mensaje = str(error.value)
    for texto in ("contratos", "jbjy-vk9h", "valor_del_contrato", "config/alcance.yml"):
        assert texto in mensaje


def test_tipo_distinto_falla(alcance):
    contratos = alcance.datasets["contratos"]
    fuente = {**contratos.tipos, "valor_del_contrato": "text"}
    with pytest.raises(ErrorDeEsquema, match=r"valor_del_contrato.*number.*text"):
        comprobar_esquema(contratos, fuente)


@pytest.mark.parametrize("tipo", [{"top": "SECRETO"}, "SECRETO", "text de SECRETO", "", None])
def test_un_tipo_que_no_lo_parece_no_se_muestra(alcance, tipo):
    """La ficha de la fuente también trae valores reales de cada columna, y el error es público."""
    contratos = alcance.datasets["contratos"]
    with pytest.raises(
        ErrorDeEsquema, match=r"proveedor_adjudicado \(era text y ahora no"
    ) as error:
        comprobar_esquema(contratos, {**contratos.tipos, "proveedor_adjudicado": tipo})
    assert "SECRETO" not in str(error.value)


def test_junta_todas_las_diferencias(alcance):
    proveedores = alcance.datasets["proveedores"]
    fuente = {"codigo": "number", "fecha_creacion": "calendar_date", "departamento": "text"}
    with pytest.raises(ErrorDeEsquema) as error:
        comprobar_esquema(proveedores, fuente)
    for columna in ("codigo", "tipo_empresa", "espyme"):
        assert columna in str(error.value)
    for intacta in ("fecha_creacion", "departamento"):
        assert intacta not in str(error.value)


def test_columna_nueva_en_la_fuente_no_falla(alcance):
    """No entra al radar: ``$select`` no la pide. Detener la carga por ella no protege nada."""
    adiciones = alcance.datasets["adiciones"]
    comprobar_esquema(adiciones, {**adiciones.tipos, "columna_nueva": "text"})


def test_es_un_error_de_carga():
    """Así la línea de comandos lo informa igual que los demás, sin traza."""
    assert issubclass(ErrorDeEsquema, ErrorDeCarga)
