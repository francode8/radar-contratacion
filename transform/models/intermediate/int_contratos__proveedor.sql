-- Quién es el proveedor de cada contrato y si su nombre se puede mostrar (ADR-005): una fila por
-- contrato. Un proveedor es un documento; si no trae uno válido, es un código de SECOP II.
-- El nombre solo se muestra si todos sus contratos lo permiten: basta una duda para protegerlo.
with recursive documentos as (
    -- El documento de cada código que siempre trae el mismo, para los contratos que no lo traen.
    select
        codigo_proveedor,
        min(documento_proveedor) as documento
    from {{ ref('stg_secop__contratos') }}
    where codigo_proveedor is not null
    group by codigo_proveedor
    having count(distinct documento_proveedor) = 1
),

contratos as (
    select
        contratos.id_contrato,
        contratos.documento_proveedor as documento,
        contratos.proveedor_adjudicado as nombre,
        -- Sin tildes, minúsculas ni signos, para comparar un nombre con otro.
        trim(
            regexp_replace(
                strip_accents(upper(contratos.proveedor_adjudicado)), '[^A-Z0-9]+', ' ', 'g'
            )
        ) as nombre_simple,
        contratos.es_grupo,
        contratos.tipo_documento_proveedor as tipo_documento,
        tipos.tipo_proveedor as tipo_en_el_registro,
        coalesce(tipos.muestra_nombre, false) as tipo_permitido,
        -- El prefijo evita que un código se confunda con el documento de otro proveedor.
        coalesce(
            contratos.documento_proveedor,
            documentos.documento,
            'código ' || contratos.codigo_proveedor
        ) as identidad,
        -- Nueve dígitos que empiezan por 8 o 9. El NIT de una persona es su cédula.
        coalesce(regexp_full_match(contratos.documento_proveedor, '[89][0-9]{8}'), false)
            as numero_de_empresa
    from {{ ref('stg_secop__contratos') }} as contratos
    left join {{ ref('stg_secop__proveedores') }} as registro
        on contratos.codigo_proveedor = registro.codigo_proveedor
    -- Un registro que se contradice no dice qué es.
    left join {{ ref('mapa_tipos_empresa') }} as tipos
        on
            registro.tipo_empresa = tipos.tipo_empresa
            and not registro.tipo_contradictorio
    left join documentos
        on contratos.codigo_proveedor = documentos.codigo_proveedor
),

senales as (
    select
        id_contrato,
        documento,
        nombre,
        nombre_simple,
        identidad,
        tipo_permitido
        and numero_de_empresa
        and coalesce(tipo_documento = 'NIT', false)
        and coalesce(not es_grupo, false)
        and not coalesce(contains(nombre, '@'), false)
        -- Un número de seis dígitos o más, que puede ser un documento.
        and not coalesce(regexp_matches(nombre_simple, '([0-9] ?){6}'), false) as muestra_nombre,
        coalesce(es_grupo, false)
        or coalesce(tipo_en_el_registro = 'Consorcio o unión temporal', false)
        -- También pegado a un número, como en «UT2025».
        or coalesce(
            regexp_matches(
                nombre_simple, '(^|[^A-Z])(CONSORCIO|UNION ?TEMPORAL|U ?T)([^A-Z]|$)'
            ),
            false
        ) as es_consorcio,
        coalesce(tipo_en_el_registro = 'Persona natural', false) as registro_de_persona,
        not numero_de_empresa
        and coalesce(
            tipo_documento in (
                'Cédula de Ciudadanía',
                'Cédula de Extranjería',
                'Tarjeta de Identidad',
                'Registro Civil',
                'Pasaporte',
                'Permiso por Protección Temporal',
                'Permiso especial de permanencia'
            ),
            false
        ) as documento_de_persona
    from contratos
),

por_proveedor as (
    select
        identidad,
        bool_and(muestra_nombre and not es_consorcio) as muestra_nombre,
        bool_or(es_consorcio) as es_consorcio,
        bool_or(registro_de_persona) or bool_and(documento_de_persona) as es_persona
    from senales
    where identidad is not null
    group by identidad
),

