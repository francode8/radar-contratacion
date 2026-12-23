-- Cambios de los contratos después de firmarse: una fila por modificación publicada. El valor de
-- cada versión es el total del contrato, así que lo que cambió es la diferencia con la anterior.
with versiones as (
    select
        publicadas.identificador_modificacion,
        publicadas.id_contrato,
        cast(publicadas.fecha_de_aprobacion as date) as fecha_aprobacion,
        publicadas.orden,
        publicadas.tipo,
        publicadas.valor_version,
        -- Antes de la primera, el valor con el que se firmó. Si esta versión también puede traer
        -- otro cambio, no se sabe cuánto es de cada uno.
        case
            when publicadas.trae_otro_cambio then null
            when publicadas.orden = 1 then iniciales.valor_inicial_estimado
            else lag(publicadas.valor_version) over (
                partition by publicadas.id_contrato
                order by publicadas.orden
            )
        end as valor_anterior,
        publicadas.valor_imposible,
        publicadas.dias_extendidos,
        publicadas.fecha_fin
    from {{ ref('int_modificaciones__publicadas') }} as publicadas
    left join {{ ref('int_contratos__inicial') }} as iniciales
        on publicadas.id_contrato = iniciales.id_contrato
)

select
    identificador_modificacion,
    id_contrato,
    {{ fecha_key('fecha_aprobacion') }} as fecha_aprobacion_key,
    fecha_aprobacion,
    cast(orden as integer) as orden,
    tipo,
    valor_version,
    valor_anterior,
    cast(valor_version - valor_anterior as decimal(18, 2)) as cambio_valor,
    valor_imposible,
    dias_extendidos,
    fecha_fin as fecha_fin_version
from versiones
