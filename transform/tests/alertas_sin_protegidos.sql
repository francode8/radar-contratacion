-- Ninguna alerta señala a un proveedor protegido (ADR-005): su contrato lleva a su nombre en
-- SECOP II. Devuelve las que sí, y las que no se sabe de quién son.
select
    alertas.id_contrato,
    alertas.regla_key
from {{ ref('fct_alertas') }} as alertas
left join {{ ref('fct_contratos') }} as hechos
    on alertas.id_contrato = hechos.id_contrato
left join {{ ref('dim_proveedor') }} as proveedores
    on hechos.proveedor_key = proveedores.proveedor_key
where proveedores.protegido is distinct from false
