-- R03 · Un solo oferente. Cuántos proveedores se presentaron al proceso de cada contrato. Una fila
-- por contrato de una modalidad competitiva. La norma permite adjudicar con una sola oferta: es una
-- señal moderada.
select
    firmados.id_contrato,
    'R03' as regla,
    -- Cero no puede ser: hubo contrato (N19).
    cast(nullif(firmados.n_oferentes, 0) as double) as valor_observado,
    umbrales.umbral,
    valor_observado <= umbrales.umbral as activa,
    if(activa, 'Solo se presentó un proveedor, en un proceso abierto a competencia.', null)
        as explicacion
from {{ ref('int_contratos__firmados') }} as firmados
cross join {{ umbrales('R03') }} as umbrales
where firmados.grupo_modalidad = 'Competitiva'
