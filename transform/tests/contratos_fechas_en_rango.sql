-- Contratos con una fecha anterior a 2015, cuando empezó SECOP II, o de más de diez años después
-- de la foto. Solo avisa: suele ser un año mal escrito en la fuente.
{{ config(severity='warn') }}

select
    id_contrato,
    fecha_de_firma,
    fecha_de_inicio_del_contrato,
    fecha_de_fin_del_contrato
from {{ ref('stg_secop__contratos') }}
where
    least(fecha_de_firma, fecha_de_inicio_del_contrato, fecha_de_fin_del_contrato)
    < date '2015-01-01'
    or greatest(fecha_de_firma, fecha_de_inicio_del_contrato, fecha_de_fin_del_contrato)
    > fecha_extraccion + interval 10 year
