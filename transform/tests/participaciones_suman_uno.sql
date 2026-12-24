-- Las participaciones de los proveedores de una entidad, en un año y un ámbito, suman uno. Si todos
-- sus contratos valen cero, no hay participaciones. Devuelve las que no cuadran.
select
    entidad_key,
    anio,
    ambito,
    sum(participacion) as suma
from {{ ref('int_proveedores__participacion') }}
group by entidad_key, anio, ambito
having round(coalesce(sum(participacion), 0), 9) <> if(sum(valor) > 0, 1, 0)
