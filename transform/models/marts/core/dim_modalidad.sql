-- Modalidades de contratación: las del seed y las que traigan los contratos. Una que el seed no
-- conoce queda «Sin clasificar», para no perder el contrato mientras se decide su grupo.
with modalidades as (
    select modalidad
    from {{ ref('mapa_modalidades') }}
    union
    select modalidad_de_contratacion as modalidad
    from {{ ref('stg_secop__contratos') }}
    where modalidad_de_contratacion is not null
)

select
    {{ clave(['modalidades.modalidad']) }} as modalidad_key,
    modalidades.modalidad,
    coalesce(mapa.grupo_modalidad, 'Sin clasificar') as grupo_modalidad
from modalidades
left join {{ ref('mapa_modalidades') }} as mapa
    on modalidades.modalidad = mapa.modalidad
union all
select
    '-1' as modalidad_key,
    'Sin información' as modalidad,
    'Sin información' as grupo_modalidad
