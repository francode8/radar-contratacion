{#-
  Limpieza de la fuente, que es de solo texto. Cada conversión se define una sola vez, aquí, y la
  usan los modelos de staging y la prueba `convierte`. Lo que no convierte queda nulo; esa prueba
  detiene el build si venía escrito.
-#}

{#- Un solo espacio donde haya varios, saltos de línea o espacios duros. Ninguno en los bordes. -#}
{% macro sin_espacios_de_mas(x) -%}
    trim(regexp_replace({{ x }}, '[\s\p{Z}]+', ' ', 'g'))
{%- endmacro %}

{#- El texto ocupa el lugar de un dato que falta. -#}
{% macro relleno(x) -%}
    lower({{ sin_espacios_de_mas(x) }}) in (
        '',
        'no definido',
        'no provisto',
        'sin descripción',
        'no especificado',
        'n/a',
        'unspecified'
    )
{%- endmacro %}

{#- El relleno queda nulo. -#}
{% macro texto(x) -%}
    case when not {{ relleno(x) }} then {{ sin_espacios_de_mas(x) }} end
{%- endmacro %}

{#- La fuente escribe «terminado» y «Suspendido» en la misma columna. -#}
{% macro mayuscula_inicial(x) -%}
    upper(substr({{ texto(x) }}, 1, 1)) || substr({{ texto(x) }}, 2)
{%- endmacro %}

{% macro fecha(x) -%}
    try_cast(trim({{ x }}) as timestamp)
{%- endmacro %}

{#- Para las columnas que la fuente publica en UTC (docs/diccionario_datos.md). Colombia es
    UTC−5 todo el año. -#}
{% macro fecha_utc(x) -%}
    {{ fecha(x) }} - interval 5 hour
{%- endmacro %}

{#- Pesos con centavos: si trae más decimales, se redondea. -#}
{% macro monto(x, precision=18) -%}
    try_cast(trim({{ x }}) as decimal({{ precision }}, 2))
{%- endmacro %}

{#- Solo si el valor es entero: DuckDB redondearía «30.5» a 31 sin avisar. -#}
{% macro entero(x) -%}
    {%- set numero = "try_cast(trim(" ~ x ~ ") as decimal(38, 6))" -%}
    case
        when {{ numero }} = trunc({{ numero }}) then cast({{ numero }} as bigint)
    end
{%- endmacro %}

{% macro si_no(x) -%}
    case strip_accents(lower(trim({{ x }}))) when 'si' then true when 'no' then false end
{%- endmacro %}

{#- «180 Dia(s)» → 180. «Dia(s)», sin número, queda nulo. -#}
{% macro duracion(x) -%}
    {{ entero("regexp_extract(" ~ x ~ ", '^\\s*([0-9.,]+)\\s', 1)") }}
{%- endmacro %}

{#- «180 Dia(s)», «Dia(s)» y «día(s)» → Días. -#}
{% macro unidad_de_duracion(x) -%}
    case regexp_extract(strip_accents(lower({{ x }})), '([a-z]+)\(', 1)
        when 'hora' then 'Horas'
        when 'dia' then 'Días'
        when 'semana' then 'Semanas'
        when 'mes' then 'Meses'
        when 'ano' then 'Años'
    end
{%- endmacro %}

{#- Dígito de verificación de un NIT, como texto: cada uno de sus nueve dígitos por su peso,
    módulo 11. Los residuos 0 y 1 dan 0 y 1; los demás, 11 menos el residuo. -#}
{% macro digito_de_verificacion(nit) -%}
    {%- set suma = [] -%}
    {%- for peso in [41, 37, 29, 23, 19, 17, 13, 7, 3] -%}
        {%- set digito = "try_cast(substr(" ~ nit ~ ", " ~ loop.index ~ ", 1) as integer)" -%}
        {%- do suma.append(peso ~ " * " ~ digito) -%}
    {%- endfor -%}
    substr('01987654321', 1 + ({{ suma | join(' + ') }}) % 11, 1)
{%- endmacro %}

{#- Solo los dígitos de un NIT o una cédula, sin puntos ni dígito de verificación, para que la
    misma empresa sea la misma con él y sin él. Se quita si va después de un guion. Pegado, solo
    si son diez dígitos, empiezan por 8 o 9 y el último es de verdad el de verificación: las
    cédulas de diez dígitos empiezan por 1 y no se tocan. -#}
{% macro nit(x) -%}
    {%- set numero = "regexp_replace(replace(trim(" ~ x ~ "), '.', ''), '-[0-9]?$', '')" -%}
    case
        when
            regexp_full_match({{ numero }}, '[89][0-9]{9}')
            and substr({{ numero }}, 10) = {{ digito_de_verificacion(numero) }}
            then substr({{ numero }}, 1, 9)
        when regexp_full_match({{ numero }}, '[0-9]+') then {{ numero }}
    end
{%- endmacro %}

{#- El documento del proveedor, o nulo si no lo parece: la fuente trae ahí nombres y correos. Vale
    si solo tiene dígitos, puntos y guiones y su tipo no es «No Definido». Un pasaporte también
    puede llevar letras. -#}
{% macro documento(tipo, x) -%}
    case
        when lower(trim({{ tipo }})) = 'no definido' then null
        when
            lower(trim({{ tipo }})) = 'pasaporte'
            and regexp_full_match(trim({{ x }}), '[A-Za-z0-9]*[0-9][A-Za-z0-9]*')
            then upper(trim({{ x }}))
        else {{ nit(x) }}
    end
{%- endmacro %}

{#- El aviso (noticeUID) de una URL de SECOP II. El contrato y el proceso tienen URL distintas,
    pero comparten el aviso. -#}
{% macro aviso(url) -%}
    nullif(regexp_extract({{ url }}, '[?&]noticeUID=([^&"]+)', 1, 'i'), '')
{%- endmacro %}

{#- La foto más reciente de una tabla de la fuente. -#}
{% macro ultima_foto(tabla) -%}
    select *
    from {{ source('secop', tabla) }}
    where
        cast(fecha_extraccion as date)
        = (select max(cast(fecha_extraccion as date)) from {{ source('secop', tabla) }})
{%- endmacro %}

{#- La conversión que corresponde a cada tipo de columna, para la prueba `convierte`. En una
    duración sin dígitos no hay número que convertir: «Dia(s)» solo trae la unidad. -#}
{% macro convertir(x, tipo) -%}
    {%- if tipo == 'fecha' -%}
        {{ fecha(x) }}
    {%- elif tipo == 'monto' -%}
        {{ monto(x) }}
    {%- elif tipo == 'monto_grande' -%}
        {{ monto(x, precision=24) }}
    {%- elif tipo == 'entero' -%}
        {{ entero(x) }}
    {%- elif tipo == 'si_no' -%}
        {{ si_no(x) }}
    {%- elif tipo == 'duracion' -%}
        if(regexp_matches({{ x }}, '[0-9]'), {{ duracion(x) }}, 0)
    {%- elif tipo == 'unidad_de_duracion' -%}
        {{ unidad_de_duracion(x) }}
    {%- elif tipo == 'nit' -%}
        {{ nit(x) }}
    {%- else -%}
        {{ exceptions.raise_compiler_error("convierte: tipo desconocido «" ~ tipo ~ "»") }}
    {%- endif -%}
{%- endmacro %}
