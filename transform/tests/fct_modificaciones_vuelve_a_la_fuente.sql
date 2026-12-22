-- Modificación por modificación: están todas las publicadas del staging, una vez, y ninguna otra.
-- Devuelve las que solo están en un lado.
with fuente as (
    select
        identificador_modificacion,
        id_contrato,
        cast(fecha_de_aprobacion as date) as fecha_aprobacion,
        if(valor_modificacion < 10000000000000000, valor_modificacion, null) as valor,
        dias_extendidos,
        cast(fecha_fin_contrato as date) as fecha_fin
    from {{ ref('stg_secop__modificaciones') }}
    where estado_modificacion = 'Publicado'
),

hecho as (
    select
        identificador_modificacion,
        id_contrato,
        fecha_aprobacion,
        valor_version,
        dias_extendidos,
        fecha_fin_version
    from {{ ref('fct_modificaciones') }}
),

-- except all compara en un solo sentido, y hacen falta los dos.
diferencias as (
    (
        select * from fuente
        except all
        select * from hecho
    )
    union all
    (
        select * from hecho
        except all
        select * from fuente
    )
)

select identificador_modificacion
from diferencias
