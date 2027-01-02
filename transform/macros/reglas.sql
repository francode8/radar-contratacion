{#-
  Lo que comparten las reglas de alerta (docs/alertas.md): de dónde sale su umbral, con qué salario
  mínimo miden y cómo se escriben los números de su explicación.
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

{#- De qué año es el salario mínimo con el que se mide esa fecha: del suyo o, si todavía no está en
    el seed, del último. La prueba smmlv_al_dia lo avisa. -#}
{% macro anio_del_salario(fecha) -%}
    least(year({{ fecha }}), (select max(anio) from {{ ref('smmlv') }}))
{%- endmacro %}

{#- Un número como se lee en Colombia: 1.234,5. -#}
{% macro numero(x, decimales=0) -%}
    translate(format('{:,.{{ decimales }}f}', cast({{ x }} as double)), ',.', '.,')
{%- endmacro %}

{#- «1 día», «1.234 días». -#}
{% macro cuantos(x, singular, plural) -%}
    {{ numero(x) }} || if({{ x }} = 1, ' {{ singular }}', ' {{ plural }}')
{%- endmacro %}

{#- «$1.424 millones». -#}
{% macro millones(pesos) -%}
    '$' || {{ numero(pesos ~ ' / 1000000') }} || ' millones'
{%- endmacro %}
