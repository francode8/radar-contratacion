-- Grano: una fila por mes de firma × departamento × modalidad (ver _marts__models.yml).
-- Un contrato sin fecha de firma no tiene mes: se queda en el staging.
-- Los tipos son los del contrato de exportación (radar.export.parquet): en DuckDB, sum de un
-- decimal(18, 2) da decimal(38, 2) y date_trunc da timestamp, así que se castean.
with contratos as (
    select
        cast(date_trunc('month', fecha_de_firma) as date) as mes,
        departamento,
        modalidad_de_contratacion,
        valor_del_contrato,
        fecha_extraccion
    from {{ ref('stg_secop__contratos') }}
    where fecha_de_firma is not null
)

select
    mes,
    departamento,
    modalidad_de_contratacion,
    count(*) as contratos,
    cast(sum(valor_del_contrato) as decimal(18, 2)) as valor_contratos,
    fecha_extraccion
from contratos
group by mes, departamento, modalidad_de_contratacion, fecha_extraccion
