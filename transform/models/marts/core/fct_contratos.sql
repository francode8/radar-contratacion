-- Contratos: una fila por contrato, también los que no se han firmado. Las columnas *_key llevan a
-- su dimensión. El valor y el plazo al firmarse son estimados (int_contratos__inicial).
with contratos as (
    select *
    from {{ ref('stg_secop__contratos') }}
),

-- Cuántas ofertas recibió el proceso de cada contrato.
ofertas as (
    select
        cruces.id_contrato,
        procesos.respuestas_al_procedimiento as respuestas
    from {{ ref('int_contratos__proceso') }} as cruces
    inner join {{ ref('stg_secop__procesos') }} as procesos
        on cruces.id_del_proceso = procesos.id_del_proceso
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
    iniciales.valor_inicial_estimado,
    iniciales.metodo_valor_inicial,
    iniciales.valor_adicionado,
    contratos.valor_pagado,
    iniciales.plazo_inicial_dias,
    iniciales.metodo_plazo_inicial,
    iniciales.dias_adicionados,
    iniciales.n_modificaciones,

    -- Donde no hay competencia, la fuente pone cero: no quiere decir que nadie haya ofertado.
    cast(
        if(
            ofertas.respuestas = 0 and modalidades.grupo_modalidad is distinct from 'Competitiva',
            null,
            ofertas.respuestas
        ) as integer
    ) as n_oferentes,

    contratos.fecha_extraccion
from contratos
left join {{ ref('int_contratos__proveedor') }} as proveedores
    on contratos.id_contrato = proveedores.id_contrato
left join {{ ref('int_contratos__inicial') }} as iniciales
    on contratos.id_contrato = iniciales.id_contrato
left join ofertas
    on contratos.id_contrato = ofertas.id_contrato
left join {{ ref('mapa_modalidades') }} as modalidades
    on contratos.modalidad_de_contratacion = modalidades.modalidad
