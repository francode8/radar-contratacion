-- R08 · Valor atípico. Qué tan lejos está el valor de cada contrato del de los parecidos: los de la
-- misma clase UNSPSC, el mismo tipo de contrato y el mismo tipo de proveedor. Una fila por contrato
-- firmado. La mediana y la MAD de cada grupo están fijas en el seed umbrales_valor: así un contrato
-- no gana ni pierde la alerta porque lleguen otros.
with medidos as (
    select
        firmados.id_contrato,
        umbrales.umbral,
        -- El logaritmo de cuántas veces vale la mediana. En pesos constantes, para comparar años.
        ln(cast(nullif(greatest(firmados.valor_contrato_constante, 0), 0) as double))
        - grupos.mediana_log as distancia,
        -- 0,6745 hace que, en una distribución normal, el z robusto valga lo mismo que el z común.
        round(0.6745 * distancia / grupos.mad_log, 4) as valor_observado
    from {{ ref('int_contratos__firmados') }} as firmados
    cross join {{ umbrales('R08') }} as umbrales
    -- Sin fila en el seed no hay contratos parecidos suficientes, o casi todos valen lo mismo.
    left join {{ ref('umbrales_valor') }} as grupos
        on
            firmados.clase = grupos.clase
            and firmados.tipo_de_contrato = grupos.tipo_de_contrato
            and firmados.es_persona = grupos.es_persona
)

select
    id_contrato,
    'R08' as regla,
    valor_observado,
    umbral,
    valor_observado > umbral as activa,
    if(
        activa,
        'Vale ' || {{ numero('exp(distancia)', 1) }}
        || ' veces la mediana de los contratos parecidos: la misma clase, el mismo tipo de '
        || 'contrato y el mismo tipo de proveedor.',
        null
    ) as explicacion
from medidos
