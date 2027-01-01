-- Los procesos competitivos de los contratos y los de ind_proceso son los mismos. Aquí se buscan al
-- revés: desde cada contrato hacia su proceso. Devuelve los que faltan o sobran.
with esperados as (
    select distinct cruces.id_del_proceso
    from {{ ref('int_contratos__proceso') }} as cruces
    inner join {{ ref('stg_secop__procesos') }} as procesos
        on cruces.id_del_proceso = procesos.id_del_proceso
    inner join {{ ref('fct_contratos') }} as hechos
        on cruces.id_contrato = hechos.id_contrato
    left join {{ ref('mapa_modalidades') }} as modalidades
        on procesos.modalidad_de_contratacion = modalidades.modalidad
    where
        modalidades.grupo_modalidad = 'Competitiva'
        -- Una modalidad nueva podría ser competitiva, y sus procesos no entraron. Con un contrato
        -- firmado se dan por faltantes: el build se detiene hasta que se clasifique.
        or (
            modalidades.modalidad is null
            and procesos.modalidad_de_contratacion is not null
            and hechos.fecha_firma is not null
        )
)

select coalesce(esperados.id_del_proceso, indicador.id_del_proceso) as id_del_proceso
from esperados
full join {{ ref('ind_proceso') }} as indicador
    on esperados.id_del_proceso = indicador.id_del_proceso
where esperados.id_del_proceso is null or indicador.id_del_proceso is null
