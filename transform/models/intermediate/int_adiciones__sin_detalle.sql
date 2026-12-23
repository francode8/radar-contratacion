-- Adiciones que todavía no traen su detalle en modificaciones: una fila por adición. Algo cambió en
-- el contrato y no se sabe qué. Una conclusión solo lo cierra, y no está aquí.
select
    adiciones.identificador,
    adiciones.id_contrato,
    adiciones.fecha_registro
from {{ ref('stg_secop__adiciones') }} as adiciones
where
    adiciones.tipo is distinct from 'Conclusion'
    and not exists (
        select 1
        from {{ ref('stg_secop__modificaciones') }} as modificaciones
        where
            modificaciones.identificador_modificacion = adiciones.identificador
            and modificaciones.id_contrato = adiciones.id_contrato
    )
