-- Cambios de los contratos después de firmarse: una fila por modificación publicada. El valor de
-- cada versión es el total del contrato, así que lo que cambió es la diferencia con la anterior.
with versiones as (
    select
        publicadas.identificador_modificacion,
        publicadas.id_contrato,
        cast(publicadas.fecha_de_aprobacion as date) as fecha_aprobacion,
        publicadas.orden,
        adiciones.tipo,
        publicadas.valor_version,
        -- Si la anterior trae un valor imposible, la última que sí trae uno. Antes de la primera,
        -- el valor con el que se firmó.
        coalesce(
            last_value(publicadas.valor_version ignore nulls) over (
                partition by publicadas.id_contrato
                order by publicadas.orden
                rows between unbounded preceding and 1 preceding
            ),
            iniciales.valor_inicial_estimado
        ) as valor_anterior,
        publicadas.valor_imposible,
        publicadas.dias_extendidos,
        publicadas.fecha_fin
    from {{ ref('int_modificaciones__publicadas') }} as publicadas
    left join {{ ref('int_contratos__inicial') }} as iniciales
        on publicadas.id_contrato = iniciales.id_contrato
    left join {{ ref('stg_secop__adiciones') }} as adiciones
        on
            publicadas.identificador_modificacion = adiciones.identificador
            and publicadas.id_contrato = adiciones.id_contrato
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
