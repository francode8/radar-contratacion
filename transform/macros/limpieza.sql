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

{#- Solo AAAA-MM-DD, con hora o sin ella. DuckDB leería «…T10:15:12-05:00» sin tener en cuenta la
    zona y sin avisar. -#}
{% macro fecha(x) -%}
    case
        when regexp_full_match(
            trim({{ x }}),
            '\d{4}-\d{2}-\d{2}([T ]([01]\d|2[0-3]):[0-5]\d(:[0-5]\d(\.\d+)?)?)?'
        ) then try_cast(trim({{ x }}) as timestamp)
    end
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

{#- Menos de cero, o diez mil billones de pesos o más: ningún contrato vale eso, es un error de la
    fuente (N09). -#}
{% macro valor_imposible(x) -%}
    coalesce({{ x }} < 0 or {{ x }} >= 10000000000000000, false)
{%- endmacro %}

{#- Solo si el valor es entero: DuckDB redondearía «30.5» a 31 sin avisar. -#}
{% macro entero(x) -%}
    case
        when regexp_full_match(trim({{ x }}), '-?[0-9]+(\.0*)?')
            then try_cast(trim({{ x }}) as bigint)
    end
{%- endmacro %}

{% macro si_no(x) -%}
    case strip_accents(lower(trim({{ x }}))) when 'si' then true when 'no' then false end
{%- endmacro %}

{#- Una duración es un número entero y una unidad, o solo la unidad. Se lee completa: de
    «3 Mes(es) 2 Dia(s)» no se toma una parte. -#}
{% macro parte_de_duracion(x, grupo) -%}
    regexp_extract(
        strip_accents(lower({{ sin_espacios_de_mas(x) }})),
        '^(?:([0-9]+) )?((?:hora|dia|semana|ano)\(s\)|mes\(es\))$',
        {{ grupo }}
    )
{%- endmacro %}

{#- «180 Dia(s)» → 180. «Dia(s)», sin número, queda nulo. -#}
{% macro duracion(x) -%}
    try_cast({{ parte_de_duracion(x, 1) }} as bigint)
{%- endmacro %}

{#- «180 Dia(s)», «Dia(s)» y «día(s)» → Días. -#}
{% macro unidad_de_duracion(x) -%}
    case {{ parte_de_duracion(x, 2) }}
        when 'hora(s)' then 'Horas'
        when 'dia(s)' then 'Días'
        when 'semana(s)' then 'Semanas'
        when 'mes(es)' then 'Meses'
        when 'ano(s)' then 'Años'
    end
{%- endmacro %}

{#- Dígito de verificación de un número de nueve o diez dígitos, como texto: cada dígito por su
    peso (3 el último, 7 el penúltimo…), módulo 11. Los residuos 0 y 1 dan 0 y 1; los demás, 11
    menos el residuo. -#}
{% macro digito_de_verificacion(numero, digitos=9) -%}
    {%- set pesos = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43] -%}
    {%- set suma = [] -%}
    {%- for posicion in range(1, digitos + 1) -%}
        {%- set digito = "try_cast(substr(" ~ numero ~ ", " ~ posicion ~ ", 1) as integer)" -%}
        {%- do suma.append(pesos[digitos - posicion] ~ " * " ~ digito) -%}
    {%- endfor -%}
    substr('01987654321', 1 + ({{ suma | join(' + ') }}) % 11, 1)
{%- endmacro %}

{#- Solo los dígitos de un NIT o una cédula, para que la misma empresa o persona quede escrita de
    una sola forma. Se quitan los puntos, un signo suelto al final, el dígito de verificación que
    va después de un guion, y las comas y los espacios entre grupos de hasta tres dígitos
    («10,000,001»). Dos números más largos separados por una coma son dos documentos: no se pegan
    y queda nulo. Ninguno pasa de 15 dígitos.
    Un dígito de verificación pegado se quita si el último dígito de verdad lo es y el número no
    puede ser otra cosa: un NIT de diez dígitos que empieza por 8 o 9, o una cédula de once que
    empieza por 1. Las cédulas de diez empiezan por 1 y no se tocan. -#}
{% macro nit(x) -%}
    {%- set escrito = "regexp_replace(replace(" ~ sin_espacios_de_mas(x)
        ~ ", '.', ''), '( ?- ?[0-9])?[^0-9A-Za-z]*$', '')" -%}
    {%- set numero = "if(regexp_full_match(" ~ escrito
        ~ ", '[0-9]{1,3}([, ]+[0-9]{1,3})+'), regexp_replace(" ~ escrito
        ~ ", '[, ]+', '', 'g'), " ~ escrito ~ ")" -%}
    case
        when
            regexp_full_match({{ numero }}, '[89][0-9]{9}')
            and substr({{ numero }}, 10) = {{ digito_de_verificacion(numero, 9) }}
            then substr({{ numero }}, 1, 9)
        when
            regexp_full_match({{ numero }}, '1[0-9]{10}')
            and substr({{ numero }}, 11) = {{ digito_de_verificacion(numero, 10) }}
            then substr({{ numero }}, 1, 10)
        when regexp_full_match({{ numero }}, '[0-9]{1,15}') then {{ numero }}
    end
{%- endmacro %}

{#- El NIT de una entidad llega siempre sin separadores. Un punto sería un decimal
    («890000001.0»), y no un separador de miles como en el documento del proveedor. -#}
{% macro nit_entidad(x) -%}
    case when regexp_full_match(trim({{ x }}), '[0-9]+') then {{ nit(x) }} end
{%- endmacro %}

{#- El documento del proveedor, o nulo si no lo parece: la fuente trae ahí nombres, correos y
    fechas. Vale un número (macro nit) o, si el tipo no es cédula de ciudadanía ni NIT, letras y
    números juntos con al menos cinco dígitos, como un pasaporte. Un mismo dígito repetido, o menos
    de cinco caracteres, es un relleno: juntaría a proveedores distintos. -#}
{% macro documento(tipo, x) -%}
    {%- set tipo_limpio = sin_espacios_de_mas(tipo) -%}
    nullif(
        regexp_replace(
            case
                when lower({{ tipo_limpio }}) = 'no definido' then null
                when
                    lower({{ tipo_limpio }}) not in ('nit', 'cédula de ciudadanía')
                    and regexp_full_match(trim({{ x }}), '[0-9]*[A-Za-z][A-Za-z0-9]*')
                    and length(regexp_replace({{ x }}, '[^0-9]', '', 'g')) >= 5
                    then upper(trim({{ x }}))
                else {{ nit(x) }}
            end,
            '^(.{1,4}|0+|1+|2+|3+|4+|5+|6+|7+|8+|9+)$',
            ''
        ),
        ''
    )
{%- endmacro %}

{#- El aviso (noticeUID) de una URL de SECOP II. El contrato y el proceso tienen URL distintas,
    pero comparten el aviso. -#}
{% macro aviso(url) -%}
    nullif(regexp_extract({{ url }}, '[?&]noticeUID=([^&#"''\s\p{Z}]+)', 1, 'i'), '')
{%- endmacro %}

{#- La foto más reciente de una tabla de la fuente. La fecha es la de contratos, que siempre trae
    filas: una tabla que hoy venga vacía traería, con su propia fecha, las filas de ayer. -#}
{% macro ultima_foto(tabla) -%}
    select *
    from {{ source('secop', tabla) }}
    where
        cast(fecha_extraccion as date)
        = (select max(cast(fecha_extraccion as date)) from {{ source('secop', 'contratos') }})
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
        case
            when regexp_matches({{ x }}, '[0-9]') then {{ duracion(x) }}
            when {{ unidad_de_duracion(x) }} is not null then 0
        end
    {%- elif tipo == 'unidad_de_duracion' -%}
        {{ unidad_de_duracion(x) }}
    {%- elif tipo == 'nit' -%}
        {{ nit_entidad(x) }}
    {%- else -%}
        {{ exceptions.raise_compiler_error("convierte: tipo desconocido «" ~ tipo ~ "»") }}
    {%- endif -%}
{%- endmacro %}
