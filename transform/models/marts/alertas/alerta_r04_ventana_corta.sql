-- R04 · Ventana de ofertas corta. Cuántos días hábiles hubo para presentar ofertas, frente al
-- mínimo general de la norma para esa modalidad (seed plazos_minimos). Una fila por contrato de una
-- modalidad competitiva. Se cuenta desde el día siguiente a la publicación y hasta el del cierre.
with portafolios as (
    -- Cada fase de un proceso es otra fila de la fuente, con su propia fecha: la ventana empieza en
    -- la primera.
    select
        id_del_portafolio,
        min(cast(fecha_de_publicacion as date)) as primera_publicacion
    from {{ ref('stg_secop__procesos') }}
    group by id_del_portafolio
),

ventanas as (
    select
        procesos.id_del_proceso,
        fuente.modalidad_de_contratacion as modalidad,
        least(procesos.fecha_publicacion, portafolios.primera_publicacion) as publicacion,
        procesos.fecha_cierre_ofertas as cierre
    from {{ ref('ind_proceso') }} as procesos
    inner join {{ ref('stg_secop__procesos') }} as fuente
        on procesos.id_del_proceso = fuente.id_del_proceso
    left join portafolios
        on fuente.id_del_portafolio = portafolios.id_del_portafolio
    -- Sin ventana si no dice cuándo cerró, o si cerró antes de publicarse (N20).
    where procesos.ventana_dias is not null
),

-- El mínimo que valía el día de la publicación.
minimos as (
    select
        ventanas.id_del_proceso,
        max_by(plazos.dias_habiles, plazos.desde) as dias_minimos
    from ventanas
    inner join {{ ref('plazos_minimos') }} as plazos
        on ventanas.modalidad = plazos.modalidad and ventanas.publicacion >= plazos.desde
    group by ventanas.id_del_proceso
),

habiles as (
    select
        ventanas.id_del_proceso,
        count(fechas.fecha) as dias_habiles
    from ventanas
    left join {{ ref('dim_fecha') }} as fechas
        on
            ventanas.publicacion < fechas.fecha
            and ventanas.cierre >= fechas.fecha
            and fechas.es_dia_habil
    group by ventanas.id_del_proceso
)

select
    firmados.id_contrato,
    'R04' as regla,
    cast(habiles.dias_habiles as double) as valor_observado,
    cast(minimos.dias_minimos as double) as umbral,
    valor_observado < umbral as activa,
    if(
        activa,
        'Según las fechas de SECOP II, entre la primera publicación y el cierre de ofertas hubo '
        || {{ cuantos('valor_observado', 'día hábil', 'días hábiles') }}
        || '; el mínimo general de esta modalidad es ' || {{ numero('umbral') }} || '.',
        null
    ) as explicacion
from {{ ref('int_contratos__firmados') }} as firmados
left join habiles
    on firmados.id_del_proceso = habiles.id_del_proceso
left join minimos
    on firmados.id_del_proceso = minimos.id_del_proceso
where firmados.grupo_modalidad = 'Competitiva'
