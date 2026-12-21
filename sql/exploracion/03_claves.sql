-- 03 · Unicidad de las claves. Los duplicados se muestran solo con sus IDs.

-- consulta: Unicidad de las claves
SELECT tabla, clave, filas, con_valor, distintos, con_valor - distintos AS repetidos
FROM (
    SELECT
        'contratos' AS tabla, 'id_contrato' AS clave, count(*) AS filas,
        count(id_contrato) AS con_valor, count(DISTINCT id_contrato) AS distintos
    FROM contratos
    UNION ALL SELECT
        'procesos', 'id_del_proceso', count(*),
        count(id_del_proceso), count(DISTINCT id_del_proceso)
    FROM procesos
    UNION ALL SELECT
        'adiciones', 'identificador', count(*),
        count(identificador), count(DISTINCT identificador)
    FROM adiciones
    UNION ALL SELECT
        'modificaciones', 'identificador', count(*),
        count(identificador), count(DISTINCT identificador)
    FROM modificaciones
    UNION ALL SELECT
        'modificaciones', 'identificador_modificacion', count(*),
        count(identificador_modificacion), count(DISTINCT identificador_modificacion)
    FROM modificaciones
    UNION ALL SELECT
        'proveedores', 'codigo', count(*),
        count(codigo), count(DISTINCT codigo)
    FROM proveedores
)
ORDER BY tabla, clave;

-- consulta: Claves repetidas (hasta 50)
SELECT tabla, clave, valor, veces
FROM (
    SELECT 'contratos' AS tabla, 'id_contrato' AS clave, id_contrato AS valor, count(*) AS veces
    FROM contratos GROUP BY id_contrato HAVING count(*) > 1
    UNION ALL SELECT 'procesos', 'id_del_proceso', id_del_proceso, count(*)
    FROM procesos GROUP BY id_del_proceso HAVING count(*) > 1
    UNION ALL SELECT 'adiciones', 'identificador', identificador, count(*)
    FROM adiciones GROUP BY identificador HAVING count(*) > 1
    UNION ALL SELECT 'modificaciones', 'identificador', identificador, count(*)
    FROM modificaciones GROUP BY identificador HAVING count(*) > 1
    UNION ALL SELECT 'proveedores', 'codigo', codigo, count(*)
    FROM proveedores GROUP BY codigo HAVING count(*) > 1
)
ORDER BY veces DESC, tabla, valor
LIMIT 50;

-- consulta: Documentos de proveedor con más de un código (solo conteos: puede ser una cédula)
SELECT count(*) AS documentos_con_varios_codigos, coalesce(sum(codigos), 0) AS codigos
FROM (
    SELECT documento_proveedor, count(DISTINCT codigo_proveedor) AS codigos
    FROM contratos
    WHERE documento_proveedor IS NOT NULL AND lower(documento_proveedor) <> 'no definido'
    GROUP BY documento_proveedor
    HAVING count(DISTINCT codigo_proveedor) > 1
);
