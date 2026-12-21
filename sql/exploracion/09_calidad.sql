-- 09 · Reglas de calidad Q01 a Q06 (diseño técnico §9) y problemas nuevos de la F1.
--
-- Una regla de calidad no es una alerta: marca un dato que hay que revisar antes de usarlo.
-- Ojo con el sesgo de la muestra: se armó con los contratos firmados en 2025 en Atlántico, así
-- que Q03 (sin fecha de firma) y la parte de departamento de Q04 dan 0 por construcción.

-- consulta: Reglas de calidad Q01 a Q06
WITH p999 AS (SELECT quantile_cont(valor_del_contrato, 0.999) AS valor FROM contratos),
reglas AS (
    SELECT
        'Q01' AS regla,
        'Fecha de fin anterior a la de inicio' AS descripcion,
        count(*) FILTER (fecha_de_fin_del_contrato < fecha_de_inicio_del_contrato) AS contratos
    FROM contratos
    UNION ALL SELECT
        'Q02', 'Valor del contrato ≤ 0', count(*) FILTER (valor_del_contrato <= 0)
    FROM contratos
    UNION ALL SELECT
        'Q03',
        'Sin fecha de firma en un estado que debería tenerla',
        count(*) FILTER (
            fecha_de_firma IS NULL
            AND lower(estado_contrato) IN (
                'en ejecución', 'modificado', 'cerrado', 'terminado', 'cedido', 'suspendido'
            )
        )
    FROM contratos
    UNION ALL SELECT
        'Q04',
        'Departamento o modalidad «No Definido» o vacío',
        count(*) FILTER (
            coalesce(lower(departamento), 'no definido') = 'no definido'
            OR coalesce(lower(modalidad_de_contratacion), 'no definido') = 'no definido'
        )
    FROM contratos
    UNION ALL SELECT
        'Q05',
        'Valor extremo (≥ $100 mil millones o > percentil 99,9)',
        count(*) FILTER (
            valor_del_contrato >= 100000000000 OR valor_del_contrato > (SELECT valor FROM p999)
        )
    FROM contratos
    UNION ALL SELECT
        'Q06',
        'Proveedor sin documento válido (vacío, «No Definido» o con algo más que dígitos, puntos y guiones)',
        count(*) FILTER (
            NOT regexp_full_match(coalesce(documento_proveedor, ''), '[0-9][0-9.\-]*')
            OR lower(tipodocproveedor) = 'no definido'
        )
    FROM contratos
)
SELECT
    regla,
    descripcion,
    contratos,
    round(100.0 * contratos / (SELECT count(*) FROM contratos), 2) AS pct
FROM reglas
ORDER BY regla;

-- consulta: Q06 por tipo de documento (la forma del documento: dígitos → 9, letras → a)
SELECT
    tipodocproveedor,
    regexp_replace(
        regexp_replace(regexp_replace(documento_proveedor, '[0-9]+', '9', 'g'), '[^0-9.\- ]+', 'a', 'g'),
        '\s+', ' ', 'g'
    ) AS forma,
    count(*) AS contratos
FROM contratos
WHERE NOT regexp_full_match(coalesce(documento_proveedor, ''), '[0-9]+')
    OR lower(tipodocproveedor) = 'no definido'
GROUP BY ALL
ORDER BY contratos DESC, tipodocproveedor, forma;

-- consulta: Problemas nuevos encontrados en la F1
SELECT problema, tabla, descripcion, filas
FROM (
    SELECT
        'N01' AS problema,
        'contratos' AS tabla,
        'Estado del contrato con mayúsculas distintas al resto (terminado, cedido)' AS descripcion,
        count(*) FILTER (estado_contrato IN ('terminado', 'cedido')) AS filas
    FROM contratos
    UNION ALL SELECT
        'N02', 'contratos',
        'El código del proveedor no está en el registro de proveedores',
        count(*) FILTER (
            NOT EXISTS (SELECT 1 FROM proveedores AS p WHERE p.codigo = c.codigo_proveedor)
        )
    FROM contratos AS c
    UNION ALL SELECT
        'N03', 'proveedores',
        'Código de proveedor repetido en el registro',
        count(*)
    FROM (SELECT codigo FROM proveedores GROUP BY codigo HAVING count(*) > 1)
    UNION ALL SELECT
        'N04', 'procesos',
        'Proceso de contratación directa con adjudicado = No aunque tiene contrato',
        count(*) FILTER (
            adjudicado = 'No'
            AND modalidad_de_contratacion ILIKE 'contratación directa%'
            AND EXISTS (
                SELECT 1 FROM contratos AS c WHERE c.proceso_de_compra = p.id_del_portafolio
            )
        )
    FROM procesos AS p
    UNION ALL SELECT
        'N05', 'procesos',
        'Proceso adjudicado con conteo_de_respuestas_a_ofertas = 0 pero con respuestas',
        count(*) FILTER (
            adjudicado = 'Si'
            AND conteo_de_respuestas_a_ofertas = 0
            AND respuestas_al_procedimiento > 0
        )
    FROM procesos
    UNION ALL SELECT
        'N06', 'modificaciones',
        'Modificación cancelada, rechazada o en edición que sí trae fecha de aprobación',
        count(*) FILTER (
            fecha_de_aprobacion IS NOT NULL
            AND (
                estado_modificacion IN ('Cancelado', 'Rechazado', 'Rechazado por el Proveedor')
                OR estado_modificacion = 'En Edición'
            )
        )
    FROM modificaciones
)
ORDER BY problema;
