-- El calendario: una fila por día, en los años que fija dbt_project.yml. Hay dos filas sin fecha:
-- -1 si el contrato no la trae, y -2 si la trae, pero cae fuera del calendario.
with dias as (
    select cast(dia as date) as fecha
    from
        generate_series(
            timestamp '{{ var("calendario_desde") }}',
            timestamp '{{ var("calendario_hasta") }}',
            interval 1 day
        ) as serie (dia)
),

garantias as (
    select
        dias.fecha,
        coalesce(bool_or(periodos.restriccion = 'Contratación directa'), false) as directa,
        coalesce(bool_or(periodos.restriccion = 'Convenios interadministrativos'), false)
            as convenios
    from dias
    left join {{ ref('ley_garantias') }} as periodos
        on dias.fecha between periodos.fecha_inicio and periodos.fecha_fin
    group by dias.fecha
)

select
    {{ fecha_key('dias.fecha') }} as fecha_key,
    dias.fecha,
    cast(year(dias.fecha) as integer) as anio,
    cast(quarter(dias.fecha) as integer) as trimestre,
    cast(month(dias.fecha) as integer) as mes,
    [
        'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
        'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'
    ][month(dias.fecha)] as nombre_mes,
    cast(isodow(dias.fecha) as integer) as dia_semana,
    ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'][isodow(dias.fecha)]
        as nombre_dia,
    festivos.fecha is not null as es_festivo,
    festivos.nombre as nombre_festivo,
    isodow(dias.fecha) <= 5 and festivos.fecha is null as es_dia_habil,
    month(dias.fecha) = 12 as es_cierre_vigencia,
    garantias.directa as ley_garantias_directa,
    garantias.convenios as ley_garantias_convenios
from dias
inner join garantias
    on dias.fecha = garantias.fecha
left join {{ ref('festivos') }} as festivos
    on dias.fecha = festivos.fecha
{% for clave, texto in [(-1, 'Sin información'), (-2, 'Fuera del calendario')] %}
    union all
    select
        {{ clave }} as fecha_key,
        null as fecha,
        null as anio,
        null as trimestre,
        null as mes,
        '{{ texto }}' as nombre_mes,
        null as dia_semana,
        '{{ texto }}' as nombre_dia,
        null as es_festivo,
        null as nombre_festivo,
        null as es_dia_habil,
        null as es_cierre_vigencia,
        null as ley_garantias_directa,
        null as ley_garantias_convenios
{% endfor %}
