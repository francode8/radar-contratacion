-- R01 · Adición cercana al tope. La Ley 80 no deja que las adiciones pasen de la mitad del valor
-- inicial, medido en salarios mínimos: aquí cada aumento se mide con el del año en que se aprobó, y
-- el valor inicial, con el del año de la firma. Una fila por contrato al que le aplica: ni el
-- régimen especial ni la interventoría tienen ese tope.
with cambios as (
    select
        modificaciones.id_contrato,
        sum(modificaciones.cambio_valor) as neto,
        -- Solo los aumentos: que después baje no los borra.
        sum(
            if(modificaciones.cambio_valor < 0, 0, cast(modificaciones.cambio_valor as double))
            / salarios.valor
        ) as aumentos,
        -- Sin salario mínimo si se aprobó antes de 2015: esa fecha no puede ser.
        count(*) = count(modificaciones.cambio_valor)
        and count(*) = count(salarios.valor) as completos
    from {{ ref('fct_modificaciones') }} as modificaciones
    left join {{ ref('smmlv') }} as salarios
        on {{ anio_del_salario('modificaciones.fecha_aprobacion') }} = salarios.anio
    group by modificaciones.id_contrato
),

medidos as (
    select
        firmados.id_contrato,
        umbrales.umbral,
        -- A cuatro decimales: en coma flotante, un 40 % exacto puede quedar por debajo.
        round(
            coalesce(cambios.aumentos, 0)
            / (cast(firmados.valor_inicial_estimado as double) / firmados.smmlv),
            4
        ) as aumento,
        -- La fuente publica tarde el detalle de las modificaciones. Falta alguno si no se sabe
        -- cuánto cambió una o cuándo, o si el contrato hoy vale más de lo que explican todas.
        coalesce(cambios.completos, true)
        and firmados.valor_contrato - firmados.valor_inicial_estimado <= coalesce(cambios.neto, 0)
            as se_conocen_todos
    from {{ ref('int_contratos__firmados') }} as firmados
    cross join {{ umbrales('R01') }} as umbrales
    left join cambios
        on firmados.id_contrato = cambios.id_contrato
    where
        firmados.con_ley_80
        and firmados.tipo_de_contrato is distinct from 'Interventoría'
),

evaluados as (
    select
        id_contrato,
        umbral,
        -- Lo que se conoce es un mínimo: si ya alcanza, lo que falte no lo baja.
        if(isfinite(aumento) and (aumento >= umbral or se_conocen_todos), aumento, null)
            as valor_observado
    from medidos
)

select
    id_contrato,
    'R01' as regla,
    valor_observado,
    umbral,
    valor_observado >= umbral as activa,
    if(
        activa,
        'Sus aumentos de valor suman el ' || {{ numero('100 * valor_observado', 1) }}
        || ' % de lo que valía al firmarse, medidos en salarios mínimos; se revisa desde el '
        || {{ numero('100 * umbral') }}
        || ' %, porque el tope general de la Ley 80 es el 50 %.',
        null
    ) as explicacion
from evaluados
