-- Cuántos registros toca cada regla de calidad: una fila por regla. Los textos y los topes salen
-- del seed reglas_calidad; aquí solo se cuenta. Cada regla es una columna verdadera o falsa en la
-- tabla que mide, y su total son las filas de esa tabla.
{% set reglas_por_tabla = {
    'calidad': ['q01', 'q02', 'q03', 'q04', 'q05', 'q06'],
    'contratos': ['e01', 'n02', 'n07', 'n10', 'n11', 'n23'],
    'contratos_fuente': ['n01'],
    'proveedores_fuente': ['n03'],
    'procesos': ['n04'],
    'procesos_competitivos': ['n19', 'n20'],
    'modificaciones': ['e02', 'n06', 'n09'],
    'adiciones': ['n08', 'n12'],
    'proveedores': ['n13'],
    'hechos': ['n14', 'n15', 'n16', 'n17'],
    'iniciales': ['n18'],
    'firmados': ['n21', 'n22'],
} %}

with calidad as (
    select *
    from {{ ref('int_contratos__calidad') }}
),

contratos as (
    select
        contratos.fecha_extraccion,
        contratos.fecha_de_firma is null as e01,
        not exists (
            select 1
            from {{ ref('stg_secop__proveedores') }} as proveedores
            where proveedores.codigo_proveedor = contratos.codigo_proveedor
        ) as n02,
        not exists (
            select 1
            from {{ ref('int_contratos__proceso') }} as cruces
            where
                cruces.id_contrato = contratos.id_contrato
                and cruces.id_del_proceso is not null
        ) as n07,
        contratos.codigo_unspsc is null as n10,
        contratos.ciudad is null as n11,
        not contratos.habilita_pago_adelantado and contratos.valor_de_pago_adelantado > 0 as n23
    from {{ ref('stg_secop__contratos') }} as contratos
),

-- N01 y N03 se miden en la fuente: el staging ya las corrigió.
contratos_fuente as (
    select {{ texto('estado_contrato') }} <> {{ mayuscula_inicial('estado_contrato') }} as n01
    from ({{ ultima_foto('contratos') }}) as fuente
),

proveedores_fuente as (
    -- De un código repetido sobran todas las filas menos una.
    select row_number() over (partition by {{ texto('codigo') }}) > 1 as n03
    from ({{ ultima_foto('proveedores') }}) as fuente
),

procesos as (
    select
        coalesce(modalidades.grupo_modalidad = 'Directa', false)
        and not procesos.adjudicado
        and exists (
            select 1
            from {{ ref('int_contratos__proceso') }} as cruces
            where cruces.id_del_proceso = procesos.id_del_proceso
        ) as n04
    from {{ ref('stg_secop__procesos') }} as procesos
    left join {{ ref('mapa_modalidades') }} as modalidades
        on procesos.modalidad_de_contratacion = modalidades.modalidad
),

-- Los de los indicadores I04 e I09: solo los que terminaron en contrato.
procesos_competitivos as (
    select
        n_oferentes is null as n19,
        ventana_dias is null as n20
    from {{ ref('ind_proceso') }}
),

modificaciones as (
    select
        estado_modificacion is distinct from 'Publicado' as e02,
        estado_modificacion is distinct from 'Publicado' and fecha_de_aprobacion is not null as n06,
        {{ valor_imposible('valor_modificacion') }} as n09
    from {{ ref('stg_secop__modificaciones') }}
),

adiciones as (
    select
        not exists (
            select 1
            from {{ ref('stg_secop__modificaciones') }} as modificaciones
            where
                modificaciones.identificador_modificacion = adiciones.identificador
                and modificaciones.id_contrato = adiciones.id_contrato
        ) as n08,
        adiciones.tipo is null as n12
    from {{ ref('stg_secop__adiciones') }} as adiciones
),

proveedores as (
    select departamento is null as n13
    from {{ ref('stg_secop__proveedores') }}
),

-- Lo que el modelo en estrella no puede decir de un contrato.
hechos as (
    select
        fecha_inicio_key = -1 or fecha_fin_key = -1 as n14,
        -2 in (fecha_firma_key, fecha_inicio_key, fecha_fin_key) as n15,
        valor_inicial_estimado is null as n16,
        plazo_inicial_dias is null as n17
    from {{ ref('fct_contratos') }}
),

-- Los precios que no se usaron para estimar el valor inicial.
iniciales as (
    select precio_no_creible as n18
    from {{ ref('int_contratos__inicial') }}
),

-- Lo que encontraron las reglas de alerta y no es una alerta.
firmados as (
    select
        firmados.dias_desde_registro < 0 as n21,
        valores.valor_observado < -valores.umbral as n22
    from {{ ref('int_contratos__firmados') }} as firmados
    left join {{ ref('alerta_r08_valor_atipico') }} as valores
        on firmados.id_contrato = valores.id_contrato
),

conteos as (
    {% for tabla, reglas in reglas_por_tabla.items() %}
        {% set ultima_tabla = loop.last %}
        {% for regla in reglas %}
            select
                '{{ regla | upper }}' as regla,
                count(*) filter ({{ regla }}) as registros,
                count(*) as total
            from {{ tabla }}
            {% if not (ultima_tabla and loop.last) %}union all{% endif %}
        {% endfor %}
    {% endfor %}
)

-- Si una regla no tiene conteo, o un conteo no tiene regla, la fila sale incompleta y las pruebas
-- not_null detienen el build.
select
    coalesce(reglas.regla, conteos.regla) as regla,
    reglas.tabla,
    reglas.problema,
    reglas.tratamiento,
    conteos.registros,
    conteos.total,
    cast(coalesce(100.0 * conteos.registros / nullif(conteos.total, 0), 0) as decimal(5, 2))
        as porcentaje,
    reglas.tope_porcentaje,
    (select max(contratos.fecha_extraccion) from contratos) as fecha_extraccion
from {{ ref('reglas_calidad') }} as reglas
full join conteos
    on reglas.regla = conteos.regla
