-- Los contratos firmados, cada uno con lo que miran las reglas de alerta: una fila por contrato.
-- Lo que falta queda nulo, y la regla que lo necesite dirá que no se puede evaluar.
with ultimo_salario as (
    select max(anio) as anio
    from {{ ref('smmlv') }}
)

select
    hechos.id_contrato,
    hechos.entidad_key,
    hechos.proveedor_key,
    proveedores.protegido,
    proveedores.tipo_proveedor = 'Persona natural' as es_persona,

    -- Cómo se contrató
    modalidades.grupo_modalidad,
    -- El régimen especial y las ventas se rigen por otras normas.
    modalidades.grupo_modalidad in ('Competitiva', 'Directa') as con_ley_80,
    -- Una causal que falta o que el mapa no conoce cuenta como si tuviera mercado.
    coalesce(causales.sin_mercado, false) as sin_mercado,
    hechos.tipo_de_contrato,
    hechos.es_prestacion_servicios,
    nullif(categorias.clase, 'Sin información') as clase,
    nullif(categorias.familia, 'Sin información') as familia,
    cruces.id_del_proceso,

    -- Cuándo se firmó
    hechos.fecha_firma,
    fechas.es_dia_habil,
    fechas.nombre_dia,
    fechas.es_festivo,

    -- Cuánto vale, cuánto dura y cuánto cambió
    salarios.valor as smmlv,
    hechos.valor_contrato,
    hechos.valor_contrato_constante,
    hechos.valor_inicial_estimado,
    coalesce(hechos.valor_inicial_estimado, hechos.valor_contrato) as valor_al_firmarse,
    hechos.plazo_inicial_dias,
    hechos.dias_adicionados,

    hechos.n_oferentes,
    contratos.valor_de_pago_adelantado,
    -- Negativos si el proveedor se registró después de firmar.
    date_diff('day', cast(registro.fecha_creacion as date), hechos.fecha_firma)
        as dias_desde_registro
from {{ ref('fct_contratos') }} as hechos
cross join ultimo_salario
-- Las claves negativas de dim_fecha son «Sin información» y «Fuera del calendario»: sin firma.
inner join {{ ref('dim_fecha') }} as fechas
    on hechos.fecha_firma_key = fechas.fecha_key and fechas.fecha_key > 0
-- El salario mínimo del año de la firma o, si no ha salido, el último.
left join {{ ref('smmlv') }} as salarios
    on least(fechas.anio, ultimo_salario.anio) = salarios.anio
left join {{ ref('dim_modalidad') }} as modalidades
    on hechos.modalidad_key = modalidades.modalidad_key
left join {{ ref('dim_categoria') }} as categorias
    on hechos.categoria_key = categorias.categoria_key
left join {{ ref('dim_proveedor') }} as proveedores
    on hechos.proveedor_key = proveedores.proveedor_key
left join {{ ref('int_contratos__proceso') }} as cruces
    on hechos.id_contrato = cruces.id_contrato
left join {{ ref('stg_secop__contratos') }} as contratos
    on hechos.id_contrato = contratos.id_contrato
left join {{ ref('mapa_causales') }} as causales
    on contratos.justificacion_modalidad = causales.causal
left join {{ ref('stg_secop__proveedores') }} as registro
    on contratos.codigo_proveedor = registro.codigo_proveedor
