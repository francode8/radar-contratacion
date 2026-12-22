-- Quién es el proveedor de cada contrato y si su nombre se puede mostrar (ADR-005): una fila por
-- contrato. Un proveedor es un documento; si no trae uno válido, es un código de SECOP II.
-- El nombre solo se muestra si todos sus contratos lo permiten: basta una duda para protegerlo.
with contratos as (
    select
        contratos.id_contrato,
        contratos.documento_proveedor as documento,
        contratos.proveedor_adjudicado as nombre,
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
        identidad,
        tipo_permitido
        and numero_de_empresa
        and coalesce(tipo_documento = 'NIT', false)
        and coalesce(not es_grupo, false) as muestra_nombre,
        coalesce(es_grupo, false)
        or coalesce(tipo_en_el_registro = 'Consorcio o unión temporal', false) as es_consorcio,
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
        bool_and(muestra_nombre) as muestra_nombre,
        bool_or(es_consorcio) as es_consorcio,
        bool_or(registro_de_persona) or bool_and(documento_de_persona) as es_persona
    from senales
    where identidad is not null
    group by identidad
)

select
    senales.id_contrato,
    coalesce({{ seudonimo('senales.identidad') }}, '-1') as proveedor_key,
    -- Sin una señal, o con dos que se contradicen, no se afirma nada.
    case
        when senales.identidad is null then 'Sin información'
        when por_proveedor.muestra_nombre then 'Persona jurídica'
        when por_proveedor.es_consorcio and not por_proveedor.es_persona
            then 'Consorcio o unión temporal'
        when por_proveedor.es_persona and not por_proveedor.es_consorcio then 'Persona natural'
        else 'Sin clasificar'
    end as tipo_proveedor,
    not coalesce(por_proveedor.muestra_nombre, false) as protegido,
    senales.documento,
    senales.nombre
from senales
left join por_proveedor
    on senales.identidad = por_proveedor.identidad
