-- Qué dio cada regla en cada contrato: una fila por contrato firmado y regla que le aplica. Junta
-- las diez. `activa` es nula si faltan datos para evaluarla.
{% set reglas = [
    'alerta_r01_adicion_valor',
    'alerta_r02_plazo_extendido',
    'alerta_r03_un_oferente',
    'alerta_r04_ventana_corta',
    'alerta_r05_directa_alto_valor',
    'alerta_r06_procesos_seguidos',
    'alerta_r07_proveedor_nuevo',
    'alerta_r08_valor_atipico',
    'alerta_r09_pago_adelantado',
    'alerta_r10_dia_no_habil',
] %}

{% for regla in reglas %}
    select
        id_contrato,
        regla,
        valor_observado,
        umbral,
        activa,
        explicacion
    from {{ ref(regla) }}
    {% if not loop.last %}union all{% endif %}
{% endfor %}
