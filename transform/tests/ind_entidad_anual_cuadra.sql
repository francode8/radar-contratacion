-- Cada año y ámbito suma los mismos contratos y el mismo valor que fct_contratos, e I04, los mismos
-- procesos y oferentes que ind_proceso. Los ámbitos salen aquí de las marcas del hecho, sin pasar
-- por int_contratos__ambito. Devuelve lo que no cuadra.
{% set ambitos = {
    'Todos': 'true',
    'Sin prestación de servicios': 'not es_prestacion_servicios',
    'Sin extremos': 'not valor_extremo',
    'Sin prestación de servicios ni extremos': 'not (es_prestacion_servicios or valor_extremo)',
} %}

with esperados as (
    {% for ambito, condicion in ambitos.items() %}
        select
            '{{ ambito }}' as ambito,
            year(fecha_firma) as anio,
            count(*) as cuantos,
            sum(greatest(valor_contrato, 0)) as suma
        from {{ ref('fct_contratos') }}
        where fecha_firma_key > 0 and {{ condicion }}
        group by year(fecha_firma)
        union all
    {% endfor %}
    select
        'Procesos' as ambito,
        year(fecha_publicacion) as anio,
        count(*) as cuantos,
        coalesce(sum(n_oferentes), 0) as suma
    from {{ ref('ind_proceso') }}
    where fecha_publicacion_key > 0
    group by year(fecha_publicacion)
),

publicados as (
    select
        if(indicador = 'I04', 'Procesos', ambito) as ambito,
        anio,
        sum(
            case medida when 'contratos' then numerador when 'pct_un_oferente' then n_total end
        ) as cuantos,
        sum(if(medida in ('valor', 'oferentes_promedio'), numerador, null)) as suma
    from {{ ref('ind_entidad_anual') }}
    group by if(indicador = 'I04', 'Procesos', ambito), anio
)

select
    coalesce(esperados.ambito, publicados.ambito) as ambito,
    coalesce(esperados.anio, publicados.anio) as anio,
    esperados.cuantos,
    publicados.cuantos as cuantos_publicados,
    esperados.suma,
    publicados.suma as suma_publicada
from esperados
full join publicados
    on esperados.ambito = publicados.ambito and esperados.anio = publicados.anio
where
    esperados.cuantos is distinct from publicados.cuantos
    or esperados.suma is distinct from publicados.suma
