-- Cada fila se explica sola: o muestra un valor que sale de su numerador y su denominador, con
-- contratos suficientes, o trae una nota que dice por qué no. Devuelve las que no cumplen.
select
    entidad_key,
    anio,
    ambito,
    medida,
    valor,
    n_base,
    nota
from {{ ref('ind_entidad_anual') }}
where
    (valor is null) <> (coalesce(nota, 'IPC provisional') <> 'IPC provisional')
    or (valor is not null and indicador <> 'I01' and n_base < {{ var('minimo_para_indicador') }})
    or n_base > n_total
    or abs(valor - cast(numerador as double) / coalesce(denominador, 1)) > 0.000001
