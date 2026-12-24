-- Qué parte de lo que contrata una entidad en un año le toca a cada proveedor.
with sumas as (
    select
        entidad_key,
        anio,
        ambito,
        proveedor_key,
        count(*) as contratos,
        sum(valor) as valor
    from {{ ref('int_contratos__ambito') }}
    -- Los que no dicen quién es su proveedor comparten la clave -1, y juntos parecerían uno solo.
    where proveedor_key <> '-1'
    group by entidad_key, anio, ambito, proveedor_key
)

select
    *,
    cast(valor as double)
    / nullif(sum(valor) over (partition by entidad_key, anio, ambito), 0) as participacion,
    cast(
        row_number() over (
            partition by entidad_key, anio, ambito
            order by valor desc, proveedor_key asc
        ) as integer
    ) as puesto
from sumas
