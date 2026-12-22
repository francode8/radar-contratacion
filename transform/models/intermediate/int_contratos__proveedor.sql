-- Quién es el proveedor de cada contrato y si su nombre se puede mostrar (ADR-005): una fila por
-- contrato. Un proveedor es un documento; si no trae uno válido, es un código de SECOP II.
-- El nombre solo se muestra si todos sus contratos lo permiten: basta una duda para protegerlo.
with recursive contratos as (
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
        coalesce(contratos.documento_proveedor, 'código ' || contratos.codigo_proveedor)
            as identidad,
        -- Nueve dígitos que empiezan por 8 o 9. El NIT de una persona es su cédula.
        coalesce(regexp_full_match(contratos.documento_proveedor, '[89][0-9]{8}'), false)
            as numero_de_empresa
    from {{ ref('stg_secop__contratos') }} as contratos
    left join {{ ref('stg_secop__proveedores') }} as registro
        on contratos.codigo_proveedor = registro.codigo_proveedor
    left join {{ ref('mapa_tipos_empresa') }} as tipos
        on registro.tipo_empresa = tipos.tipo_empresa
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
        -- Un correo, o un número de seis dígitos o más, que puede ser un documento.
        and not coalesce(regexp_matches(nombre, '@|([0-9][^0-9]?){6}'), false) as muestra_nombre,
        coalesce(es_grupo, false)
        or coalesce(tipo_en_el_registro = 'Consorcio o unión temporal', false)
        or coalesce(regexp_matches(nombre_simple, '\b(CONSORCIO|UNION TEMPORAL|U ?T)\b'), false)
            as es_consorcio,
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

-- Todos los nombres de cada proveedor.
nombres as (
    select distinct
        senales.identidad,
        senales.nombre_simple,
        por_proveedor.muestra_nombre,
        por_proveedor.es_persona and not por_proveedor.es_consorcio as es_persona
    from senales
    inner join por_proveedor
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

dudosos as (
    select identidad
    from por_proveedor
    where not muestra_nombre
    union
    select identidad
    from con_nombre_de_persona
),

-- Los dudosos y todo el que se llame igual que alguien protegido, hasta que no quede ninguno.
protegidos as (
    select identidad
    from dudosos
    union
    select tocayos.identidad
    from protegidos
    inner join nombres
        on protegidos.identidad = nombres.identidad
    inner join nombres as tocayos
        on nombres.nombre_simple = tocayos.nombre_simple
)

select
    senales.id_contrato,
    coalesce({{ seudonimo('senales.identidad') }}, '-1') as proveedor_key,
    -- Sin una señal, o con dos que se contradicen, no se afirma nada.
    case
        when senales.identidad is null then 'Sin información'
        when protegidos.identidad is null then 'Persona jurídica'
        when por_proveedor.es_consorcio and not por_proveedor.es_persona
            then 'Consorcio o unión temporal'
        when por_proveedor.es_persona and not por_proveedor.es_consorcio then 'Persona natural'
        else 'Sin clasificar'
    end as tipo_proveedor,
    senales.identidad is null or protegidos.identidad is not null as protegido,
    senales.documento,
    senales.nombre
from senales
left join por_proveedor
    on senales.identidad = por_proveedor.identidad
left join protegidos
    on senales.identidad = protegidos.identidad
