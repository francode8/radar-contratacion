-- Una entidad tiene un solo nombre, departamento, ciudad, orden, sector y rama, y un código es de
-- un solo NIT. Si algo cambia, dim_entidad deja el dato más reciente y esto avisa: puede ser un
-- cambio real o un error. Devuelve las entidades con más de un valor; que falte un dato no cuenta.
{{ config(severity='warn') }}

select codigo_entidad
from {{ ref('stg_secop__contratos') }}
where codigo_entidad is not null
group by codigo_entidad
having
    greatest(
        count(distinct nit_entidad),
        count(distinct nombre_entidad),
        count(distinct departamento),
        count(distinct ciudad),
        count(distinct orden),
        count(distinct sector),
        count(distinct rama)
    ) > 1
