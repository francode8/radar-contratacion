-- R10 · Firma en día no hábil. Una fila por contrato firmado. Se mide, pero no suma puntaje ni sale
-- como alerta: los contratos firmados esos días no tienen más alertas de otro tipo que los demás.
select
    firmados.id_contrato,
    'R10' as regla,
    cast(not firmados.es_dia_habil as double) as valor_observado,
    umbrales.umbral,
    not firmados.es_dia_habil as activa,
    if(
        activa,
        'Se firmó un ' || firmados.nombre_dia || if(firmados.es_festivo, ' festivo', '')
        || ', que no es día hábil.',
        null
    ) as explicacion
from {{ ref('int_contratos__firmados') }} as firmados
cross join {{ umbrales('R10') }} as umbrales
