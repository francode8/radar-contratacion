-- Ningún registro se pierde sin que una regla lo cuente. Lo que trae la fuente es lo que queda en
-- el staging más lo que una regla excluye, tabla por tabla. Los modelos intermedios traen los
-- mismos contratos del staging, y esos son los del mart más los que excluye E01, que no tienen mes
-- de firma. Devuelve lo que no cuadra.
{% set tablas = ['contratos', 'procesos', 'adiciones', 'modificaciones', 'proveedores'] %}
{% set intermedios = ['int_contratos__proceso', 'int_contratos__calidad'] %}

-- La fuente se cuenta sin la macro ultima_foto, para detectar también un error en ella.
with foto as (
    select max(cast(fecha_extraccion as date)) as fecha
    from {{ source('secop', 'contratos') }}
),

fuente as (
    {% for tabla in tablas %}
        select
            '{{ tabla }}' as tabla,
            count(*) as filas
        from {{ source('secop', tabla) }}
        where cast(fecha_extraccion as date) = (select foto.fecha from foto)
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

staging as (
    {% for tabla in tablas %}
        select
            '{{ tabla }}' as tabla,
            count(*) as filas
        from {{ ref('stg_secop__' ~ tabla) }}
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

excluidas as (
    select
        tabla,
        sum(registros) as filas
    from {{ ref('dq_resultados') }}
    where
        tratamiento = 'Se excluye'
        and regla <> 'E01'
    group by tabla
),

-- Uno por uno: con la misma cantidad podría faltar un contrato y sobrar otro.
contratos as (
    {% for modelo in ['stg_secop__contratos'] + intermedios %}
        select
            id_contrato,
            '{{ modelo }}' as modelo
        from {{ ref(modelo) }}
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

mart as (
    select coalesce(sum(contratos), 0) as filas
    from {{ ref('mart_contratos_mensual') }}
),

sin_mes_de_firma as (
    select sum(registros) as filas
    from {{ ref('dq_resultados') }}
    where regla = 'E01'
),

pasos as (
    select
        'fuente a staging, ' || staging.tabla as paso,
        fuente.filas as entran,
        staging.filas as quedan,
        coalesce(excluidas.filas, 0) as excluidas
    from staging
    left join fuente
        on staging.tabla = fuente.tabla
    left join excluidas
        on staging.tabla = excluidas.tabla
    {% for modelo in intermedios %}
        union all
        select
            'staging a {{ modelo }}' as paso,
            count(*) filter (modelo = 'stg_secop__contratos') as entran,
            count(*) filter (modelo = '{{ modelo }}') as quedan,
            0 as excluidas
        from contratos
        group by id_contrato
    {% endfor %}
    union all
    select
        'staging a mart_contratos_mensual' as paso,
        staging.filas as entran,
        mart.filas as quedan,
        sin_mes_de_firma.filas as excluidas
    from staging
    cross join mart
    cross join sin_mes_de_firma
    where staging.tabla = 'contratos'
)

select
    paso,
    entran,
    quedan,
    excluidas
from pasos
where entran is distinct from quedan + excluidas
