-- Los procesos competitivos de los contratos y los de ind_proceso son los mismos. Aquí se buscan al
-- revés: desde cada contrato hacia su proceso. Devuelve los que faltan o sobran.
with esperados as (
    select distinct cruces.id_del_proceso
    from {{ ref('int_contratos__proceso') }} as cruces
    inner join {{ ref('stg_secop__procesos') }} as procesos
        on cruces.id_del_proceso = procesos.id_del_proceso
    where
        procesos.modalidad_de_contratacion in (
            select modalidades.modalidad
            from {{ ref('mapa_modalidades') }} as modalidades
            where modalidades.grupo_modalidad = 'Competitiva'
        )
)

select coalesce(esperados.id_del_proceso, indicador.id_del_proceso) as id_del_proceso
from esperados
full join {{ ref('ind_proceso') }} as indicador
    on esperados.id_del_proceso = indicador.id_del_proceso
where esperados.id_del_proceso is null or indicador.id_del_proceso is null
