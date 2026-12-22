-- Entidades compradoras: una fila por NIT y código de SECOP II. Un NIT puede tener varios códigos,
-- como el de una gobernación y el de una de sus secretarías.
with contratos as (
    select *
    from {{ ref('stg_secop__contratos') }}
    where
        nit_entidad is not null
        and codigo_entidad is not null
),

-- Los datos son los del contrato firmado más reciente. La ciudad es la única que a veces falta: si
-- otro contrato la trae, se prefiere ese.
entidades as (
    select *
    from contratos
    qualify
        row_number() over (
            partition by nit_entidad, codigo_entidad
            order by ciudad is null, fecha_de_firma desc nulls last, id_contrato desc
        ) = 1
)

select
    {{ clave(['nit_entidad', 'codigo_entidad']) }} as entidad_key,
    nit_entidad,
    codigo_entidad,
    coalesce(nombre_entidad, 'Sin información') as nombre_entidad,
    coalesce(departamento, 'Sin información') as departamento,
    coalesce(ciudad, 'Sin información') as ciudad,
    coalesce(orden, 'Sin información') as orden,
    coalesce(sector, 'Sin información') as sector,
    coalesce(rama, 'Sin información') as rama
from entidades
union all
select
    '-1' as entidad_key,
    'Sin información' as nit_entidad,
    'Sin información' as codigo_entidad,
    'Sin información' as nombre_entidad,
    'Sin información' as departamento,
    'Sin información' as ciudad,
    'Sin información' as orden,
    'Sin información' as sector,
    'Sin información' as rama
