-- R05 · Contratación directa de alto valor. Por cuántos salarios mínimos se firmó cada contrato
-- directo. Una fila por contrato directo, menos los de las causales en las que no hay con quién
-- competir (seed mapa_causales): un convenio con otra entidad, el arriendo de un inmueble o un
-- préstamo.
select
    firmados.id_contrato,
    'R05' as regla,
    -- Lo que valía al firmarse: si después creció, eso ya lo mira R01.
    round(
        if(
            firmados.valor_contrato > 0,
            cast(firmados.valor_al_firmarse as double) / firmados.smmlv,
            null
        ),
        4
    ) as valor_observado,
    umbrales.umbral,
    valor_observado > umbrales.umbral as activa,
    if(
        activa,
        'Se firmó por contratación directa, por ' || {{ millones('firmados.valor_al_firmarse') }}
        || '; se revisa por encima de ' || {{ numero('umbrales.umbral') }}
        || ' salarios mínimos, la menor cuantía más alta que permite la ley.',
        null
    ) as explicacion
from {{ ref('int_contratos__firmados') }} as firmados
cross join {{ umbrales('R05') }} as umbrales
where
    firmados.grupo_modalidad = 'Directa'
    and not firmados.sin_mercado
