-- 01 · Volumen de la muestra: cuántas filas hay y cómo se reparten.

-- consulta: Filas por tabla
SELECT 'contratos' AS tabla, count(*) AS filas FROM contratos
UNION ALL SELECT 'procesos', count(*) FROM procesos
UNION ALL SELECT 'adiciones', count(*) FROM adiciones
UNION ALL SELECT 'modificaciones', count(*) FROM modificaciones
UNION ALL SELECT 'proveedores', count(*) FROM proveedores;

-- consulta: Contratos por mes de firma
SELECT
    strftime(fecha_de_firma, '%Y-%m') AS mes,
    count(*) AS contratos,
    sum(valor_del_contrato) AS valor_total
FROM contratos
GROUP BY mes
ORDER BY mes;

-- consulta: Entidades, proveedores y portafolios distintos
SELECT
    count(DISTINCT codigo_entidad) AS entidades_por_codigo,
    count(DISTINCT nit_entidad) AS entidades_por_nit,
    count(DISTINCT nombre_entidad) AS entidades_por_nombre,
    count(DISTINCT codigo_proveedor) AS proveedores_por_codigo,
    count(DISTINCT documento_proveedor) AS proveedores_por_documento,
    count(DISTINCT proceso_de_compra) AS portafolios
FROM contratos;

-- consulta: Contratos por ciudad de la entidad
SELECT
    ciudad,
    count(*) AS contratos,
    round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS pct
FROM contratos
GROUP BY ciudad
ORDER BY contratos DESC, ciudad;

-- consulta: Las 20 entidades con más contratos
SELECT nombre_entidad, count(*) AS contratos, sum(valor_del_contrato) AS valor_total
FROM contratos
GROUP BY nombre_entidad
ORDER BY contratos DESC, nombre_entidad
LIMIT 20;
