-- El DANE publica el índice de un mes hacia el quinto día hábil del siguiente: diez días después de
-- que termina un mes, su índice ya debería estar en el seed ipc. Mientras falte, los contratos
-- firmados ese mes usan el último que haya. Solo avisa. Devuelve los meses que faltan.
{{ config(severity='warn') }}

with esperados as (
    select cast(serie.mes as date) as mes
    from (
        select date_trunc('month', max(fecha_extraccion) - interval 10 day) as mes_en_curso
        from {{ ref('fct_contratos') }}
    ) as foto,
        generate_series(
            timestamp '{{ var("calendario_desde") }}',
            foto.mes_en_curso - interval 1 month,
            interval 1 month
        ) as serie (mes)
)

select esperados.mes
from esperados
left join {{ ref('ipc') }} as ipc
    on esperados.mes = ipc.mes
where ipc.mes is null
order by esperados.mes
