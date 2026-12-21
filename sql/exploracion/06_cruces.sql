-- 06 · Cruces entre tablas: qué llave une cada par y cuánto cubre.
--
-- Los procesos, adiciones, modificaciones y proveedores se descargaron a partir de los contratos,
-- así que cada cruce mide la cobertura dentro de la muestra.

-- consulta: Contrato → proceso, por portafolio y por id_contrato
SELECT
    count(*) AS contratos,
    count(*) FILTER (
        EXISTS (SELECT 1 FROM procesos AS p WHERE p.id_del_portafolio = c.proceso_de_compra)
    ) AS por_portafolio,
    count(*) FILTER (
        EXISTS (SELECT 1 FROM procesos AS p WHERE p.id_contrato = c.id_contrato)
    ) AS por_id_contrato
FROM contratos AS c;

-- consulta: Contrato → proceso, por portafolio y aviso
-- Cuenta cómo se resolvió cada contrato en la vista contrato_proceso (00_tipos.sql).
SELECT
    count(*) AS contratos,
    count(*) FILTER (cruce = 'por aviso') AS por_aviso,
    count(*) FILTER (cruce = 'por proceso único') AS por_proceso_unico,
    count(*) FILTER (cruce = 'ambiguo') AS ambiguos,
    count(*) FILTER (cruce = 'sin proceso') AS sin_proceso,
    count(DISTINCT id_del_proceso) AS procesos_unidos
FROM contrato_proceso;

-- consulta: Contratos que el portafolio solo no resuelve (varios procesos y no un solo adjudicado)
SELECT
    count(*) AS contratos,
    count(DISTINCT c.proceso_de_compra) AS portafolios,
    sum(c.valor_del_contrato) AS valor
FROM contratos AS c
JOIN (
    SELECT id_del_portafolio
    FROM procesos
    GROUP BY id_del_portafolio
    HAVING count(*) > 1 AND count(*) FILTER (adjudicado = 'Si') <> 1
) AS p ON p.id_del_portafolio = c.proceso_de_compra;

-- consulta: Procesos por portafolio, y cuántos de ellos están adjudicados
SELECT procesos, adjudicados, count(*) AS portafolios
FROM (
    SELECT
        id_del_portafolio,
        count(*) AS procesos,
        count(*) FILTER (adjudicado = 'Si') AS adjudicados
    FROM procesos
    GROUP BY id_del_portafolio
)
GROUP BY ALL
ORDER BY procesos, adjudicados;

-- consulta: Contratos por portafolio
SELECT
    CASE
        WHEN contratos <= 5 THEN contratos::VARCHAR
        WHEN contratos <= 20 THEN '6 a 20'
        ELSE 'más de 20'
    END AS contratos_en_el_portafolio,
    count(*) AS portafolios,
    sum(contratos) AS contratos
FROM (SELECT proceso_de_compra, count(*) AS contratos FROM contratos GROUP BY proceso_de_compra)
GROUP BY ALL
ORDER BY min(contratos);

-- consulta: Contratos con adiciones, con modificaciones y con días adicionados
SELECT
    count(*) AS contratos,
    count(*) FILTER (
        EXISTS (SELECT 1 FROM adiciones AS a WHERE a.id_contrato = c.id_contrato)
    ) AS con_adiciones,
    count(*) FILTER (
        EXISTS (SELECT 1 FROM modificaciones AS m WHERE m.id_contrato = c.id_contrato)
    ) AS con_modificaciones,
    count(*) FILTER (dias_adicionados > 0) AS con_dias_adicionados
FROM contratos AS c;

-- consulta: Adición → modificación (identificador = identificador_modificacion)
SELECT
    (SELECT count(*) FROM adiciones) AS adiciones,
    (
        SELECT count(*) FROM adiciones AS a
        WHERE EXISTS (
            SELECT 1 FROM modificaciones AS m WHERE m.identificador_modificacion = a.identificador
        )
    ) AS adiciones_con_detalle,
    (SELECT count(*) FROM modificaciones) AS modificaciones,
    (
        SELECT count(*) FROM modificaciones AS m
        WHERE EXISTS (
            SELECT 1 FROM adiciones AS a WHERE a.identificador = m.identificador_modificacion
        )
    ) AS modificaciones_con_adicion,
    (
        SELECT count(*) FROM modificaciones AS m
        JOIN adiciones AS a ON a.identificador = m.identificador_modificacion
        WHERE a.id_contrato <> m.id_contrato
    ) AS de_otro_contrato;

-- consulta: Contrato → proveedor, por código de la plataforma
SELECT
    count(*) AS contratos,
    count(codigo_proveedor) AS con_codigo,
    count(*) FILTER (
        EXISTS (SELECT 1 FROM proveedores AS p WHERE p.codigo = c.codigo_proveedor)
    ) AS por_codigo
FROM contratos AS c;

-- consulta: Contratos con NIT cuyo proveedor figura como persona natural en el registro
-- Un NIT no basta para saber que el proveedor es una persona jurídica.
SELECT
    p.tipo_empresa,
    count(DISTINCT c.id_contrato) AS contratos,
    count(DISTINCT c.codigo_proveedor) AS codigos
FROM contratos AS c
JOIN (SELECT DISTINCT codigo, tipo_empresa FROM proveedores) AS p ON p.codigo = c.codigo_proveedor
WHERE c.tipodocproveedor = 'NIT' AND p.tipo_empresa ILIKE 'persona natural%'
GROUP BY p.tipo_empresa
ORDER BY contratos DESC, p.tipo_empresa;

-- consulta: Contratos cuyo proveedor no aparece en el registro, por tipo de documento
SELECT tipodocproveedor, count(*) AS contratos
FROM contratos AS c
WHERE NOT EXISTS (SELECT 1 FROM proveedores AS p WHERE p.codigo = c.codigo_proveedor)
GROUP BY tipodocproveedor
ORDER BY contratos DESC, tipodocproveedor;
