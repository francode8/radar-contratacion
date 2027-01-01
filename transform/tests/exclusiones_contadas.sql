-- Ningún registro se pierde sin que una regla lo cuente. Lo que trae la fuente es lo que queda en
-- el staging más lo que una regla excluye, tabla por tabla. Los modelos intermedios y
-- fct_contratos traen los mismos contratos del staging. El mart mensual deja por fuera los que
-- cuenta E01, que no tienen mes de firma, y fct_modificaciones, los de E02. Devuelve lo que no
-- cuadra.
{% set tablas = ['contratos', 'procesos', 'adiciones', 'modificaciones', 'proveedores'] %}
{% set modelos_por_contrato = [
    'int_contratos__proceso',
    'int_contratos__calidad',
    'int_contratos__proveedor',
    'int_contratos__inicial',
    'int_contratos__hechos',
    'fct_contratos',
] %}
{% set marts = {
    'mart_contratos_mensual': {'tabla': 'contratos', 'regla': 'E01'},
    'fct_modificaciones': {'tabla': 'modificaciones', 'regla': 'E02'},
} %}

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
        and regla not in ('E01', 'E02')
    group by tabla
),

-- Uno por uno: con la misma cantidad podría faltar un contrato y sobrar otro.
contratos as (
    {% for modelo in ['stg_secop__contratos'] + modelos_por_contrato %}
        select
            id_contrato,
            '{{ modelo }}' as modelo
        from {{ ref(modelo) }}
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

marts as (
    select
        'mart_contratos_mensual' as mart,
        coalesce(sum(contratos), 0) as filas
    from {{ ref('mart_contratos_mensual') }}
    union all
    select
        'fct_modificaciones' as mart,
        count(*) as filas
    from {{ ref('fct_modificaciones') }}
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
    {% for modelo in modelos_por_contrato %}
        union all
        select
            'staging a {{ modelo }}' as paso,
            count(*) filter (modelo = 'stg_secop__contratos') as entran,
            count(*) filter (modelo = '{{ modelo }}') as quedan,
            0 as excluidas
        from contratos
        group by id_contrato
    {% endfor %}
    {% for mart, sale in marts.items() %}
        union all
        select
            'staging a {{ mart }}' as paso,
            staging.filas as entran,
            marts.filas as quedan,
            (
                select sum(resultados.registros)
                from {{ ref('dq_resultados') }} as resultados
                where resultados.regla = '{{ sale.regla }}'
            ) as excluidas
        from staging
        inner join marts
            on marts.mart = '{{ mart }}'
        where staging.tabla = '{{ sale.tabla }}'
    {% endfor %}
)

select
    paso,
    entran,
    quedan,
    excluidas
from pasos
where entran is distinct from quedan + excluidas
