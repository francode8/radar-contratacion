-- Cada medida de una casilla (una entidad, en un año y un ámbito) cuenta los mismos contratos que
-- fct_contratos, y suma el mismo valor. En I04 son los procesos y los oferentes de ind_proceso. Los
-- ámbitos salen aquí de las marcas del hecho, sin pasar por int_contratos__ambito. Devuelve lo que
-- no cuadra, y las medidas que falten o sobren.
{% set ambitos = {
    'Todos': 'true',
    'Sin prestación de servicios': 'not es_prestacion_servicios',
    'Sin extremos': 'not valor_extremo',
    'Sin prestación de servicios ni extremos': 'not (es_prestacion_servicios or valor_extremo)',
} %}

with casillas as (
    {% for ambito, condicion in ambitos.items() %}
        select
            entidad_key,
            year(fecha_firma) as anio,
            '{{ ambito }}' as ambito,
            'contratos' as cuenta,
            count(*) as cuantos,
            sum(greatest(valor_contrato, 0)) as suma,
            max(fecha_firma) as ultima_firma
        from {{ ref('fct_contratos') }}
        where fecha_firma_key > 0 and {{ condicion }}
        group by entidad_key, year(fecha_firma)
        union all
    {% endfor %}
    select
        entidad_key,
        year(fecha_publicacion) as anio,
        'Todos' as ambito,
        'procesos' as cuenta,
        count(*) as cuantos,
        coalesce(sum(n_oferentes), 0) as suma,
        null as ultima_firma
    from {{ ref('ind_proceso') }}
    where fecha_publicacion_key > 0
    group by entidad_key, year(fecha_publicacion)
),

precios as (
    select last_day(max(mes)) as ultimo_dia
    from {{ ref('ipc') }}
),

medidas as (
    select distinct
        medida,
        if(indicador = 'I04', 'procesos', 'contratos') as cuenta,
        indicador = 'I12' as solo_en_todos
    from {{ ref('ind_entidad_anual') }}
),

esperadas as (
    select
        casillas.*,
        medidas.medida,
        casillas.ultima_firma > precios.ultimo_dia as es_provisional
    from casillas
    inner join medidas
        on
            casillas.cuenta = medidas.cuenta
            and (casillas.ambito = 'Todos' or not medidas.solo_en_todos)
    cross join precios
)

select
    coalesce(esperadas.entidad_key, publicadas.entidad_key) as entidad_key,
    coalesce(esperadas.anio, publicadas.anio) as anio,
    coalesce(esperadas.ambito, publicadas.ambito) as ambito,
    coalesce(esperadas.medida, publicadas.medida) as medida,
    esperadas.cuantos,
    esperadas.suma,
    publicadas.n_total,
    publicadas.numerador,
    publicadas.nota
from esperadas
full join {{ ref('ind_entidad_anual') }} as publicadas
    on
        esperadas.entidad_key = publicadas.entidad_key
        and esperadas.anio = publicadas.anio
        and esperadas.ambito = publicadas.ambito
        and esperadas.medida = publicadas.medida
where
    esperadas.cuantos is distinct from publicadas.n_total
    or case publicadas.medida
        when 'contratos' then publicadas.numerador is distinct from esperadas.cuantos
        when 'valor' then publicadas.numerador is distinct from esperadas.suma
        when 'oferentes_promedio' then publicadas.numerador is distinct from esperadas.suma
        when 'valor_constante'
            then coalesce(publicadas.nota = 'IPC provisional', false) <> esperadas.es_provisional
        else false
    end
