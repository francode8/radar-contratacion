{#-
  Claves de las dimensiones. El mismo dato da siempre la misma clave, sin importar la corrida ni el
  orden de las filas: así se puede comparar una semana con otra.
-#}

{#- La clave de un proveedor: un hash de su documento con la sal. La sal llega en una variable de la
    sesión (radar.sal), para que no quede en el SQL compilado. -#}
{% macro seudonimo(texto) -%}
    left(sha256(getvariable('sal_seudonimos') || {{ texto }}), 32)
{%- endmacro %}

{#- La clave sustituta de una dimensión pública, a partir de las columnas de su clave natural. Si
    falta alguna es -1, la fila «Sin información». -#}
{% macro clave(columnas) -%}
    coalesce(md5({{ columnas | join(" || '|' || ") }}), '-1')
{%- endmacro %}
