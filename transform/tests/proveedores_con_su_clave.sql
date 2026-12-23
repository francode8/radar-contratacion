-- Cada proveedor que se conoce tiene su clave. Vale -1 solo si no trae ni documento ni código: si
-- dbt corre con otro perfil, que no ponga la sal, todos quedarían ahí. Devuelve los contratos que
-- no cumplen.
select contratos.id_contrato
from {{ ref('stg_secop__contratos') }} as contratos
left join {{ ref('int_contratos__proveedor') }} as proveedores
    on contratos.id_contrato = proveedores.id_contrato
where
    case
        when coalesce(contratos.documento_proveedor, contratos.codigo_proveedor) is null
            then proveedores.proveedor_key is distinct from '-1'
        else not coalesce(regexp_full_match(proveedores.proveedor_key, '[0-9a-f]{32}'), false)
    end
