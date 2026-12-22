-- El mart suma lo mismo que los contratos firmados del staging: ni contratos ni pesos de más o de
-- menos. Se compara grupo por grupo, porque el total puede cuadrar aunque un contrato haya cambiado
-- de mes o de modalidad. Devuelve los grupos que solo están en un lado.
with staging as (
    select
        cast(date_trunc('month', fecha_de_firma) as date) as mes,
        departamento,
        coalesce(modalidad_de_contratacion, 'No Definido') as modalidad_de_contratacion,
        count(*) as contratos,
        sum(valor_del_contrato) as valor_contratos,
        fecha_extraccion
    from {{ ref('stg_secop__contratos') }}
    where fecha_de_firma is not null
    group by all
),

mart as (
    select
        mes,
        departamento,
        modalidad_de_contratacion,
        contratos,
        valor_contratos,
        fecha_extraccion
    from {{ ref('mart_contratos_mensual') }}
),

-- except all compara en un solo sentido, y hacen falta los dos.
diferencias as (
    (
        select * from staging
        except all
        select * from mart
    )
    union all
    (
        select * from mart
        except all
        select * from staging
    )
)

select
    mes,
    departamento,
    modalidad_de_contratacion,
    contratos,
    valor_contratos,
    fecha_extraccion
from diferencias
