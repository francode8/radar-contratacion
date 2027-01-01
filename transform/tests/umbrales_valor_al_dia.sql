-- Los umbrales de R08 están fijos en el seed umbrales_valor. Avisa cuando conviene volver a
-- copiarlos con `make umbrales`: si los datos son más de un año posteriores a los del seed, o si
-- más del 1 % de los contratos que se podrían comparar son de un grupo que el seed no trae.
-- Devuelve los motivos.
{{ config(severity='warn') }}

with datos as (
    select max(fecha_extraccion) as foto
    from {{ ref('fct_contratos') }}
),

congelados as (
    select min(foto) as foto
    from {{ ref('umbrales_valor') }}
),

grupos as (
    select
        hoy.contratos,
        umbrales.clase is null as falta
    from {{ ref('int_grupos__umbrales') }} as hoy
    left join {{ ref('umbrales_valor') }} as umbrales
        on
            hoy.clase = umbrales.clase
            and hoy.tipo_de_contrato = umbrales.tipo_de_contrato
            and hoy.es_persona = umbrales.es_persona
)

select 'La foto del seed tiene más de un año' as motivo
from datos
cross join congelados
where datos.foto > congelados.foto + interval 1 year

union all

select 'A más del 1 % de los contratos les falta su grupo' as motivo
from grupos
having sum(contratos) filter (falta) > 0.01 * sum(contratos)
