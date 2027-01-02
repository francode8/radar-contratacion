-- Contratos: una fila por contrato, también los que no se han firmado. Son los hechos de
-- int_contratos__hechos y, de cada uno, por dónde empezar a revisar. Lo que dicen las reglas de un
-- contrato con un proveedor protegido no sale (ADR-005): su enlace lleva a su nombre en SECOP II.
select
    hechos.id_contrato,
    hechos.url_proceso,

    -- Dimensiones
    hechos.entidad_key,
    hechos.proveedor_key,
    hechos.modalidad_key,
    hechos.categoria_key,
    hechos.fecha_firma_key,
    hechos.fecha_inicio_key,
    hechos.fecha_fin_key,
    hechos.fecha_firma,
    hechos.fecha_inicio,
    hechos.fecha_fin,

    -- Qué es y cómo va
    hechos.estado_contrato,
    hechos.tipo_de_contrato,
    hechos.es_prestacion_servicios,

    -- Cuánto vale, cuánto dura y cuánto cambió
    hechos.valor_contrato,
    hechos.valor_contrato_constante,
    hechos.valor_extremo,
    hechos.valor_inicial_estimado,
    hechos.metodo_valor_inicial,
    hechos.valor_adicionado,
    hechos.valor_pagado,
    hechos.plazo_inicial_dias,
    hechos.metodo_plazo_inicial,
    hechos.dias_adicionados,
    hechos.n_modificaciones,
    hechos.n_oferentes,

    -- Qué dicen las reglas
    if(not proveedores.protegido, prioridades.puntaje, null) as puntaje_alerta,
    case
        when hechos.fecha_firma_key < 0 then 'Sin firma'
        when not proveedores.protegido then prioridades.prioridad
        else 'Solo en cifras'
    end as prioridad,
    -- Las cuentas tampoco: si falta el detalle de una adición, R01 solo se evalúa cuando ya pasa el
    -- umbral, y una regla de más diría que hay una alerta.
    if(not proveedores.protegido, prioridades.reglas_aplicables, null) as reglas_aplicables,
    if(not proveedores.protegido, prioridades.reglas_evaluadas, null) as reglas_evaluadas,

    hechos.fecha_extraccion
from {{ ref('int_contratos__hechos') }} as hechos
left join {{ ref('dim_proveedor') }} as proveedores
    on hechos.proveedor_key = proveedores.proveedor_key
left join {{ ref('int_contratos__prioridad') }} as prioridades
    on hechos.id_contrato = prioridades.id_contrato
