-- Los indicadores I01 a I08, I10 e I12 de cada entidad, en cada año y ámbito: una fila por medida.
-- Va en tres pasos: se agregan los contratos una sola vez, cada medida pasa a su fila y, al final,
-- una sola expresión decide si el valor se muestra o qué nota lo explica.
{% set minimo = var('minimo_para_indicador') %}
{% set sin_totales = "('Año sin restricción', 'Año incompleto', 'Por privacidad')" %}

{# Totales, o un total sobre otro. En orden: indicador, medida, unidad, numerador, denominador y
   cuántos contratos traen el dato. #}
{% set de_contratos = [
    ('I01', 'contratos', 'contratos', 'n', 'null', 'n'),
    ('I01', 'valor', 'pesos', 'valor', 'null', 'n'),
    ('I01', 'valor_constante', 'pesos', 'valor_constante', 'null', 'n'),
    ('I02', 'pct_contratos_directa', 'participación', 'n_directa', 'n', 'n'),
    ('I02', 'pct_valor_directa', 'participación', 'valor_directa', 'valor', 'n'),
    ('I03', 'pct_contratos_regimen_especial', 'participación', 'n_especial', 'n', 'n'),
    ('I03', 'pct_valor_regimen_especial', 'participación', 'valor_especial', 'valor', 'n'),
    ('I07', 'pct_contratos_con_adicion', 'participación', 'n_suben', 'n_inicial', 'n_inicial'),
    ('I07', 'razon_adiciones', 'razón', 'lo_que_sube', 'valor_inicial', 'n_inicial'),
    ('I07', 'razon_reducciones', 'razón', 'lo_que_baja', 'valor_inicial', 'n_inicial'),
    ('I08', 'pct_contratos_con_dias', 'participación', 'n_con_dias', 'n_plazo', 'n_plazo'),
    ('I08', 'razon_dias', 'razón', 'dias', 'plazo_inicial', 'n_plazo'),
    ('I10', 'pct_contratos_diciembre', 'participación', 'n_diciembre', 'n', 'n'),
    ('I10', 'pct_valor_diciembre', 'participación', 'valor_diciembre', 'valor', 'n'),
    ('I10', 'pct_contratos_vispera_garantias', 'participación', 'n_vispera', 'n', 'n'),
    ('I10', 'pct_valor_vispera_garantias', 'participación', 'valor_vispera', 'valor', 'n'),
] %}

{# Cómo se reparte el valor entre los proveedores. No traen numerador: el mayor proveedor de dos
   entidades no es la suma de los dos mayores. #}
{% set de_proveedores = [
    ('I05', 'pct_mayor_proveedor', 'participación', 'round(parte_del_mayor, 6)'),
    ('I05', 'pct_cinco_mayores', 'participación', 'round(parte_de_los_cinco, 6)'),
    ('I06', 'hhi', 'puntos', 'round(hhi, 2)'),
] %}

{# Los que quedaron en prioridad Alta, de los competitivos y de los directos: medida, y grupo de
   modalidad. Van aparte porque no los miran las mismas reglas. #}
{% set de_prioridad = [
    ('pct_competitivos_alta', 'Competitiva'),
    ('pct_directos_alta', 'Directa'),
] %}

{# Las de los procesos: medida, unidad y numerador. #}
{% set de_procesos = [
    ('oferentes_promedio', 'oferentes', 'oferentes'),
    ('pct_un_oferente', 'participación', 'n_con_uno'),
] %}

with foto as (
    -- Las firmas llegan con unos días de atraso: un año se da por completo cuando pasan diez.
    select year(max(fecha_extraccion) - interval 10 day) as anio_en_curso
    from {{ ref('fct_contratos') }}
),

precios as (
    select last_day(max(mes)) as ultimo_dia
    from {{ ref('ipc') }}
),

-- La que vale para todas las entidades. La de convenios solo es para las territoriales.
restricciones as (
    select
        year(fecha_inicio) as anio,
        min(fecha_inicio) as inicio
    from {{ ref('ley_garantias') }}
    where restriccion = 'Contratación directa'
    group by year(fecha_inicio)
),

contratos as (
    select
        ambitos.*,
        restricciones.inicio as inicio_restriccion,
        -- Los 30 días antes de la restricción, sin salir del año.
        coalesce(
            ambitos.fecha_firma between restricciones.inicio - 30 and restricciones.inicio - 1,
            false
        ) as es_vispera,
        ambitos.plazo_inicial_dias + ambitos.dias_adicionados is not null as con_plazo
    from {{ ref('int_contratos__ambito') }} as ambitos
    left join restricciones
        on ambitos.anio = restricciones.anio
),

casillas as (
    select
        entidad_key,
        anio,
        ambito,
        max(fecha_firma) as ultima_firma,
        min(inicio_restriccion) as inicio_restriccion,
        count(*) as n,
        sum(valor) as valor,
        sum(valor_constante) as valor_constante,
        count_if(grupo_modalidad = 'Directa') as n_directa,
        sum(if(grupo_modalidad = 'Directa', valor, 0)) as valor_directa,
        count_if(grupo_modalidad = 'Régimen especial') as n_especial,
        sum(if(grupo_modalidad = 'Régimen especial', valor, 0)) as valor_especial,
        count_if(mes = 12) as n_diciembre,
        sum(if(mes = 12, valor, 0)) as valor_diciembre,
        count_if(es_vispera) as n_vispera,
        sum(if(es_vispera, valor, 0)) as valor_vispera,
        -- Lo que sube y lo que baja van aparte: juntos, uno taparía al otro.
        count(valor_inicial) as n_inicial,
        coalesce(sum(valor_inicial), 0) as valor_inicial,
        -- count_if da nulo si no hay un solo dato, y ahí van cero.
        count(*) filter (valor_adicionado > 0) as n_suben,
        sum(if(valor_adicionado > 0, valor_adicionado, 0)) as lo_que_sube,
        sum(if(valor_adicionado < 0, -valor_adicionado, 0)) as lo_que_baja,
        count_if(con_plazo) as n_plazo,
        sum(if(con_plazo, plazo_inicial_dias, 0)) as plazo_inicial,
        count_if(con_plazo and dias_adicionados > 0) as n_con_dias,
        sum(if(con_plazo and dias_adicionados > 0, dias_adicionados, 0)) as dias
    from contratos
    group by entidad_key, anio, ambito
),

reparto as (
    select
        entidad_key,
        anio,
        ambito,
        sum(contratos) as n,
        sum(valor) as valor,
        max(participacion) as parte_del_mayor,
        sum(participacion) filter (where puesto <= 5) as parte_de_los_cinco,
        sum(power(participacion * 100, 2)) as hhi
    from {{ ref('int_proveedores__participacion') }}
    group by entidad_key, anio, ambito
),

-- Cuántos contratos de cada grupo hay en cada casilla, cuántos en prioridad Alta y, de unos y
-- otros, cuántos son con un proveedor protegido.
prioridades as (
    {% for medida, grupo in de_prioridad %}
        select
            entidad_key,
            anio,
            '{{ medida }}' as medida,
            count(*) as n_total,
            count(*) filter (grupo_modalidad = '{{ grupo }}') as n,
            count(*) filter (grupo_modalidad = '{{ grupo }}' and en_alta) as n_alta,
            count(*) filter (grupo_modalidad = '{{ grupo }}' and protegido) as n_protegidos,
            count(*) filter (grupo_modalidad = '{{ grupo }}' and protegido and en_alta)
                as n_protegidos_alta
        from contratos
        -- Solo aquí: la resta entre dos ámbitos dejaría ver grupos más pequeños.
        where ambito = 'Todos'
        group by entidad_key, anio
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
),

procesos as (
    select
        entidad_key,
        year(fecha_publicacion) as anio,
        count(*) as n,
        count(n_oferentes) as n_con_dato,
        coalesce(sum(n_oferentes), 0) as oferentes,
        count(*) filter (n_oferentes = 1) as n_con_uno
    from {{ ref('ind_proceso') }}
    where fecha_publicacion_key > 0
    group by entidad_key, year(fecha_publicacion)
),

medidas as (
    {% for indicador, medida, unidad, numerador, denominador, base in de_contratos %}
        select
            entidad_key,
            anio,
            ambito,
            '{{ indicador }}' as indicador,
            '{{ medida }}' as medida,
            '{{ unidad }}' as unidad,
            cast({{ numerador }} as decimal(18, 2)) as numerador,
            cast({{ denominador }} as decimal(18, 2)) as denominador,
            cast(null as double) as del_reparto,
            {{ base }} as n_base,
            n as n_total,
            false as dice_demasiado
        from casillas
        union all
    {% endfor %}
    {% for indicador, medida, unidad, del_reparto in de_proveedores %}
        select
            casillas.entidad_key,
            casillas.anio,
            casillas.ambito,
            '{{ indicador }}' as indicador,
            '{{ medida }}' as medida,
            '{{ unidad }}' as unidad,
            null as numerador,
            cast(coalesce(reparto.valor, 0) as decimal(18, 2)) as denominador,
            {{ del_reparto }} as del_reparto,
            coalesce(reparto.n, 0) as n_base,
            casillas.n as n_total,
            false as dice_demasiado
        from casillas
        left join reparto
            on
                casillas.entidad_key = reparto.entidad_key
                and casillas.anio = reparto.anio
                and casillas.ambito = reparto.ambito
        union all
    {% endfor %}
    {% for medida, unidad, numerador in de_procesos %}
        select
            entidad_key,
            anio,
            'Todos' as ambito,
            'I04' as indicador,
            '{{ medida }}' as medida,
            '{{ unidad }}' as unidad,
            cast({{ numerador }} as decimal(18, 2)) as numerador,
            cast(n_con_dato as decimal(18, 2)) as denominador,
            null as del_reparto,
            n_con_dato as n_base,
            n as n_total,
            false as dice_demasiado
        from procesos
        union all
    {% endfor %}
    select
        entidad_key,
        anio,
        'Todos' as ambito,
        'I12' as indicador,
        medida,
        'participación' as unidad,
        cast(n_alta as decimal(18, 2)) as numerador,
        cast(n as decimal(18, 2)) as denominador,
        null as del_reparto,
        n as n_base,
        n_total,
        -- Las Altas de las empresas se ven una por una, así que una resta dice cuántas son de los
        -- protegidos. Con uno a cuatro contratos suyos, o con más de la mitad en Alta, casi señala
        -- a alguien.
        n_protegidos between 1 and 4 or n_protegidos_alta * 2 > n_protegidos as dice_demasiado
    from prioridades
),

-- La primera razón que se cumpla. Solo la última acompaña a un valor.
explicadas as (
    select
        medidas.*,
        medidas.anio < foto.anio_en_curso as anio_completo,
        case
            when medidas.dice_demasiado then 'Por privacidad'
            when
                contains(medidas.medida, 'vispera') and casillas.inicio_restriccion is null
                then 'Año sin restricción'
            when
                medidas.indicador = 'I10' and medidas.anio >= foto.anio_en_curso
                then 'Año incompleto'
            when
                medidas.indicador <> 'I01' and medidas.n_base < {{ minimo }}
                then
                    'Menos de {{ minimo }} '
                    || if(medidas.indicador = 'I04', 'procesos', 'contratos')
            when medidas.denominador = 0 then 'El denominador es cero'
            when
                medidas.medida = 'valor_constante' and casillas.ultima_firma > precios.ultimo_dia
                then 'IPC provisional'
        end as nota
    from medidas
    cross join foto
    cross join precios
    left join casillas
        on
            medidas.entidad_key = casillas.entidad_key
            and medidas.anio = casillas.anio
            and medidas.ambito = casillas.ambito
)

select
    entidad_key,
    cast(anio as integer) as anio,
    cast(anio * 10000 + 101 as integer) as fecha_anio_key,
    anio_completo,
    ambito,
    indicador,
    medida,
    unidad,
    -- Un año que no se puede medir tampoco trae los totales. Al juntar años se suman todos, y con
    -- los contratos de un año sin restricción la víspera saldría mucho más baja. Una casilla tapada
    -- por privacidad tampoco: con ellos, cualquiera haría la división.
    if(nota in {{ sin_totales }}, null, numerador) as numerador,
    if(nota in {{ sin_totales }}, null, denominador) as denominador,
    case
        when nota <> 'IPC provisional' then null
        when indicador = 'I01' then cast(numerador as double)
        when indicador in ('I05', 'I06') then del_reparto
        else round(cast(numerador as double) / denominador, 6)
    end as valor,
    cast(n_base as integer) as n_base,
    cast(n_total as integer) as n_total,
    nota
from explicadas
