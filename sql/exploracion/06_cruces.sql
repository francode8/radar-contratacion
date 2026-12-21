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

-- consulta: Contrato → proveedor, por código y por documento
SELECT
    count(*) AS contratos,
    count(codigo_proveedor) AS con_codigo,
    count(*) FILTER (
        EXISTS (SELECT 1 FROM proveedores AS p WHERE p.codigo = c.codigo_proveedor)
    ) AS por_codigo,
    count(*) FILTER (
        EXISTS (SELECT 1 FROM proveedores AS p WHERE p.nit = c.documento_proveedor)
    ) AS por_documento,
    count(*) FILTER (
        EXISTS (
            SELECT 1 FROM proveedores AS p
            WHERE p.codigo = c.codigo_proveedor AND p.nit = c.documento_proveedor
        )
    ) AS por_codigo_y_documento
FROM contratos AS c;

-- consulta: Contratos cuyo proveedor no aparece en el registro, por tipo de documento
SELECT tipodocproveedor, count(*) AS contratos
FROM contratos AS c
WHERE NOT EXISTS (SELECT 1 FROM proveedores AS p WHERE p.codigo = c.codigo_proveedor)
GROUP BY tipodocproveedor
ORDER BY contratos DESC, tipodocproveedor;
