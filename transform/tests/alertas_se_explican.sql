-- fct_alertas trae todas las alertas de los contratos con una empresa, una vez cada una, y cada una
-- se explica sola: qué se midió, desde cuánto se revisa y una frase. Devuelve las que faltan, las
-- que sobran o están repetidas y las que no se explican.
with esperadas as (
    select
        evaluacion.id_contrato,
        reglas.regla_key,
        evaluacion.valor_observado,
        evaluacion.umbral,
        evaluacion.explicacion
    from {{ ref('int_reglas__evaluacion') }} as evaluacion
    inner join {{ ref('dim_regla') }} as reglas
        on evaluacion.regla = reglas.regla and reglas.vigente
    inner join {{ ref('fct_contratos') }} as hechos
        on evaluacion.id_contrato = hechos.id_contrato
    inner join {{ ref('dim_proveedor') }} as proveedores
        on hechos.proveedor_key = proveedores.proveedor_key
    where evaluacion.activa and reglas.peso > 0 and not proveedores.protegido
),

alertas as (
    select
        id_contrato,
        regla_key,
        valor_observado,
        umbral,
        explicacion
    from {{ ref('fct_alertas') }}
),

faltan as (
    select * from esperadas
    except all
    select * from alertas
),

sobran as (
    select * from alertas
    except all
    select * from esperadas
)

select
    'Falta' as motivo,
    id_contrato,
    regla_key
from faltan
union all
select
    'Sobra o está repetida' as motivo,
    id_contrato,
    regla_key
from sobran
union all
select
    'No se explica' as motivo,
    id_contrato,
    regla_key
from alertas
where valor_observado is null or umbral is null or coalesce(trim(explicacion), '') = ''
