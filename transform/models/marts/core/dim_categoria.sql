-- Qué se contrata: una fila por clase UNSPSC, las del seed y las que traigan los contratos. Si el
-- seed no tiene el nombre de una clase, su familia y su grupo salen de otra clase de la familia.
with clases as (
    select clase
    from {{ ref('unspsc') }}
    union
    select clase_unspsc as clase
    from {{ ref('stg_secop__contratos') }}
    where clase_unspsc is not null
),

-- En el seed, una familia tiene un solo nombre y un solo grupo.
familias as (
    select distinct
        familia,
        nombre_familia,
        grupo,
        nombre_grupo
    from {{ ref('unspsc') }}
)

select
    {{ clave(['clases.clase']) }} as categoria_key,
    clases.clase,
    coalesce(nombres.nombre_clase, 'Sin nombre') as nombre_clase,
    left(clases.clase, 4) as familia,
    coalesce(familias.nombre_familia, 'Sin nombre') as nombre_familia,
    coalesce(familias.grupo, 'Sin nombre') as grupo,
    coalesce(familias.nombre_grupo, 'Sin nombre') as nombre_grupo
from clases
left join {{ ref('unspsc') }} as nombres
    on clases.clase = nombres.clase
left join familias
    on left(clases.clase, 4) = familias.familia
union all
select
    '-1' as categoria_key,
    'Sin información' as clase,
    'Sin información' as nombre_clase,
    'Sin información' as familia,
    'Sin información' as nombre_familia,
    'Sin información' as grupo,
    'Sin información' as nombre_grupo
