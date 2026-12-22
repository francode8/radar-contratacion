{#-
  Prueba para una columna de la fuente: lo que viene escrito debe convertir a su tipo. Si no, en el
  staging quedaría nulo sin que nadie lo note. El relleno («No Definido») sí es un nulo conocido, y
  solo cuenta la foto más reciente, la misma de ultima_foto: lo que la fuente ya corrigió no importa.
  Devuelve los valores que no convierten; dbt solo muestra cuántos son.
-#}
{% test convierte(model, column_name, tipo) %}

with ultima_foto as (
    select {{ column_name }} as escrito
    from {{ model }}
    where
        cast(fecha_extraccion as date)
        = (select max(cast(fecha_extraccion as date)) from {{ source('secop', 'contratos') }})
)

select escrito
from ultima_foto
where
    not {{ relleno('escrito') }}
    and {{ convertir('escrito', tipo) }} is null

{% endtest %}
