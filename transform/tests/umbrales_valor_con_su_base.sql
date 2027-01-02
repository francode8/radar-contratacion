-- Los umbrales de R08 están en pesos constantes de un mes. Si cambia la variable ipc_base, los
-- valores de hoy quedan en otros pesos y no se pueden comparar: hay que correr `make umbrales`.
-- Devuelve los grupos que quedaron con otra base.
select
    clase,
    tipo_de_contrato,
    es_persona,
    ipc_base
from {{ ref('umbrales_valor') }}
where ipc_base <> date '{{ var("ipc_base") }}'
