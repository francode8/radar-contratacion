-- Cuánto valía y cuánto duraba cada contrato al firmarse: una fila por contrato. La fuente solo
-- trae el valor y el fin actuales, así que se estiman; el método dice cómo, y lo que no se puede
-- estimar queda nulo.
with contratos as (
    select
        id_contrato,
        id_del_portafolio,
        valor_del_contrato,
        cast(fecha_de_inicio_del_contrato as date) as inicio,
        cast(fecha_de_fin_del_contrato as date) as fin,
        dias_adicionados is distinct from 0 as con_dias_en_la_fuente
    from {{ ref('stg_secop__contratos') }}
),

-- La primera versión dice cómo quedó el contrato después de su primer cambio.
primeras as (
    select
        id_contrato,
        count(*) over (partition by id_contrato) as cuantas,
        valor_version,
        -- Suspender, reactivar o concluir un contrato casi nunca cambia su valor.
        tipo in ('Suspensión', 'Reactivación', 'Conclusion') as conserva_el_valor,
        trae_otro_cambio,
        fecha_inicio,
        -- El fin ya trae los días de ese cambio: se le restan. Solo una modificación general mueve
        -- el fin; las demás a veces traen días, y no lo cambian.
        fecha_fin - if(tipo = 'Modificacion General', dias_extendidos, 0) as fecha_fin
    from {{ ref('int_modificaciones__publicadas') }}
    qualify orden = 1
),

-- Portafolios con algún contrato del que no se sabe de qué proceso salió.
portafolios_ambiguos as (
    select contratos.id_del_portafolio
    from {{ ref('int_contratos__proceso') }} as cruces
    inner join contratos
        on cruces.id_contrato = contratos.id_contrato
    where cruces.cruce = 'ambiguo'
),

-- El precio de un proceso es el de su contrato solo si no puede ser de otro: ni lo comparten, ni el
-- proceso dice que es de otro, ni hay uno sin resolver en su portafolio.
precios as (
    select
        min(cruces.id_contrato) as id_contrato,
        min(procesos.valor_total_adjudicacion) as adjudicado,
        min(procesos.precio_base) as precio_base
    from {{ ref('int_contratos__proceso') }} as cruces
    inner join {{ ref('stg_secop__procesos') }} as procesos
        on cruces.id_del_proceso = procesos.id_del_proceso
    where
        procesos.id_del_portafolio not in (
            select portafolios_ambiguos.id_del_portafolio from portafolios_ambiguos
        )
    group by cruces.id_del_proceso
    having
        count(*) = 1
        and coalesce(min(procesos.id_contrato) = min(cruces.id_contrato), true)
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
        primeras.trae_otro_cambio,
        primeras.fecha_inicio as inicio_version,
        primeras.fecha_fin as fin_version,
        -- Con dos cifras de sobra, para poder multiplicarlos por diez.
        cast(nullif(precios.adjudicado, 0) as decimal(20, 2)) as adjudicado,
        cast(nullif(precios.precio_base, 0) as decimal(20, 2)) as precio_base,
        -- Lo que valía después del primer cambio o, si no se sabe, lo que vale hoy.
        cast(
            coalesce(nullif(primeras.valor_version, 0), contratos.valor_del_contrato)
            as decimal(20, 2)
        ) as valor_conocido,
        primeras.cuantas is null
        and not contratos.con_dias_en_la_fuente
        and contratos.id_contrato not in (
            select pendientes.id_contrato from {{ ref('int_adiciones__sin_detalle') }} as pendientes
        ) as sin_cambios
    from contratos
    left join primeras
        on contratos.id_contrato = primeras.id_contrato
    left join precios
        on contratos.id_contrato = precios.id_contrato
),

-- Un precio a diez veces o más de lo que valía, por encima o por debajo, no es creíble.
revisados as (
    select
        *,
        -- Una versión que vale cero solo se cree si el contrato también vale cero hoy.
        coalesce(
            conserva_el_valor
            and not trae_otro_cambio
            and (valor_version > 0 or valor_version = valor_del_contrato),
            false
        ) as sirve_la_version,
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
            when not trae_otro_cambio then fin_version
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
    -- Si con esos días terminaba antes de empezar, no son creíbles.
    cast(if(plazo <= 0 and dias_adicionados <> 0, null, dias_adicionados) as integer)
        as dias_adicionados,
    cast(n_modificaciones as integer) as n_modificaciones
from estimados
