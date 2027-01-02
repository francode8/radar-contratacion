-- Las alertas para revisión: una fila por regla que suma puntaje y está activa en un contrato con
-- una empresa. Las de los proveedores protegidos (ADR-005) no se listan: cuentan en las cifras de
-- su entidad.
select
    evaluacion.id_contrato,
    reglas.regla_key,
    evaluacion.valor_observado,
    evaluacion.umbral,
    evaluacion.explicacion
from {{ ref('int_reglas__evaluacion') }} as evaluacion
inner join {{ ref('dim_regla') }} as reglas
    on evaluacion.regla = reglas.regla and reglas.vigente
inner join {{ ref('int_contratos__firmados') }} as firmados
    on evaluacion.id_contrato = firmados.id_contrato
where
    evaluacion.activa
    and reglas.peso > 0
    and not firmados.protegido
