-- R06 · Procesos seguidos con el mismo proveedor. En cuántos procesos distintos firmó la entidad
-- con el mismo proveedor y la misma familia de productos en 30 días seguidos. Una fila por contrato
-- con la Ley 80, menos los de causales en las que no hay con quién competir y los servicios
-- contratados de forma directa, que se firman persona por persona.
with compras as (
    select
        id_contrato,
        entidad_key,
        proveedor_key,
        familia,
        fecha_firma,
        -- Varios contratos de un mismo proceso son una sola compra.
        coalesce(id_del_proceso, id_contrato) as proceso
    from {{ ref('int_contratos__firmados') }}
    where
        con_ley_80
        and not sin_mercado
        and not (grupo_modalidad = 'Directa' and es_prestacion_servicios)
),

-- Sin proveedor o sin familia no hay con qué juntarlos.
comparables as (
    select *
    from compras
    where proveedor_key <> '-1' and familia is not null
),

-- Cuántos procesos caben en los días que terminan en cada firma.
ventanas as (
    select
        ultimas.entidad_key,
        ultimas.proveedor_key,
        ultimas.familia,
        ultimas.fecha_firma as termina,
        count(distinct anteriores.proceso) as procesos
    from comparables as ultimas
    cross join {{ umbrales('R06') }} as umbrales
    inner join comparables as anteriores
        on
            ultimas.entidad_key = anteriores.entidad_key
            and ultimas.proveedor_key = anteriores.proveedor_key
            and ultimas.familia = anteriores.familia
            and date_diff('day', anteriores.fecha_firma, ultimas.fecha_firma)
            between 0 and umbrales.segundo_umbral - 1
    group by all
),

-- La ventana con más procesos entre las que incluyen a cada contrato: así también cuenta el
-- primero, que al firmarse estaba solo.
seguidos as (
    select
        comparables.id_contrato,
        max(ventanas.procesos) as procesos
    from comparables
    cross join {{ umbrales('R06') }} as umbrales
    inner join ventanas
        on
            comparables.entidad_key = ventanas.entidad_key
            and comparables.proveedor_key = ventanas.proveedor_key
            and comparables.familia = ventanas.familia
            and date_diff('day', comparables.fecha_firma, ventanas.termina)
            between 0 and umbrales.segundo_umbral - 1
    group by comparables.id_contrato
)

select
    compras.id_contrato,
    'R06' as regla,
    cast(seguidos.procesos as double) as valor_observado,
    umbrales.umbral,
    valor_observado >= umbrales.umbral as activa,
    if(
        activa,
        'Es parte de ' || {{ numero('valor_observado') }}
        || ' procesos de la misma entidad con el mismo proveedor y la misma familia de productos, '
        || 'firmados en ' || {{ numero('umbrales.segundo_umbral') }}
        || ' días; se revisa desde ' || {{ numero('umbrales.umbral') }} || '.',
        null
    ) as explicacion
from compras
cross join {{ umbrales('R06') }} as umbrales
left join seguidos
    on compras.id_contrato = seguidos.id_contrato
