-- El calendario no se salta ningún día, y todos sus años tienen festivos en el seed: si se amplía
-- sin agregarlos, los días hábiles quedarían mal. Devuelve lo que no cumple.
with dias as (
    select
        fecha,
        anio,
        es_festivo,
        lag(fecha) over (order by fecha) as anterior
    from {{ ref('dim_fecha') }}
    where fecha is not null
)

select 'Falta un día antes del ' || fecha as problema
from dias
where fecha - anterior <> 1
union all
select 'No hay festivos en ' || anio as problema
from dias
group by anio
having not bool_or(es_festivo)
