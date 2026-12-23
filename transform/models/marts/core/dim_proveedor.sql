-- Proveedores: una fila por documento o, sin uno válido, por código. Quien está protegido aparece
-- con su tipo y diez caracteres de su clave, nunca con su nombre (ADR-005).
with contratos as (
    select
        proveedores.proveedor_key,
        proveedores.tipo_proveedor,
        proveedores.protegido,
        if(proveedores.protegido, null, proveedores.nombre) as nombre,
        contratos.fecha_de_firma,
        contratos.id_contrato
    from {{ ref('int_contratos__proveedor') }} as proveedores
    inner join {{ ref('stg_secop__contratos') }} as contratos
        on proveedores.id_contrato = contratos.id_contrato
    where proveedores.proveedor_key <> '-1'
),

-- El nombre es el del contrato firmado más reciente que lo traiga.
proveedores as (
    select
        proveedor_key,
        tipo_proveedor,
        protegido,
        nombre
    from contratos
    qualify
        row_number() over (
            partition by proveedor_key
            order by nombre is null, fecha_de_firma desc nulls last, id_contrato desc
        ) = 1
)

select
    proveedor_key,
    coalesce(nombre, tipo_proveedor || ' · ' || upper(left(proveedor_key, 10)))
        as proveedor_nombre_publico,
    tipo_proveedor,
    protegido
from proveedores
union all
select
    '-1' as proveedor_key,
    'Sin información' as proveedor_nombre_publico,
    'Sin información' as tipo_proveedor,
    true as protegido
