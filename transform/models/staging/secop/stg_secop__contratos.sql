-- Contratos de la extracción más reciente, con sus tipos (la fuente es de solo texto).
-- try_cast deja nulo lo que no convierte, y nullif deja nulo lo vacío: las pruebas not_null
-- del .yml detienen el build en cualquiera de los dos casos. La excepción es fecha_de_firma:
-- la fuente trae contratos sin ella y se conservan; solo detiene el build si viene escrita y no
-- convierte (tests/stg_secop__contratos_fecha_de_firma_convierte.sql).
with fuente as (
    select * from {{ source('secop', 'contratos') }}
),

contratos as (
    select
        nullif(trim(id_contrato), '') as id_contrato,
        try_cast(trim(fecha_de_firma) as timestamp) as fecha_de_firma,
        nullif(trim(departamento), '') as departamento,
        nullif(trim(modalidad_de_contratacion), '') as modalidad_de_contratacion,
        try_cast(trim(valor_del_contrato) as decimal(18, 2)) as valor_del_contrato,
        -- Viene del nombre de la carpeta (fecha_extraccion=AAAA-MM-DD).
        cast(fecha_extraccion as date) as fecha_extraccion
    from fuente
),

ultima_extraccion as (
    select max(fecha_extraccion) as fecha_extraccion
    from contratos
)

select
    contratos.id_contrato,
    contratos.fecha_de_firma,
    contratos.departamento,
    contratos.modalidad_de_contratacion,
    contratos.valor_del_contrato,
    contratos.fecha_extraccion
from contratos
inner join ultima_extraccion
    on contratos.fecha_extraccion = ultima_extraccion.fecha_extraccion
