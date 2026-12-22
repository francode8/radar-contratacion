-- Cuánto valía y cuánto duraba cada contrato al firmarse: una fila por contrato. La fuente solo
-- trae el valor y el fin actuales, así que se estiman; el método dice cómo, y lo que no se puede
-- estimar queda nulo.
with contratos as (
    select
        id_contrato,
        valor_del_contrato,
        cast(fecha_de_inicio_del_contrato as date) as inicio,
        cast(fecha_de_fin_del_contrato as date) as fin,
        coalesce(dias_adicionados, 0) > 0 as con_dias_en_la_fuente
    from {{ ref('stg_secop__contratos') }}
),

versiones as (
    select
        id_contrato,
        count(*) as cuantas,
        -- La primera versión ya trae su propia prórroga: se le resta para llegar al fin inicial.
        min(fecha_inicio) filter (orden = 1) as primer_inicio,
        min(fecha_fin - dias_extendidos) filter (orden = 1) as primer_fin
    from {{ ref('int_modificaciones__publicadas') }}
    group by id_contrato
),

-- Adiciones que todavía no traen su detalle: algo cambió y no se sabe qué. Una conclusión solo
-- cierra el contrato.
pendientes as (
    select distinct adiciones.id_contrato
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
),

-- El precio de un proceso es el de su contrato solo si no hay otro.
precios as (
    select
        min(cruces.id_contrato) as id_contrato,
        min(procesos.valor_total_adjudicacion) as adjudicado,
        min(procesos.precio_base) as precio_base
    from {{ ref('int_contratos__proceso') }} as cruces
    inner join {{ ref('stg_secop__procesos') }} as procesos
        on cruces.id_del_proceso = procesos.id_del_proceso
    group by cruces.id_del_proceso
    having count(*) = 1
),

metodos as (
    select
        contratos.id_contrato,
        contratos.valor_del_contrato,
        contratos.fin,
        coalesce(versiones.cuantas, 0) as n_modificaciones,
        precios.adjudicado,
        precios.precio_base,
        versiones.cuantas is null
        and pendientes.id_contrato is null
        and not contratos.con_dias_en_la_fuente as sin_cambios,
        if(versiones.cuantas is null, contratos.inicio, versiones.primer_inicio) as inicio_inicial,
        versiones.primer_fin
    from contratos
    left join versiones
        on contratos.id_contrato = versiones.id_contrato
    left join pendientes
        on contratos.id_contrato = pendientes.id_contrato
    left join precios
        on contratos.id_contrato = precios.id_contrato
),

estimados as (
    select
        id_contrato,
        valor_del_contrato,
        fin,
        n_modificaciones,
        case
            when sin_cambios then 'sin cambios'
            when adjudicado > 0 then 'adjudicado'
            when precio_base > 0 then 'precio base'
        end as metodo_valor_inicial,
        case
            when sin_cambios then valor_del_contrato
            when adjudicado > 0 then adjudicado
            when precio_base > 0 then precio_base
        end as valor_inicial_estimado,
        if(sin_cambios, fin, primer_fin) as fin_inicial,
        date_diff('day', inicio_inicial, if(sin_cambios, fin, primer_fin)) as plazo
    from metodos
)

select
    id_contrato,
    valor_inicial_estimado,
    metodo_valor_inicial,
    cast(valor_del_contrato - valor_inicial_estimado as decimal(18, 2)) as valor_adicionado,
    cast(if(plazo > 0, plazo, null) as integer) as plazo_inicial_dias,
    case
        when plazo > 0 and n_modificaciones > 0 then 'primera versión'
        when plazo > 0 then 'sin cambios'
    end as metodo_plazo_inicial,
    cast(date_diff('day', fin_inicial, fin) as integer) as dias_adicionados,
    cast(n_modificaciones as integer) as n_modificaciones
from estimados
