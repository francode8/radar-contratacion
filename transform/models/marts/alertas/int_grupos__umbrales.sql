-- Cuánto suelen valer hoy los contratos parecidos: una fila por clase UNSPSC, tipo de contrato y
-- tipo de proveedor, si el grupo alcanza para la regla R08. La regla no lee de aquí: compara con el
-- seed umbrales_valor, que `make umbrales` copia de esta tabla y que queda fijo hasta la próxima
-- copia.
with valores as (
    select
        clase,
        tipo_de_contrato,
        es_persona,
        -- En pesos constantes, para juntar años. En logaritmos, porque unos pocos contratos valen
        -- cientos de veces más que los demás.
        ln(cast(valor_contrato_constante as double)) as logaritmo
    from {{ ref('int_contratos__firmados') }}
    where
        valor_contrato_constante > 0
        and clase is not null
        and tipo_de_contrato is not null
),

grupos as (
    select
        clase,
        tipo_de_contrato,
        es_persona,
        round(median(logaritmo), 6) as mediana_log,
        -- La mediana de las distancias a la mediana.
        round(mad(logaritmo), 6) as mad_log,
        cast(count(*) as integer) as contratos
    from valores
    group by clase, tipo_de_contrato, es_persona
)

select
    grupos.*,
    (select max(hechos.fecha_extraccion) from {{ ref('int_contratos__hechos') }} as hechos) as foto,
    cast('{{ var("ipc_base") }}' as date) as ipc_base
from grupos
cross join {{ umbrales('R08') }} as umbrales
where
    grupos.contratos >= umbrales.segundo_umbral
    -- Con MAD cero, más de la mitad vale lo mismo, y cualquier diferencia parecería enorme.
    and grupos.mad_log > 0
