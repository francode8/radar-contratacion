-- 08 · Contratación directa: cuánto pesa y de qué está hecha.

-- consulta: Participación por modalidad, en número y en valor
SELECT
    modalidad_de_contratacion,
    count(*) AS contratos,
    round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS pct_contratos,
    sum(valor_del_contrato) AS valor,
    round(100.0 * sum(valor_del_contrato) / sum(sum(valor_del_contrato)) OVER (), 2) AS pct_valor
FROM contratos
GROUP BY modalidad_de_contratacion
ORDER BY contratos DESC, modalidad_de_contratacion;

-- consulta: Contratación directa con y sin prestación de servicios
SELECT
    CASE
        WHEN tipo_de_contrato = 'Prestación de servicios' THEN 'prestación de servicios'
        ELSE 'otros tipos'
    END AS grupo,
    count(*) AS contratos,
    sum(valor_del_contrato) AS valor,
    median(valor_del_contrato) AS mediana_valor
FROM contratos
WHERE modalidad_de_contratacion ILIKE 'contratación directa%'
GROUP BY grupo
ORDER BY grupo;

-- consulta: Contratación directa que no es prestación de servicios, por tipo y justificación
SELECT
    tipo_de_contrato,
    justificacion_modalidad_de,
    count(*) AS contratos,
    sum(valor_del_contrato) AS valor
FROM contratos
WHERE modalidad_de_contratacion ILIKE 'contratación directa%'
    AND tipo_de_contrato <> 'Prestación de servicios'
GROUP BY ALL
ORDER BY contratos DESC, tipo_de_contrato, justificacion_modalidad_de
LIMIT 30;

-- consulta: Contratos con proveedor persona natural
-- Por el tipo de documento del contrato y por el tipo de empresa del registro de proveedores.
WITH proveedor AS (
    SELECT codigo, any_value(tipo_empresa) AS tipo_empresa FROM proveedores GROUP BY codigo
),
marcado AS (
    SELECT
        c.modalidad_de_contratacion,
        c.tipodocproveedor IN (
            'Cédula de Ciudadanía', 'Cédula de Extranjería', 'Pasaporte',
            'Permiso por Protección Temporal', 'Tarjeta de Identidad', 'Registro Civil'
        ) AS natural_por_documento,
        p.tipo_empresa ILIKE 'persona natural%' AS natural_por_registro
    FROM contratos AS c
    LEFT JOIN proveedor AS p ON p.codigo = c.codigo_proveedor
)
SELECT
    count(*) AS contratos,
    count(*) FILTER (natural_por_documento) AS persona_natural_por_documento,
    round(100.0 * count(*) FILTER (natural_por_documento) / count(*), 2) AS pct_por_documento,
    count(*) FILTER (natural_por_registro) AS persona_natural_por_registro,
    count(*) FILTER (natural_por_documento AND modalidad_de_contratacion ILIKE 'contratación directa%')
        AS persona_natural_en_contratacion_directa
FROM marcado;
