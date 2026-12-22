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

-- La primera versión dice cómo quedó el contrato después de su primer cambio.
primeras as (
    select
        id_contrato,
        count(*) over (partition by id_contrato) as cuantas,
        valor_version,
        -- Suspender, reactivar o concluir un contrato no cambia su valor.
        tipo in ('Suspensión', 'Reactivación', 'Conclusion') as conserva_el_valor,
        fecha_de_aprobacion,
        fecha_inicio,
        -- El fin ya trae los días de ese cambio: se le restan. Solo una modificación general mueve
        -- el fin; las demás a veces traen días, y no lo cambian.
        fecha_fin - if(tipo = 'Modificacion General', dias_extendidos, 0) as fecha_fin
    from {{ ref('int_modificaciones__publicadas') }}
    qualify orden = 1
),

-- Adiciones que todavía no traen su detalle: algo cambió y no se sabe qué. Una conclusión solo
-- cierra el contrato.
pendientes as (
    select
        adiciones.id_contrato,
        min(adiciones.fecha_registro) as desde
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
    group by adiciones.id_contrato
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

juntos as (
    select
        contratos.id_contrato,
        contratos.valor_del_contrato,
        contratos.inicio,
        contratos.fin,
        coalesce(primeras.cuantas, 0) as n_modificaciones,
        primeras.valor_version,
        primeras.conserva_el_valor,
        -- Si una de esas adiciones es anterior, la primera versión ya trae ese otro cambio.
        coalesce(pendientes.desde < primeras.fecha_de_aprobacion, false) as hubo_otro_antes,
        primeras.fecha_inicio as inicio_version,
        primeras.fecha_fin as fin_version,
        -- Con dos cifras de sobra, para poder multiplicarlos por diez.
        cast(nullif(precios.adjudicado, 0) as decimal(20, 2)) as adjudicado,
        cast(nullif(precios.precio_base, 0) as decimal(20, 2)) as precio_base,
        -- Lo que valía después del primer cambio o, si no hay versiones, lo que vale hoy.
        cast(
            coalesce(primeras.valor_version, contratos.valor_del_contrato) as decimal(20, 2)
        ) as valor_conocido,
        primeras.cuantas is null
        and pendientes.id_contrato is null
        and not contratos.con_dias_en_la_fuente as sin_cambios
    from contratos
    left join primeras
        on contratos.id_contrato = primeras.id_contrato
    left join pendientes
        on contratos.id_contrato = pendientes.id_contrato
    left join precios
        on contratos.id_contrato = precios.id_contrato
),

-- Un precio a diez veces o más de lo que valía, por encima o por debajo, no es creíble.
revisados as (
    select
        *,
        coalesce(conserva_el_valor and valor_version is not null, false) and not hubo_otro_antes
            as sirve_la_version,
        adjudicado < 10 * valor_conocido and 10 * adjudicado > valor_conocido
            as sirve_el_adjudicado,
        precio_base < 10 * valor_conocido and 10 * precio_base > valor_conocido
            as sirve_el_precio_base
    from juntos
),

metodos as (
    select
        *,
        case
            when sin_cambios then 'sin cambios'
            when sirve_la_version then 'primera versión'
            when sirve_el_adjudicado then 'adjudicado'
            when sirve_el_precio_base then 'precio base'
        end as metodo_valor_inicial,
        -- Solo si hacía falta un precio, y el primero que trae el proceso no sirve.
        not sin_cambios
        and not sirve_la_version
        and not coalesce(sirve_el_adjudicado, sirve_el_precio_base, true) as precio_no_creible,
        if(n_modificaciones = 0, inicio, inicio_version) as inicio_inicial,
        case
            when sin_cambios then fin
            when not hubo_otro_antes then fin_version
        end as fin_inicial
    from revisados
),

estimados as (
    select
        id_contrato,
        valor_del_contrato,
        metodo_valor_inicial,
        cast(
            case metodo_valor_inicial
                when 'sin cambios' then valor_del_contrato
                when 'primera versión' then valor_version
                when 'adjudicado' then adjudicado
                when 'precio base' then precio_base
            end as decimal(18, 2)
        ) as valor_inicial_estimado,
        precio_no_creible,
        n_modificaciones,
        date_diff('day', inicio_inicial, fin_inicial) as plazo,
        date_diff('day', fin_inicial, fin) as dias_adicionados
    from metodos
)

select
    id_contrato,
    valor_inicial_estimado,
    metodo_valor_inicial,
    precio_no_creible,
    cast(valor_del_contrato - valor_inicial_estimado as decimal(18, 2)) as valor_adicionado,
    cast(if(plazo > 0, plazo, null) as integer) as plazo_inicial_dias,
    case
        when plazo > 0 and n_modificaciones > 0 then 'primera versión'
        when plazo > 0 then 'sin cambios'
    end as metodo_plazo_inicial,
    cast(dias_adicionados as integer) as dias_adicionados,
    cast(n_modificaciones as integer) as n_modificaciones
from estimados
