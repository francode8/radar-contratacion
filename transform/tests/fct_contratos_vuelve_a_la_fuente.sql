-- Contrato por contrato: desde el hecho y sus dimensiones se vuelve a lo que trae el staging. Así,
-- ninguno se pierde, se repite ni queda con la entidad, el proveedor, la modalidad, la clase o las
-- fechas de otro. Devuelve los que solo están en un lado.
{% set fechas = {
    'firma': 'fecha_de_firma',
    'inicio': 'fecha_de_inicio_del_contrato',
    'fin': 'fecha_de_fin_del_contrato',
} %}

with fuente as (
    select
        contratos.id_contrato,
        if(contratos.codigo_entidad is null, 'Sin información', contratos.nit_entidad)
            as nit_entidad,
        if(contratos.nit_entidad is null, 'Sin información', contratos.codigo_entidad)
            as codigo_entidad,
        proveedores.proveedor_key,
        coalesce(contratos.modalidad_de_contratacion, 'Sin información') as modalidad,
        coalesce(contratos.clase_unspsc, 'Sin información') as clase,
        {% for nombre, columna in fechas.items() %}
            cast(contratos.{{ columna }} as date) as fecha_{{ nombre }},
            case
                when contratos.{{ columna }} is null then 'Sin información'
                when dias_{{ nombre }}.fecha is null then 'Fuera del calendario'
                else cast(dias_{{ nombre }}.fecha as varchar)
            end as dia_{{ nombre }},
        {% endfor %}
        contratos.valor_del_contrato,
        contratos.valor_pagado,
        contratos.fecha_extraccion
    from {{ ref('stg_secop__contratos') }} as contratos
    left join {{ ref('int_contratos__proveedor') }} as proveedores
        on contratos.id_contrato = proveedores.id_contrato
    {% for nombre, columna in fechas.items() %}
        left join {{ ref('dim_fecha') }} as dias_{{ nombre }}
            on cast(contratos.{{ columna }} as date) = dias_{{ nombre }}.fecha
    {% endfor %}
),

estrella as (
    select
        hechos.id_contrato,
        entidades.nit_entidad,
        entidades.codigo_entidad,
        proveedores.proveedor_key,
        modalidades.modalidad,
        categorias.clase,
        {% for nombre in fechas %}
            hechos.fecha_{{ nombre }},
            coalesce(cast(dias_{{ nombre }}.fecha as varchar), dias_{{ nombre }}.nombre_dia)
                as dia_{{ nombre }},
        {% endfor %}
        hechos.valor_contrato,
        hechos.valor_pagado,
        hechos.fecha_extraccion
    from {{ ref('fct_contratos') }} as hechos
    left join {{ ref('dim_entidad') }} as entidades
        on hechos.entidad_key = entidades.entidad_key
    left join {{ ref('dim_proveedor') }} as proveedores
        on hechos.proveedor_key = proveedores.proveedor_key
    left join {{ ref('dim_modalidad') }} as modalidades
        on hechos.modalidad_key = modalidades.modalidad_key
    left join {{ ref('dim_categoria') }} as categorias
        on hechos.categoria_key = categorias.categoria_key
    {% for nombre in fechas %}
        left join {{ ref('dim_fecha') }} as dias_{{ nombre }}
            on hechos.fecha_{{ nombre }}_key = dias_{{ nombre }}.fecha_key
    {% endfor %}
),

-- except all compara en un solo sentido, y hacen falta los dos.
diferencias as (
    (
        select * from fuente
        except all
        select * from estrella
    )
    union all
    (
        select * from estrella
        except all
        select * from fuente
    )
)

select id_contrato
from diferencias
