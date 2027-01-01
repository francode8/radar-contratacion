-- El grano: una fila por entidad, año, ámbito y medida. Devuelve las que se repiten.
select
    entidad_key,
    anio,
    ambito,
    medida,
    count(*) as filas
from {{ ref('ind_entidad_anual') }}
group by entidad_key, anio, ambito, medida
having count(*) > 1
