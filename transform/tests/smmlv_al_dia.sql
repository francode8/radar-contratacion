-- El salario mínimo de un año se fija en los últimos días del anterior. Mientras falte en el seed
-- smmlv, las reglas que miden en salarios mínimos usan el último que haya. Solo avisa. Devuelve los
-- años que faltan.
{{ config(severity='warn') }}

with esperados as (
    select cast(serie.anio as integer) as anio
    from (select year(max(fecha_extraccion)) as hoy from {{ ref('fct_contratos') }}) as foto,
        generate_series(year(date '{{ var("calendario_desde") }}'), foto.hoy) as serie (anio)
)

select esperados.anio
from esperados
left join {{ ref('smmlv') }} as salarios
    on esperados.anio = salarios.anio
where salarios.anio is null
order by esperados.anio
