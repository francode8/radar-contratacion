-- Modificación por modificación y columna por columna: están todas las publicadas del staging, una
-- vez, y ninguna otra. El valor anterior es el de la versión que la precede; cuál es, lo dice el
-- modelo que las ordena. Devuelve las que solo están en un lado.
with versiones as (
    select
        modificaciones.identificador_modificacion,
        modificaciones.id_contrato,
        cast(modificaciones.fecha_de_aprobacion as date) as fecha_aprobacion,
        publicadas.orden,
        publicadas.trae_otro_cambio,
        adiciones.tipo,
        if(
            modificaciones.valor_modificacion >= 0
            and modificaciones.valor_modificacion < 10000000000000000,
            modificaciones.valor_modificacion,
            null
        ) as valor,
        modificaciones.valor_modificacion,
        modificaciones.dias_extendidos,
        cast(modificaciones.fecha_fin_contrato as date) as fecha_fin
    from {{ ref('stg_secop__modificaciones') }} as modificaciones
    left join {{ ref('int_modificaciones__publicadas') }} as publicadas
        on modificaciones.identificador_modificacion = publicadas.identificador_modificacion
    left join {{ ref('stg_secop__adiciones') }} as adiciones
        on
            modificaciones.identificador_modificacion = adiciones.identificador
            and modificaciones.id_contrato = adiciones.id_contrato
    where modificaciones.estado_modificacion = 'Publicado'
),

con_la_anterior as (
    select
        versiones.*,
        case
            when versiones.trae_otro_cambio then null
            when versiones.orden = 1 then iniciales.valor_inicial_estimado
            else anteriores.valor
        end as valor_anterior
    from versiones
    left join versiones as anteriores
        on
            versiones.id_contrato = anteriores.id_contrato
            and versiones.orden = anteriores.orden + 1
    left join {{ ref('int_contratos__inicial') }} as iniciales
        on versiones.id_contrato = iniciales.id_contrato
),

fuente as (
    select
        versiones.identificador_modificacion,
        versiones.id_contrato,
        versiones.fecha_aprobacion,
        coalesce(cast(dias.fecha as varchar), 'Fuera del calendario') as dia,
        versiones.orden,
        versiones.tipo,
        versiones.valor,
        versiones.valor_anterior,
        versiones.valor - versiones.valor_anterior as cambio,
        versiones.valor_modificacion is distinct from versiones.valor as valor_imposible,
        versiones.dias_extendidos,
        versiones.fecha_fin
    from con_la_anterior as versiones
    left join {{ ref('dim_fecha') }} as dias
        on versiones.fecha_aprobacion = dias.fecha
),

hecho as (
    select
        hechos.identificador_modificacion,
        hechos.id_contrato,
        hechos.fecha_aprobacion,
        coalesce(cast(dias.fecha as varchar), dias.nombre_dia) as dia,
        hechos.orden,
        hechos.tipo,
        hechos.valor_version,
        hechos.valor_anterior,
        hechos.cambio_valor,
        hechos.valor_imposible,
        hechos.dias_extendidos,
        hechos.fecha_fin_version
    from {{ ref('fct_modificaciones') }} as hechos
    left join {{ ref('dim_fecha') }} as dias
        on hechos.fecha_aprobacion_key = dias.fecha_key
),

-- except all compara en un solo sentido, y hacen falta los dos.
diferencias as (
    (
        select * from fuente
        except all
        select * from hecho
    )
    union all
    (
        select * from hecho
        except all
        select * from fuente
    )
)

select identificador_modificacion
from diferencias
