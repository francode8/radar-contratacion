-- Procesos de la foto más reciente: una fila por proceso. Todas sus horas vienen en hora de
-- Colombia. La fase se escribe en español con el seed mapa_fases; una que el mapa no conozca queda
-- como la escribe la fuente.
with fuente as (
    {{ ultima_foto('procesos') }}
),

fases as (
    select
        fase_fuente,
        fase
    from {{ ref('mapa_fases') }}
)

select
    {{ texto('fuente.id_del_proceso') }} as id_del_proceso,
    {{ texto('fuente.id_del_portafolio') }} as id_del_portafolio,
    {{ texto('fuente.id_contrato') }} as id_contrato,
    {{ texto('fuente.urlproceso') }} as url_proceso,
    {{ aviso('fuente.urlproceso') }} as aviso,

    -- Entidad que compra
    {{ texto('fuente.entidad') }} as nombre_entidad,
    {{ nit_entidad('fuente.nit_entidad') }} as nit_entidad,
    {{ texto('fuente.codigo_entidad') }} as codigo_entidad,
    {{ texto('fuente.departamento_entidad') }} as departamento,

    -- Qué se compra y cómo va
    {{ texto('fuente.modalidad_de_contratacion') }} as modalidad_de_contratacion,
    {{ texto('fuente.tipo_de_contrato') }} as tipo_de_contrato,
    coalesce(por_fase.fase, {{ texto('fuente.fase') }}) as fase,
    {{ texto('fuente.estado_del_procedimiento') }} as estado_del_procedimiento,
    coalesce(por_resumen.fase, {{ texto('fuente.estado_resumen') }}) as estado_resumen,
    {{ si_no('fuente.adjudicado') }} as adjudicado,

    -- Fechas
    {{ fecha('fuente.fecha_de_publicacion_del') }} as fecha_de_publicacion,
    {{ fecha('fuente.fecha_de_ultima_publicaci') }} as fecha_de_ultima_publicacion,
    {{ fecha('fuente.fecha_de_recepcion_de') }} as fecha_de_recepcion_de_respuestas,
    {{ fecha('fuente.fecha_de_apertura_de_respuesta') }} as fecha_de_apertura_de_respuesta,
    {{ fecha('fuente.fecha_de_apertura_efectiva') }} as fecha_de_apertura_efectiva,
    {{ fecha('fuente.fecha_adjudicacion') }} as fecha_adjudicacion,

    -- Valores, en pesos corrientes, y plazo
    {{ monto('fuente.precio_base') }} as precio_base,
    {{ monto('fuente.valor_total_adjudicacion') }} as valor_total_adjudicacion,
    {{ entero('fuente.duracion') }} as duracion,
    {{ unidad_de_duracion('fuente.unidad_de_duracion') }} as unidad_de_duracion,

    -- Competencia
    {{ entero('fuente.proveedores_invitados') }} as proveedores_invitados,
    {{ entero('fuente.proveedores_con_invitacion') }} as proveedores_con_invitacion,
    {{ entero('fuente.respuestas_al_procedimiento') }} as respuestas_al_procedimiento,
    {{ entero('fuente.proveedores_unicos_con') }} as proveedores_unicos_con_respuestas,
    {{ entero('fuente.numero_de_lotes') }} as numero_de_lotes,

    cast(fuente.fecha_extraccion as date) as fecha_extraccion
from fuente
left join fases as por_fase
    on {{ texto('fuente.fase') }} = por_fase.fase_fuente
left join fases as por_resumen
    on {{ texto('fuente.estado_resumen') }} = por_resumen.fase_fuente
