-- Reglas de calidad Q01 a Q06 (diseño técnico §9): una fila por contrato y una columna por regla,
-- verdadera si el contrato tiene ese problema. Marcar no es borrar ni acusar: cada indicador
-- decide después si usa el contrato, y dq_resultados los cuenta.
with contratos as (
    select *
    from {{ ref('stg_secop__contratos') }}
),

extremos as (
    select quantile_cont(valor_del_contrato, 0.999) as percentil_999
    from contratos
)

select
    contratos.id_contrato,

    -- Q01: termina antes de empezar.
    coalesce(contratos.fecha_de_fin_del_contrato < contratos.fecha_de_inicio_del_contrato, false)
        as q01,

    -- Q02: valor cero o negativo.
    contratos.valor_del_contrato <= 0 as q02,

    -- Q03: sin firma en un estado al que solo se llega firmado.
    contratos.fecha_de_firma is null
    and coalesce(
        lower(contratos.estado_contrato) in (
            'en ejecución', 'modificado', 'cerrado', 'terminado', 'cedido', 'suspendido'
        ),
        false
    ) as q03,

    -- Q04: sin departamento o sin modalidad.
    contratos.departamento is null or contratos.modalidad_de_contratacion is null as q04,

    -- Q05: valor extremo, por un monto fijo o por estar entre el 0,1 % más alto.
    contratos.valor_del_contrato >= 100000000000
    or contratos.valor_del_contrato > extremos.percentil_999 as q05,

    -- Q06: el proveedor no trae un documento que lo parezca (macro documento).
    contratos.documento_proveedor is null as q06
from contratos
cross join extremos
