{#-
  Lo que comparten las reglas de alerta (docs/alertas.md): de dónde sale su umbral y cómo se
  escriben los números de su explicación.
-#}

{#- El umbral y el segundo umbral de la versión vigente de una regla: una sola fila. -#}
{% macro umbrales(regla) -%}
    (
        select
            umbral,
            segundo_umbral
        from {{ ref('reglas_alerta') }}
        where regla = '{{ regla }}' and vigente
    )
{%- endmacro %}

{#- Un número como se lee en Colombia: 1.234,5. -#}
{% macro numero(x, decimales=0) -%}
    translate(format('{:,.{{ decimales }}f}', cast({{ x }} as double)), ',.', '.,')
{%- endmacro %}
