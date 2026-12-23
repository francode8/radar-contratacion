-- Entidades compradoras: una fila por NIT y código de SECOP II. Un NIT puede tener varios códigos,
-- como el de una gobernación y el de una de sus secretarías. Cada dato es el del contrato firmado
-- más reciente que lo traiga: a algunos les falta la ciudad.
{% set datos = ['nombre_entidad', 'departamento', 'ciudad', 'orden', 'sector', 'rama'] %}

select
    {{ clave(['nit_entidad', 'codigo_entidad']) }} as entidad_key,
    nit_entidad,
    codigo_entidad,
    {% for dato in datos %}
        coalesce(
            last({{ dato }} order by fecha_de_firma nulls first, id_contrato)
            filter ({{ dato }} is not null),
            'Sin información'
        ) as {{ dato }}{% if not loop.last %},{% endif %}
    {% endfor %}
from {{ ref('stg_secop__contratos') }}
where
    nit_entidad is not null
    and codigo_entidad is not null
group by
    nit_entidad,
    codigo_entidad
union all
select
    '-1' as entidad_key,
    'Sin información' as nit_entidad,
    'Sin información' as codigo_entidad,
    {% for dato in datos %}
        'Sin información' as {{ dato }}{% if not loop.last %},{% endif %}
    {% endfor %}
