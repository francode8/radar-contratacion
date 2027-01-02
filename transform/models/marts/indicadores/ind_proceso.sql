-- Los procesos competitivos que terminaron en contrato: una fila por proceso, aunque haya dado
-- varios. En la fuente, cada fase de un proceso es otra fila (las observaciones, por ejemplo), y
-- contarlas todas daría procesos de más: int_contratos__proceso ya escogió la del contrato.
with procesos_con_contrato as (
    -- Los contratos de un proceso son de la misma entidad y traen los mismos oferentes.
    select
        cruces.id_del_proceso,
        arg_min(hechos.entidad_key, hechos.id_contrato) as entidad_key,
        arg_min(hechos.n_oferentes, hechos.id_contrato) as n_oferentes
    from {{ ref('int_contratos__hechos') }} as hechos
    inner join {{ ref('int_contratos__proceso') }} as cruces
        on hechos.id_contrato = cruces.id_contrato
    where cruces.id_del_proceso is not null
    group by cruces.id_del_proceso
),

procesos as (
    select
        procesos.*,
        cast(procesos.fecha_de_publicacion as date) as publicacion,
        cast(procesos.fecha_de_recepcion_de_respuestas as date) as cierre
    from {{ ref('stg_secop__procesos') }} as procesos
    inner join {{ ref('mapa_modalidades') }} as modalidades
        on procesos.modalidad_de_contratacion = modalidades.modalidad
    where modalidades.grupo_modalidad = 'Competitiva'
)

select
    procesos.id_del_proceso,
    procesos.url_proceso,
    procesos_con_contrato.entidad_key,
    {{ clave(['procesos.modalidad_de_contratacion']) }} as modalidad_key,
    {{ fecha_key('procesos.publicacion') }} as fecha_publicacion_key,
    procesos.publicacion as fecha_publicacion,
    procesos.cierre as fecha_cierre_ofertas,
    -- Sin ventana si se publicó fuera del calendario, o si cerró antes de publicarse.
    cast(
        if(
            fecha_publicacion_key > 0
            and procesos.fecha_de_recepcion_de_respuestas >= procesos.fecha_de_publicacion,
            date_diff('day', procesos.publicacion, procesos.cierre),
            null
        ) as integer
    ) as ventana_dias,
    -- Cero no puede ser: hubo contrato.
    nullif(procesos_con_contrato.n_oferentes, 0) as n_oferentes
from procesos
inner join procesos_con_contrato
    on procesos.id_del_proceso = procesos_con_contrato.id_del_proceso
