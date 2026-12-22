-- El mart suma lo mismo que los contratos firmados del staging: ni contratos ni pesos de más o
-- de menos.
-- Devuelve una fila si algo no cuadra. Con cero contratos, los dos lados dan 0 y nulo.
with mart as (
    select
        coalesce(sum(contratos), 0) as contratos,
        sum(valor_contratos) as valor
    from {{ ref('mart_contratos_mensual') }}
),

staging as (
    select
        count(*) as contratos,
        sum(valor_del_contrato) as valor
    from {{ ref('stg_secop__contratos') }}
    where fecha_de_firma is not null
)

select
    mart.contratos as contratos_mart,
    staging.contratos as contratos_staging,
    mart.valor as valor_mart,
    staging.valor as valor_staging
from mart
cross join staging
where
    mart.contratos is distinct from staging.contratos
    or mart.valor is distinct from staging.valor
