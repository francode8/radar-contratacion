-- Las modificaciones que valen, en el orden en que se aprobaron: una fila por modificación
-- publicada. Las canceladas, las rechazadas y las que están en trámite no cambian el contrato.
select
    identificador_modificacion,
    id_contrato,
    row_number() over (
        partition by id_contrato
        order by fecha_de_aprobacion, numero_version, identificador_modificacion
    ) as orden,
    fecha_de_aprobacion,
    -- Cómo queda el contrato en esta versión. El valor es el total, no lo que se adiciona.
    cast(fecha_inicio_contrato as date) as fecha_inicio,
    cast(fecha_fin_contrato as date) as fecha_fin,
    cast(dias_extendidos as integer) as dias_extendidos,
    {{ valor_imposible('valor_modificacion') }} as valor_imposible,
    cast(
        if({{ valor_imposible('valor_modificacion') }}, null, valor_modificacion) as decimal(18, 2)
    ) as valor_version
from {{ ref('stg_secop__modificaciones') }}
where estado_modificacion = 'Publicado'
