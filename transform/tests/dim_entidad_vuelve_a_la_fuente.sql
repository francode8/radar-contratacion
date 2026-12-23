-- Cada dato de una entidad lo trae alguno de sus contratos. Por eso son públicos, y la exportación
-- no busca ahí los nombres de los proveedores. Devuelve los datos que no salen de ninguno.
with fuente as (
    select
        {{ clave(['nit_entidad', 'codigo_entidad']) }} as entidad_key,
        *
    from {{ ref('stg_secop__contratos') }}
)

{% for dato in [
    'nit_entidad',
    'codigo_entidad',
    'nombre_entidad',
    'departamento',
    'ciudad',
    'orden',
    'sector',
    'rama',
] %}
    select
        entidades.entidad_key,
        '{{ dato }}' as dato
    from {{ ref('dim_entidad') }} as entidades
    where
        entidades.entidad_key <> '-1'
        and not exists (
            select 1
            from fuente
            where
                fuente.entidad_key = entidades.entidad_key
                and coalesce(fuente.{{ dato }}, 'Sin información') = entidades.{{ dato }}
        )
    {% if not loop.last %}union all{% endif %}
{% endfor %}
