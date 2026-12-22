-- Las cinco tablas salen de la misma foto. Devuelve las que traen datos de otro día. Una tabla
-- vacía no tiene fecha y no cuenta.
with fotos as (
    {% for tabla in ['contratos', 'procesos', 'adiciones', 'modificaciones', 'proveedores'] %}
        select
            '{{ tabla }}' as tabla,
            max(fecha_extraccion) as fecha_extraccion
        from {{ ref('stg_secop__' ~ tabla) }}
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

con_la_mas_reciente as (
    select
        tabla,
        fecha_extraccion,
        max(fecha_extraccion) over () as la_mas_reciente
    from fotos
)

select
    tabla,
    fecha_extraccion,
    la_mas_reciente
from con_la_mas_reciente
where fecha_extraccion <> la_mas_reciente
