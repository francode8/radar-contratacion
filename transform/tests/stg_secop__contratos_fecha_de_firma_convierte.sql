-- Un contrato sin fecha de firma es un caso conocido: queda en el staging y fuera del mart. Una
-- fecha escrita que no convierte es otra cosa: el contrato saldría del mart sin que nadie lo note.
-- Devuelve los contratos de la última extracción en ese segundo caso.
select
    staging.id_contrato,
    fuente.fecha_de_firma as fecha_escrita
from {{ source('secop', 'contratos') }} as fuente
inner join {{ ref('stg_secop__contratos') }} as staging
    on
        trim(fuente.id_contrato) = staging.id_contrato
        and cast(fuente.fecha_extraccion as date) = staging.fecha_extraccion
where
    staging.fecha_de_firma is null
    and trim(fuente.fecha_de_firma) != ''
