-- R09 · Pago adelantado alto. Qué parte del valor de cada contrato se paga por adelantado, sea un
-- anticipo o un pago anticipado: la fuente no los separa. Una fila por contrato con la Ley 80, que
-- les pone a los dos el mismo tope.
select
    firmados.id_contrato,
    'R09' as regla,
    round(
        cast(firmados.valor_de_pago_adelantado as double)
        / if(firmados.valor_contrato > 0, firmados.valor_contrato, null),
        4
    ) as valor_observado,
    umbrales.umbral,
    valor_observado >= umbrales.umbral as activa,
    if(
        activa,
        'El pago adelantado es el ' || {{ numero('100 * valor_observado', 1) }}
        || ' % de su valor; se revisa desde el ' || {{ numero('100 * umbrales.umbral') }}
        || ' %, porque el tope de la Ley 80 es el 50 %.',
        null
    ) as explicacion
from {{ ref('int_contratos__firmados') }} as firmados
cross join {{ umbrales('R09') }} as umbrales
where firmados.con_ley_80
