-- Contratos con valor cero o negativo. Solo avisa: la fuente los trae así, y dq_resultados los
-- cuenta (regla Q02).
{{ config(severity='warn') }}

select
    id_contrato,
    valor_del_contrato
from {{ ref('stg_secop__contratos') }}
where valor_del_contrato <= 0
