-- 10 · Contratos para validar a mano en SECOP II: 10 en estratos.
--
-- 3 con adición en valor, 2 con días adicionados, 2 competitivos con una sola respuesta,
-- 2 directos sin modificaciones y 1 con valor extremo o ≤ 0. Cada estrato toma los primeros
-- según md5(id_contrato), sin repetir contratos de estratos anteriores: la misma muestra da
-- siempre los mismos 10. No trae el nombre ni el documento del proveedor, porque la hoja de
-- trabajo que sale de aquí se versiona.

-- consulta: Contratos para la validación manual
WITH proceso AS (
    SELECT
        id_del_portafolio AS proceso_de_compra,
        bool_or(adjudicado = 'Si') AS adjudicado,
        max(respuestas_al_procedimiento) FILTER (adjudicado = 'Si') AS respuestas,
        max(valor_total_adjudicacion) FILTER (adjudicado = 'Si') AS valor_adjudicado
    FROM procesos
    GROUP BY id_del_portafolio
),
e1 AS (
    SELECT 1 AS orden, 'adición en valor' AS estrato, id_contrato
    FROM (SELECT DISTINCT id_contrato FROM adiciones WHERE tipo = 'Adicion en el valor')
    JOIN contratos USING (id_contrato)
    ORDER BY md5(id_contrato)
    LIMIT 3
),
e2 AS (
    SELECT 2 AS orden, 'días adicionados' AS estrato, id_contrato
    FROM contratos
    WHERE dias_adicionados > 0 AND id_contrato NOT IN (SELECT id_contrato FROM e1)
    ORDER BY md5(id_contrato)
    LIMIT 2
),
e3 AS (
    SELECT 3 AS orden, 'competitivo con una sola respuesta' AS estrato, c.id_contrato
    FROM contratos AS c
    JOIN proceso AS p USING (proceso_de_compra)
    WHERE p.adjudicado AND p.respuestas = 1
        AND regexp_matches(
            lower(c.modalidad_de_contratacion), '^(licitaci|selecci|concurso|mínima cuant)'
        )
        AND c.id_contrato NOT IN (SELECT id_contrato FROM e1 UNION ALL SELECT id_contrato FROM e2)
    ORDER BY md5(c.id_contrato)
    LIMIT 2
),
e4 AS (
    SELECT 4 AS orden, 'directo sin modificaciones' AS estrato, c.id_contrato
    FROM contratos AS c
    WHERE c.modalidad_de_contratacion ILIKE 'contratación directa%'
        AND NOT EXISTS (SELECT 1 FROM modificaciones AS m WHERE m.id_contrato = c.id_contrato)
        AND c.id_contrato NOT IN (
            SELECT id_contrato FROM e1 UNION ALL SELECT id_contrato FROM e2
            UNION ALL SELECT id_contrato FROM e3
        )
    ORDER BY md5(c.id_contrato)
    LIMIT 2
),
e5 AS (
    SELECT 5 AS orden, 'valor extremo o ≤ 0' AS estrato, id_contrato
    FROM contratos
    WHERE (valor_del_contrato <= 0 OR valor_del_contrato >= 100000000000)
        AND id_contrato NOT IN (
            SELECT id_contrato FROM e1 UNION ALL SELECT id_contrato FROM e2
            UNION ALL SELECT id_contrato FROM e3 UNION ALL SELECT id_contrato FROM e4
        )
    ORDER BY md5(id_contrato)
    LIMIT 1
),
-- La última modificación publicada, como en 07_preguntas.sql. Su valor_modificacion y su hora de
-- aprobación se contrastan con SECOP II (preguntas b y c).
ultima AS (
    SELECT
        id_contrato,
        arg_max(valor_modificacion, fecha_de_aprobacion) AS valor,
        max(fecha_de_aprobacion) AS aprobacion
    FROM modificaciones
    WHERE estado_modificacion = 'Publicado'
    GROUP BY id_contrato
),
elegidos AS (
    SELECT * FROM e1 UNION ALL SELECT * FROM e2 UNION ALL SELECT * FROM e3
    UNION ALL SELECT * FROM e4 UNION ALL SELECT * FROM e5
)
SELECT
    e.estrato,
    c.id_contrato,
    c.referencia_del_contrato,
    c.proceso_de_compra,
    c.urlproceso,
    c.nombre_entidad,
    c.modalidad_de_contratacion,
    c.tipo_de_contrato,
    c.estado_contrato,
    c.valor_del_contrato,
    p.valor_adjudicado,
    p.respuestas,
    c.fecha_de_firma,
    c.fecha_de_inicio_del_contrato,
    c.fecha_de_fin_del_contrato,
    c.dias_adicionados,
    u.valor AS valor_ultima_modificacion,
    u.aprobacion AS aprobacion_ultima_modificacion,
    (SELECT count(*) FROM adiciones AS a WHERE a.id_contrato = c.id_contrato) AS adiciones,
    (SELECT count(*) FROM modificaciones AS m WHERE m.id_contrato = c.id_contrato) AS modificaciones
FROM elegidos AS e
JOIN contratos AS c USING (id_contrato)
LEFT JOIN proceso AS p USING (proceso_de_compra)
LEFT JOIN ultima AS u USING (id_contrato)
ORDER BY e.orden, md5(c.id_contrato);
