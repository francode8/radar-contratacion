-- R07 · Proveedor recién registrado. Cuántos días llevaba el proveedor en SECOP II cuando firmó. Se
-- activa con pocos días y un valor alto. Una fila por contrato con una empresa cuyo nombre se
-- publica: una persona se registra cuando la van a contratar, y eso no dice nada.
with medidos as (
    select
        firmados.id_contrato,
        firmados.valor_al_firmarse,
        round(cast(firmados.valor_al_firmarse as double) / firmados.smmlv, 4) as salarios,
        umbrales.umbral,
        umbrales.segundo_umbral,
        -- Si firmó antes de registrarse (N21), la fecha del registro no sirve para esto.
        cast(
            if(
                firmados.dias_desde_registro >= 0 and firmados.valor_contrato > 0,
                firmados.dias_desde_registro,
                null
            ) as double
        ) as valor_observado
    from {{ ref('int_contratos__firmados') }} as firmados
    cross join {{ umbrales('R07') }} as umbrales
    where not firmados.protegido
)

select
    id_contrato,
    'R07' as regla,
    valor_observado,
    umbral,
    -- Sin los días no se puede evaluar, aunque el valor sea bajo.
    if(
        valor_observado is null,
        null,
        valor_observado < umbral and salarios > segundo_umbral
    ) as activa,
    if(
        activa,
        'El proveedor se registró en SECOP II '
        || {{ cuantos('valor_observado', 'día', 'días') }}
        || ' antes de firmar por ' || {{ millones('valor_al_firmarse') }}
        || '; se revisa con menos de ' || {{ cuantos('umbral', 'día', 'días') }}
        || ' y más de ' || {{ numero('segundo_umbral') }} || ' salarios mínimos.',
        null
    ) as explicacion
from medidos
