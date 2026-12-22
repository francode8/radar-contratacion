-- Las cinco tablas salen de la misma foto, y su fecha es la de contratos. Devuelve las tablas que
-- no tienen un archivo de ese día o tienen uno más nuevo. Mira los archivos y no las filas: una
-- tabla sin filas ese día sí está en la foto.
{% set raw = env_var('RADAR_RAW', '') or 'data/raw' %}

with foto as (
    select max(cast(fecha_extraccion as date)) as fecha
    from {{ source('secop', 'contratos') }}
),

archivos as (
    {% for tabla in ['contratos', 'procesos', 'adiciones', 'modificaciones', 'proveedores'] %}
        select
            '{{ tabla }}' as tabla,
            max(
                cast(regexp_extract(file, 'fecha_extraccion=([0-9-]+)[/\\][^/\\]+$', 1) as date)
            ) as ultima
        from glob('{{ raw }}/{{ tabla }}/fecha_extraccion=*/*.parquet')
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    archivos.tabla,
    archivos.ultima,
    foto.fecha
from archivos
cross join foto
where archivos.ultima is distinct from foto.fecha
