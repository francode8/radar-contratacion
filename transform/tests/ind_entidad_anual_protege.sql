-- I12 desde fct_contratos, como lo haría quien solo tiene lo que se publica: cuántos contratos hay
-- de cada grupo, cuántos se ven en prioridad Alta y cuántos dicen «Solo en cifras». La resta entre
-- el numerador y las Altas que se ven son las de proveedores protegidos. Devuelve las casillas que
-- no cuadran, las que dicen demasiado de ellos y las que se tapan sin que haga falta.
with casillas as (
    select
        hechos.entidad_key,
        year(hechos.fecha_firma) as anio,
        if(modalidades.grupo_modalidad = 'Directa', 'pct_directos_alta', 'pct_competitivos_alta')
            as medida,
        count(*) as contratos,
        count(*) filter (hechos.prioridad = 'Alta') as altas_que_se_ven,
        count(*) filter (hechos.prioridad = 'Solo en cifras') as protegidos,
        count(*) filter (hechos.prioridad = 'Solo en cifras' and prioridades.prioridad = 'Alta')
            as altas_protegidas
    from {{ ref('fct_contratos') }} as hechos
    inner join {{ ref('dim_modalidad') }} as modalidades
        on hechos.modalidad_key = modalidades.modalidad_key
    left join {{ ref('int_contratos__prioridad') }} as prioridades
        on hechos.id_contrato = prioridades.id_contrato
    where
        hechos.fecha_firma_key > 0
        and modalidades.grupo_modalidad in ('Competitiva', 'Directa')
    group by all
),

publicadas as (
    select
        publicadas.entidad_key,
        publicadas.anio,
        publicadas.medida,
        publicadas.numerador,
        publicadas.n_base,
        coalesce(publicadas.nota = 'Por privacidad', false) as se_tapa,
        coalesce(casillas.contratos, 0) as contratos,
        coalesce(casillas.protegidos, 0) as protegidos,
        coalesce(casillas.altas_protegidas, 0) as altas_protegidas,
        coalesce(casillas.altas_que_se_ven, 0) as altas_que_se_ven
    from {{ ref('ind_entidad_anual') }} as publicadas
    left join casillas
        on
            publicadas.entidad_key = casillas.entidad_key
            and publicadas.anio = casillas.anio
            and publicadas.medida = casillas.medida
    where publicadas.indicador = 'I12'
)

select *
from publicadas
where
    n_base <> contratos
    or se_tapa <> (protegidos between 1 and 4 or altas_protegidas > protegidos - altas_protegidas)
    or (not se_tapa and numerador is distinct from altas_que_se_ven + altas_protegidas)
