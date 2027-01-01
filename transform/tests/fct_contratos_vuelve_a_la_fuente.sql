-- Contrato por contrato y columna por columna: desde el hecho y sus dimensiones se vuelve a lo que
-- trae el staging. Así, ninguno se pierde, se repite ni queda con la entidad, el proveedor, la
-- modalidad, la clase, las fechas o las cifras de otro. El proveedor, las estimaciones y la
-- prioridad se comparan con el modelo que los calcula, y de un proveedor protegido no debe salir
-- ninguna. Devuelve los que solo están en un lado.
{% set fechas = {
    'firma': 'fecha_de_firma',
    'inicio': 'fecha_de_inicio_del_contrato',
    'fin': 'fecha_de_fin_del_contrato',
} %}

with cambios as (
    select
        id_contrato,
        count(*) as publicadas
    from {{ ref('stg_secop__modificaciones') }}
    where estado_modificacion = 'Publicado'
    group by id_contrato
),

oferentes as (
    select
        cruces.id_contrato,
        if(
            procesos.proveedores_unicos_con_respuestas > 0,
            procesos.proveedores_unicos_con_respuestas,
            procesos.respuestas_al_procedimiento
        ) as cuantos,
        modalidades.grupo_modalidad is not distinct from 'Competitiva' as con_competencia
    from {{ ref('int_contratos__proceso') }} as cruces
    inner join {{ ref('stg_secop__procesos') }} as procesos
        on cruces.id_del_proceso = procesos.id_del_proceso
    left join {{ ref('mapa_modalidades') }} as modalidades
        on procesos.modalidad_de_contratacion = modalidades.modalidad
),

-- El último índice que se conocía el día de cada firma.
precios as (
    select
        contratos.id_contrato,
        arg_max(ipc.indice, ipc.mes) as indice
    from {{ ref('stg_secop__contratos') }} as contratos
    inner join {{ ref('ipc') }} as ipc
        on contratos.fecha_de_firma >= ipc.mes
    group by contratos.id_contrato
),

base as (
    select indice
    from {{ ref('ipc') }}
    where mes = date '{{ var("ipc_base") }}'
),

fuente as (
    select
        contratos.id_contrato,
        contratos.url_proceso,
        contratos.estado_contrato,
        contratos.tipo_de_contrato,
        contratos.tipo_de_contrato is not distinct from 'Prestación de servicios' as es_servicios,
        -- Si falta el NIT o el código, no se sabe cuál es.
        if(
            contratos.nit_entidad is null or contratos.codigo_entidad is null,
            'Sin información',
            contratos.nit_entidad
        ) as nit_entidad,
        if(
            contratos.nit_entidad is null or contratos.codigo_entidad is null,
            'Sin información',
            contratos.codigo_entidad
        ) as codigo_entidad,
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
        if(
            dias_firma.fecha is null,
            null,
            cast(
                round(
                    cast(contratos.valor_del_contrato as double) * base.indice / precios.indice, 2
                ) as decimal(18, 2)
            )
        ) as valor_contrato_constante,
        calidad.q05,
        contratos.valor_pagado,
        iniciales.valor_inicial_estimado,
        iniciales.metodo_valor_inicial,
        contratos.valor_del_contrato - iniciales.valor_inicial_estimado as valor_adicionado,
        iniciales.plazo_inicial_dias,
        iniciales.metodo_plazo_inicial,
        iniciales.dias_adicionados,
        coalesce(cambios.publicadas, 0) as n_modificaciones,
        -- Cero solo dice algo si hay competencia.
        if(
            oferentes.cuantos > 0 or (oferentes.cuantos = 0 and oferentes.con_competencia),
            oferentes.cuantos,
            null
        ) as n_oferentes,
        if(proveedores.protegido, null, prioridades.puntaje) as puntaje_alerta,
        case
            when dias_firma.fecha is null then 'Sin firma'
            when proveedores.protegido then 'Solo en cifras'
            else prioridades.prioridad
        end as prioridad,
        if(proveedores.protegido, null, prioridades.reglas_aplicables) as reglas_aplicables,
        if(proveedores.protegido, null, prioridades.reglas_evaluadas) as reglas_evaluadas,
        contratos.fecha_extraccion
    from {{ ref('stg_secop__contratos') }} as contratos
    cross join base
    left join precios
        on contratos.id_contrato = precios.id_contrato
    left join {{ ref('int_contratos__calidad') }} as calidad
        on contratos.id_contrato = calidad.id_contrato
    left join {{ ref('int_contratos__proveedor') }} as proveedores
        on contratos.id_contrato = proveedores.id_contrato
    left join {{ ref('int_contratos__inicial') }} as iniciales
        on contratos.id_contrato = iniciales.id_contrato
    left join cambios
        on contratos.id_contrato = cambios.id_contrato
    left join oferentes
        on contratos.id_contrato = oferentes.id_contrato
    left join {{ ref('int_contratos__prioridad') }} as prioridades
        on contratos.id_contrato = prioridades.id_contrato
    {% for nombre, columna in fechas.items() %}
        left join {{ ref('dim_fecha') }} as dias_{{ nombre }}
            on cast(contratos.{{ columna }} as date) = dias_{{ nombre }}.fecha
    {% endfor %}
),

estrella as (
    select
        hechos.id_contrato,
        hechos.url_proceso,
        hechos.estado_contrato,
        hechos.tipo_de_contrato,
        hechos.es_prestacion_servicios,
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
        hechos.valor_contrato_constante,
        hechos.valor_extremo,
        hechos.valor_pagado,
        hechos.valor_inicial_estimado,
        hechos.metodo_valor_inicial,
        hechos.valor_adicionado,
        hechos.plazo_inicial_dias,
        hechos.metodo_plazo_inicial,
        hechos.dias_adicionados,
        hechos.n_modificaciones,
        hechos.n_oferentes,
        hechos.puntaje_alerta,
        hechos.prioridad,
        hechos.reglas_aplicables,
        hechos.reglas_evaluadas,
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
