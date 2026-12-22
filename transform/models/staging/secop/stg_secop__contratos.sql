-- Contratos de la foto más reciente: una fila por contrato, con todas las columnas de la lista
-- blanca (config/alcance.yml), sus tipos y nombres claros. Las macros están en macros/limpieza.sql.
-- No se quita ninguna fila: también están los contratos sin fecha de firma.
with fuente as (
    {{ ultima_foto('contratos') }}
)

select
    {{ texto('id_contrato') }} as id_contrato,
    {{ texto('referencia_del_contrato') }} as referencia_del_contrato,
    {{ texto('proceso_de_compra') }} as id_del_portafolio,
    {{ texto('urlproceso') }} as url_proceso,
    {{ aviso('urlproceso') }} as aviso,

    -- Entidad que contrata
    {{ texto('nombre_entidad') }} as nombre_entidad,
    {{ nit_entidad('nit_entidad') }} as nit_entidad,
    {{ texto('codigo_entidad') }} as codigo_entidad,
    {{ texto('departamento') }} as departamento,
    {{ texto('ciudad') }} as ciudad,
    {{ texto('orden') }} as orden,
    {{ mayuscula_inicial('sector') }} as sector,
    {{ texto('rama') }} as rama,
    {{ texto('entidad_centralizada') }} as entidad_centralizada,

    -- Qué se contrata y cómo
    {{ mayuscula_inicial('estado_contrato') }} as estado_contrato,
    {{ texto('tipo_de_contrato') }} as tipo_de_contrato,
    {{ texto('modalidad_de_contratacion') }} as modalidad_de_contratacion,
    {{ texto('justificacion_modalidad_de') }} as justificacion_modalidad,
    nullif(
        regexp_extract(
            codigo_de_categoria_principal,
            '^[\s\p{Z}]*V1\.([0-9]{8})[\s\p{Z}]*$',
            1
        ),
        ''
    ) as codigo_unspsc,
    left(codigo_unspsc, 6) as clase_unspsc,
    {{ texto('origen_de_los_recursos') }} as origen_de_los_recursos,

    -- Proveedor
    {{ texto('codigo_proveedor') }} as codigo_proveedor,
    {{ texto('tipodocproveedor') }} as tipo_documento_proveedor,
    {{ documento('tipodocproveedor', 'documento_proveedor') }} as documento_proveedor,
    {{ texto('proveedor_adjudicado') }} as proveedor_adjudicado,
    {{ si_no('es_grupo') }} as es_grupo,
    {{ si_no('es_pyme') }} as es_pyme,

    -- Fechas, en hora de Colombia
    {{ fecha('fecha_de_firma') }} as fecha_de_firma,
    {{ fecha('fecha_de_inicio_del_contrato') }} as fecha_de_inicio_del_contrato,
    {{ fecha('fecha_de_fin_del_contrato') }} as fecha_de_fin_del_contrato,
    {{ fecha('fecha_inicio_liquidacion') }} as fecha_inicio_liquidacion,
    {{ fecha('fecha_fin_liquidacion') }} as fecha_fin_liquidacion,
    {{ fecha('ultima_actualizacion') }} as ultima_actualizacion,

    -- Plazo
    {{ duracion('duraci_n_del_contrato') }} as duracion,
    {{ unidad_de_duracion('duraci_n_del_contrato') }} as unidad_de_duracion,
    {{ entero('dias_adicionados') }} as dias_adicionados,
    {{ si_no('el_contrato_puede_ser_prorrogado') }} as puede_ser_prorrogado,
    {{ si_no('liquidaci_n') }} as tiene_liquidacion,

    -- Valores, en pesos corrientes
    {{ monto('valor_del_contrato') }} as valor_del_contrato,
    {{ si_no('habilita_pago_adelantado') }} as habilita_pago_adelantado,
    {{ monto('valor_de_pago_adelantado') }} as valor_de_pago_adelantado,
    {{ monto('valor_facturado') }} as valor_facturado,
    {{ monto('valor_pendiente_de_pago') }} as valor_pendiente_de_pago,
    {{ monto('valor_pagado') }} as valor_pagado,
    {{ monto('valor_pendiente_de_ejecucion') }} as valor_pendiente_de_ejecucion,

    -- Viene del nombre de la carpeta (fecha_extraccion=AAAA-MM-DD).
    cast(fecha_extraccion as date) as fecha_extraccion
from fuente
