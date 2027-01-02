-- Cada contrato firmado, una vez por ámbito al que pertenece. Los cuatro ámbitos salen de dos
-- preguntas: si cuentan los de prestación de servicios y si cuentan los de valor extremo. Los
-- indicadores se calculan después una sola vez, con la misma fórmula para todos. Un valor negativo
-- es un error de la fuente (Q02): cuenta como contrato y suma cero.
with ambitos (ambito, con_servicios, con_extremos) as (
    values
        ('Todos', true, true),
        ('Sin prestación de servicios', false, true),
        ('Sin extremos', true, false),
        ('Sin prestación de servicios ni extremos', false, false)
)

select
    hechos.id_contrato,
    ambitos.ambito,
    hechos.entidad_key,
    fechas.anio,
    fechas.mes,
    hechos.fecha_firma,
    hechos.proveedor_key,
    proveedores.protegido,
    modalidades.grupo_modalidad,
    if(hechos.valor_contrato < 0, 0, hechos.valor_contrato) as valor,
    if(hechos.valor_contrato_constante < 0, 0, hechos.valor_contrato_constante) as valor_constante,
    if(hechos.valor_inicial_estimado < 0, 0, hechos.valor_inicial_estimado) as valor_inicial,
    valor - valor_inicial as valor_adicionado,
    hechos.plazo_inicial_dias,
    hechos.dias_adicionados,
    -- La de int_contratos__prioridad: la de fct_contratos no dice la de un proveedor protegido.
    prioridades.prioridad = 'Alta' as en_alta
from {{ ref('fct_contratos') }} as hechos
-- Las claves negativas de dim_fecha son «Sin información» y «Fuera del calendario»: no tienen año.
inner join {{ ref('dim_fecha') }} as fechas
    on hechos.fecha_firma_key = fechas.fecha_key and fechas.fecha_key > 0
inner join {{ ref('dim_modalidad') }} as modalidades
    on hechos.modalidad_key = modalidades.modalidad_key
left join {{ ref('dim_proveedor') }} as proveedores
    on hechos.proveedor_key = proveedores.proveedor_key
left join {{ ref('int_contratos__prioridad') }} as prioridades
    on hechos.id_contrato = prioridades.id_contrato
inner join ambitos
    on
        (ambitos.con_servicios or not hechos.es_prestacion_servicios)
        and (ambitos.con_extremos or not hechos.valor_extremo)
