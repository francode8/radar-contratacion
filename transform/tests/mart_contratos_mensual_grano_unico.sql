-- El grano del mart: una fila por mes × departamento × modalidad. Devuelve las que se repiten.
select
    mes,
    departamento,
    modalidad_de_contratacion,
    count(*) as filas
from {{ ref('mart_contratos_mensual') }}
group by mes, departamento, modalidad_de_contratacion
having count(*) > 1
