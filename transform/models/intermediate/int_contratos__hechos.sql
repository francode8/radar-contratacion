-- Los hechos de cada contrato: una fila por contrato, también los que no se han firmado. Las
-- columnas *_key llevan a su dimensión. El valor y el plazo al firmarse son estimados
-- (int_contratos__inicial). De aquí leen las reglas de alerta, y fct_contratos les suma lo que
-- ellas dicen.
with contratos as (
    select *
    from {{ ref('stg_secop__contratos') }}
),

-- Cuántos proveedores se presentaron al proceso de cada contrato. Uno puede responder varias veces;
-- si la fuente trae respuestas y no dice de qué proveedores son, se cuentan las respuestas.
ofertas as (
    select
        cruces.id_contrato,
        case
            when procesos.proveedores_unicos_con_respuestas > 0
                then procesos.proveedores_unicos_con_respuestas
            when procesos.respuestas_al_procedimiento > 0 then procesos.respuestas_al_procedimiento
            -- Donde no hay competencia, el cero no quiere decir que nadie haya ofertado.
            when
                procesos.respuestas_al_procedimiento = 0
                and modalidades.grupo_modalidad = 'Competitiva'
                then 0
        end as oferentes
    from {{ ref('int_contratos__proceso') }} as cruces
    inner join {{ ref('stg_secop__procesos') }} as procesos
        on cruces.id_del_proceso = procesos.id_del_proceso
    left join {{ ref('mapa_modalidades') }} as modalidades
        on procesos.modalidad_de_contratacion = modalidades.modalidad
),

-- Para los pesos constantes: el índice de la base, y el último mes que ha publicado el DANE.
precios as (
    select
        max(mes) as ultimo_mes,
        max(indice) filter (where mes = date '{{ var("ipc_base") }}') as indice_base
    from {{ ref('ipc') }}
)

select
    contratos.id_contrato,
    contratos.url_proceso,

    -- Dimensiones
    {{ clave(['contratos.nit_entidad', 'contratos.codigo_entidad']) }} as entidad_key,
    proveedores.proveedor_key,
    {{ clave(['contratos.modalidad_de_contratacion']) }} as modalidad_key,
    {{ clave(['contratos.clase_unspsc']) }} as categoria_key,
    {{ fecha_key('contratos.fecha_de_firma') }} as fecha_firma_key,
    {{ fecha_key('contratos.fecha_de_inicio_del_contrato') }} as fecha_inicio_key,
    {{ fecha_key('contratos.fecha_de_fin_del_contrato') }} as fecha_fin_key,
    cast(contratos.fecha_de_firma as date) as fecha_firma,
    cast(contratos.fecha_de_inicio_del_contrato as date) as fecha_inicio,
    cast(contratos.fecha_de_fin_del_contrato as date) as fecha_fin,

    -- Qué es y cómo va
    contratos.estado_contrato,
    contratos.tipo_de_contrato,
    coalesce(contratos.tipo_de_contrato = 'Prestación de servicios', false)
        as es_prestacion_servicios,

    -- Cuánto vale, cuánto dura y cuánto cambió
    contratos.valor_del_contrato as valor_contrato,
    -- En double: con decimales, los valores más altos se desbordan al multiplicar.
    cast(
        round(
            cast(contratos.valor_del_contrato as double) * precios.indice_base / indices.indice, 2
        ) as decimal(18, 2)
    ) as valor_contrato_constante,
    calidad.q05 as valor_extremo,
    iniciales.valor_inicial_estimado,
    iniciales.metodo_valor_inicial,
    iniciales.valor_adicionado,
    contratos.valor_pagado,
    iniciales.plazo_inicial_dias,
    iniciales.metodo_plazo_inicial,
    iniciales.dias_adicionados,
    iniciales.n_modificaciones,

    cast(ofertas.oferentes as integer) as n_oferentes,
    contratos.fecha_extraccion
from contratos
cross join precios
-- El índice del mes de la firma o, si no ha salido, el último. Sin firma no hay índice.
left join {{ ref('ipc') }} as indices
    on
        least(date_trunc('month', contratos.fecha_de_firma), precios.ultimo_mes) = indices.mes
        and {{ fecha_key('contratos.fecha_de_firma') }} > 0
left join {{ ref('int_contratos__calidad') }} as calidad
    on contratos.id_contrato = calidad.id_contrato
left join {{ ref('int_contratos__proveedor') }} as proveedores
    on contratos.id_contrato = proveedores.id_contrato
left join {{ ref('int_contratos__inicial') }} as iniciales
    on contratos.id_contrato = iniciales.id_contrato
left join ofertas
    on contratos.id_contrato = ofertas.id_contrato
