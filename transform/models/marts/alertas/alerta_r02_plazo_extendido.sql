-- R02 · Plazo muy extendido. Cuánto se corrió el fin de cada contrato, frente a lo que duraba al
-- firmarse. Una fila por contrato firmado. Hacen falta las dos cosas: una parte grande de su plazo
-- y varios días, porque diez más en un contrato de quince no dicen nada.
with medidos as (
    select
        firmados.id_contrato,
        firmados.plazo_inicial_dias,
        firmados.dias_adicionados,
        umbrales.umbral,
        umbrales.segundo_umbral,
        round(cast(firmados.dias_adicionados as double) / firmados.plazo_inicial_dias, 4)
            as valor_observado
    from {{ ref('int_contratos__firmados') }} as firmados
    cross join {{ umbrales('R02') }} as umbrales
)

select
    id_contrato,
    'R02' as regla,
    valor_observado,
    umbral,
    -- Sin el plazo inicial no se puede evaluar, aunque se sepa que se corrió pocos días.
    if(
        valor_observado is null,
        null,
        valor_observado >= umbral and dias_adicionados >= segundo_umbral
    ) as activa,
    if(
        activa,
        'Su plazo se alargó ' || {{ cuantos('dias_adicionados', 'día', 'días') }}
        || ', el ' || {{ numero('100 * valor_observado', 1) }}
        || ' % del que tenía al firmarse ('
        || {{ cuantos('plazo_inicial_dias', 'día', 'días') }}
        || '); se revisa desde el ' || {{ numero('100 * umbral') }}
        || ' % y ' || {{ cuantos('segundo_umbral', 'día', 'días') }} || '.',
        null
    ) as explicacion
from medidos
