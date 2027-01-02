-- Cada contrato firmado tiene un puntaje, y sale de sus alertas: de cada familia, la que más pesa.
-- Aquí se calcula otra vez y desde fct_contratos, para que se note si alguno se perdió por el
-- camino. Devuelve los que faltan, los que sobran y los que no cuadran.
with contratos as (
    select id_contrato
    from {{ ref('fct_contratos') }}
    where fecha_firma_key > 0
),

-- En cada familia, la alerta que más pesa queda de primera.
ordenadas as (
    select
        evaluacion.id_contrato,
        reglas.peso,
        row_number() over (
            partition by evaluacion.id_contrato, reglas.familia
            order by reglas.peso desc
        ) as puesto
    from {{ ref('int_reglas__evaluacion') }} as evaluacion
    inner join {{ ref('dim_regla') }} as reglas
        on evaluacion.regla = reglas.regla and reglas.vigente
    where evaluacion.activa
),

esperados as (
    select
        contratos.id_contrato,
        coalesce(sum(ordenadas.peso), 0) as puntaje
    from contratos
    left join ordenadas
        on contratos.id_contrato = ordenadas.id_contrato and ordenadas.puesto = 1
    group by contratos.id_contrato
)

select
    coalesce(esperados.id_contrato, prioridades.id_contrato) as id_contrato,
    esperados.puntaje as puntaje_esperado,
    prioridades.puntaje,
    prioridades.prioridad
from esperados
full join {{ ref('int_contratos__prioridad') }} as prioridades
    on esperados.id_contrato = prioridades.id_contrato
where
    esperados.puntaje is distinct from prioridades.puntaje
    or prioridades.prioridad is distinct from case
        when esperados.puntaje = 0 then 'Sin alerta'
        when esperados.puntaje < {{ var('puntaje_media') }} then 'Baja'
        when esperados.puntaje < {{ var('puntaje_alta') }} then 'Media'
        else 'Alta'
    end
