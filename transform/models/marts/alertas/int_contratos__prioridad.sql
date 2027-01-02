-- El puntaje y la prioridad de revisión: una fila por contrato firmado, porque R02 y R08 les
-- aplican a todos. Dice por dónde empezar a revisar. No es una probabilidad ni prueba nada.
with reglas as (
    -- R10 pesa cero: se mide, y no cuenta aquí.
    select
        regla,
        familia,
        peso
    from {{ ref('dim_regla') }}
    where vigente and peso > 0
),

-- De cada familia suma solo la alerta que más pesa: alargar un contrato y subirle el valor suele
-- ser un mismo hecho, y no dos.
por_familia as (
    select
        evaluacion.id_contrato,
        count(*) as aplicables,
        count(evaluacion.activa) as evaluadas,
        max(if(evaluacion.activa, reglas.peso, 0)) as puntos
    from {{ ref('int_reglas__evaluacion') }} as evaluacion
    inner join reglas
        on evaluacion.regla = reglas.regla
    group by evaluacion.id_contrato, reglas.familia
),

puntajes as (
    select
        id_contrato,
        cast(sum(puntos) as integer) as puntaje,
        cast(sum(aplicables) as integer) as reglas_aplicables,
        cast(sum(evaluadas) as integer) as reglas_evaluadas
    from por_familia
    group by id_contrato
)

select
    id_contrato,
    puntaje,
    case
        when puntaje >= {{ var('puntaje_alta') }} then 'Alta'
        when puntaje >= {{ var('puntaje_media') }} then 'Media'
        when puntaje > 0 then 'Baja'
        else 'Sin alerta'
    end as prioridad,
    reglas_aplicables,
    reglas_evaluadas
from puntajes