-- Todos los nombres de cada proveedor, también los de quien no trae ni documento ni código.
nombres as (
    select distinct
        senales.identidad,
        senales.nombre_simple,
        replace(senales.nombre_simple, ' ', '') as nombre_junto,
        -- Con una sola palabra larga, como «De Colombia», no es el nombre de una persona.
        regexp_matches(senales.nombre_simple, '[A-Z]{3}.* .*[A-Z]{3}') as es_completo,
        coalesce(por_proveedor.muestra_nombre, false) as muestra_nombre,
        coalesce(por_proveedor.es_persona and not por_proveedor.es_consorcio, false) as es_persona
    from senales
    left join por_proveedor
        on senales.identidad = por_proveedor.identidad
    where senales.nombre_simple is not null
),

palabras as (
    select distinct
        identidad,
        nombre_simple,
        muestra_nombre,
        unnest(string_split(nombre_simple, ' ')) as palabra
    from nombres
    where muestra_nombre or es_persona
),

frecuencias as (
    select
        palabra,
        count(distinct identidad) filter (where not muestra_nombre) as personas,
        count(distinct identidad) filter (where muestra_nombre) as empresas
    from palabras
    group by palabra
),

-- Empresas que parecen llamarse como una persona: dos o más palabras de su nombre las llevan
-- personas y ninguna es de empresa, como la que usan más de tres empresas por cada persona.
con_nombre_de_persona as (
    select palabras.identidad
    from palabras
    inner join frecuencias
        on palabras.palabra = frecuencias.palabra
    where palabras.muestra_nombre
    group by palabras.identidad, palabras.nombre_simple
    having
        count(*) filter (where frecuencias.personas > 0) > 1
        and bool_and(3 * frecuencias.personas >= frecuencias.empresas - 1)
),

-- Las partes de cada nombre que se mostraría: el nombre entero, y cada tramo de palabras seguidas.
-- Van sin espacios, para que «S.A.S.» y «SAS» sean lo mismo.
palabras_en_orden as (
    select distinct
        identidad,
        string_split(nombre_simple, ' ') as palabras,
        unnest(range(1, len(string_split(nombre_simple, ' ')) + 1)) as desde
    from nombres
    where muestra_nombre
),

tramos as (
    select
        identidad,
        desde,
        palabras,
        unnest(range(desde, len(palabras) + 1)) as hasta
    from palabras_en_orden
),

partes as (
    select distinct
        identidad,
        array_to_string(palabras[desde:hasta], '') as parte,
        desde = 1 and hasta = len(palabras) as es_el_nombre_entero
    from tramos
),

-- Los nombres que no se pueden mostrar: los de quien da una duda y, hasta que no quede ninguno, los
-- de toda empresa que se llame igual que alguien protegido o que lleve dentro su nombre completo.
protegidos as (
    select
        identidad,
        nombre_junto,
        es_completo
    from nombres
    where
        not muestra_nombre
        or identidad in (select con_nombre_de_persona.identidad from con_nombre_de_persona)
    union
    select
        nombres.identidad,
        nombres.nombre_junto,
        nombres.es_completo
    from protegidos
    inner join partes
        on
            protegidos.nombre_junto = partes.parte
            and (partes.es_el_nombre_entero or protegidos.es_completo)
    inner join nombres
        on partes.identidad = nombres.identidad
),

decididos as (
    select
        por_proveedor.identidad,
        por_proveedor.es_consorcio,
        por_proveedor.es_persona,
        not por_proveedor.muestra_nombre
        or por_proveedor.identidad in (
            select protegidos.identidad
            from protegidos
            where protegidos.identidad is not null
        ) as protegido
    from por_proveedor
)

select
    senales.id_contrato,
    coalesce({{ seudonimo('senales.identidad') }}, '-1') as proveedor_key,
    -- Sin una señal, o con dos que se contradicen, no se afirma nada.
    case
        when senales.identidad is null then 'Sin información'
        when not decididos.protegido then 'Persona jurídica'
        when decididos.es_consorcio and not decididos.es_persona then 'Consorcio o unión temporal'
        when decididos.es_persona and not decididos.es_consorcio then 'Persona natural'
        else 'Sin clasificar'
    end as tipo_proveedor,
    coalesce(decididos.protegido, true) as protegido,
    senales.documento,
    senales.nombre
from senales
left join decididos
    on senales.identidad = decididos.identidad
