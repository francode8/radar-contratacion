{#- Los valores de la columna van de `desde` a `hasta`, los dos incluidos. Un nulo no cuenta. -#}
{% test entre(model, column_name, desde, hasta="cast('infinity' as double)") %}

select {{ column_name }}
from {{ model }}
where {{ column_name }} not between {{ desde }} and {{ hasta }}

{% endtest %}
