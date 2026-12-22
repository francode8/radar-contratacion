-- Las modificaciones que valen, en el orden en que se aprobaron: una fila por modificación
-- publicada. Las canceladas, las rechazadas y las que están en trámite no cambian el contrato.
select
    modificaciones.identificador_modificacion,
    modificaciones.id_contrato,
    row_number() over (
        partition by modificaciones.id_contrato
        order by
            modificaciones.fecha_de_aprobacion,
            modificaciones.numero_version,
            modificaciones.identificador_modificacion
    ) as orden,
    modificaciones.fecha_de_aprobacion,
    -- Qué cambió. La fuente lo publica en otra tabla.
    adiciones.tipo,
    -- Cómo queda el contrato en esta versión. El valor es el total, no lo que se adiciona.
    cast(modificaciones.fecha_inicio_contrato as date) as fecha_inicio,
    cast(modificaciones.fecha_fin_contrato as date) as fecha_fin,
    cast(modificaciones.dias_extendidos as integer) as dias_extendidos,
    {{ valor_imposible('modificaciones.valor_modificacion') }} as valor_imposible,
    cast(
        if(
            {{ valor_imposible('modificaciones.valor_modificacion') }},
            null,
            modificaciones.valor_modificacion
        ) as decimal(18, 2)
    ) as valor_version
from {{ ref('stg_secop__modificaciones') }} as modificaciones
left join {{ ref('stg_secop__adiciones') }} as adiciones
    on
        modificaciones.identificador_modificacion = adiciones.identificador
        and modificaciones.id_contrato = adiciones.id_contrato
where modificaciones.estado_modificacion = 'Publicado'
