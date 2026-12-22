-- El mart mensual da lo mismo si se calcula con la estrella: quien sume fct_contratos por entidad y
-- modalidad ve las cifras que ya están publicadas. El mart usa el departamento de cada contrato y
-- la estrella, el de su entidad: también falla si una entidad cambia de departamento o si un
-- contrato llega sin entidad. Devuelve los grupos que solo están en un lado.
with estrella as (
    select
        cast(date_trunc('month', hechos.fecha_firma) as date) as mes,
        entidades.departamento,
        if(modalidades.modalidad_key = '-1', 'No Definido', modalidades.modalidad)
            as modalidad_de_contratacion,
        count(*) as contratos,
        sum(hechos.valor_contrato) as valor_contratos,
        hechos.fecha_extraccion
    from {{ ref('fct_contratos') }} as hechos
    inner join {{ ref('dim_entidad') }} as entidades
        on hechos.entidad_key = entidades.entidad_key
    inner join {{ ref('dim_modalidad') }} as modalidades
        on hechos.modalidad_key = modalidades.modalidad_key
    where hechos.fecha_firma is not null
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
        select * from estrella
        except all
        select * from mart
    )
    union all
    (
        select * from mart
        except all
        select * from estrella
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
