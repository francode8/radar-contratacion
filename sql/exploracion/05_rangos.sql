-- 05 · Rangos: valores y fechas fuera de lo esperable.

-- consulta: Percentiles del valor del contrato
SELECT
    count(valor_del_contrato) AS con_valor,
    min(valor_del_contrato) AS minimo,
    quantile_cont(valor_del_contrato, 0.01) AS p01,
    quantile_cont(valor_del_contrato, 0.5) AS p50,
    quantile_cont(valor_del_contrato, 0.99) AS p99,
    quantile_cont(valor_del_contrato, 0.999) AS p999,
    max(valor_del_contrato) AS maximo
FROM contratos;

-- consulta: Contratos con valor ≤ 0 o de $100 mil millones o más
SELECT
    CASE WHEN valor_del_contrato <= 0 THEN 'valor ≤ 0' ELSE 'valor ≥ $100 mil millones' END AS rango,
    modalidad_de_contratacion,
    tipo_de_contrato,
    count(*) AS contratos,
    sum(valor_del_contrato) AS valor_total
FROM contratos
WHERE valor_del_contrato <= 0 OR valor_del_contrato >= 100000000000
GROUP BY ALL
ORDER BY rango, contratos DESC, modalidad_de_contratacion, tipo_de_contrato;

-- consulta: Fechas mínima y máxima por columna, y cuántas caen fuera de [2015, hoy + 10 años]
WITH largo AS (
    SELECT 'contratos' AS tabla, columna, valor
    FROM (
        FROM (
            SELECT
                fecha_de_firma, fecha_de_inicio_del_contrato, fecha_de_fin_del_contrato,
                ultima_actualizacion, fecha_inicio_liquidacion, fecha_fin_liquidacion
            FROM contratos
        )
        UNPIVOT (valor FOR columna IN (COLUMNS(*)))
    )
    UNION ALL SELECT 'procesos', columna, valor
    FROM (
        FROM (
            SELECT
                fecha_de_publicacion_del, fecha_de_ultima_publicaci, fecha_de_recepcion_de,
                fecha_de_apertura_de_respuesta, fecha_de_apertura_efectiva, fecha_adjudicacion
            FROM procesos
        )
        UNPIVOT (valor FOR columna IN (COLUMNS(*)))
    )
    UNION ALL SELECT 'adiciones', 'fecharegistro', fecharegistro
    FROM adiciones WHERE fecharegistro IS NOT NULL
    UNION ALL SELECT 'modificaciones', columna, valor
    FROM (
        FROM (
            SELECT
                fecha_de_aprobacion, fecha_creacion, fecha_de_carga,
                fecha_inicio_contrato, fecha_fin_contrato, fecha_version
            FROM modificaciones
        )
        UNPIVOT (valor FOR columna IN (COLUMNS(*)))
    )
    UNION ALL SELECT 'proveedores', 'fecha_creacion', fecha_creacion
    FROM proveedores WHERE fecha_creacion IS NOT NULL
)
SELECT
    tabla,
    columna,
    count(*) AS con_fecha,
    min(valor) AS minima,
    max(valor) AS maxima,
    count(*) FILTER (
        valor < TIMESTAMP '2015-01-01' OR valor > current_date + INTERVAL 10 YEAR
    ) AS fuera_de_rango
FROM largo
GROUP BY tabla, columna
ORDER BY tabla, columna;

-- consulta: Contratos con fechas en un orden imposible o raro
SELECT
    count(*) AS contratos,
    count(*) FILTER (fecha_de_fin_del_contrato < fecha_de_inicio_del_contrato) AS fin_antes_del_inicio,
    count(*) FILTER (fecha_de_inicio_del_contrato::DATE < fecha_de_firma::DATE) AS inicio_antes_de_la_firma,
    count(*) FILTER (fecha_de_firma > ultima_actualizacion) AS firma_despues_de_ultima_actualizacion
FROM contratos;

-- consulta: Distribución de los días adicionados
SELECT
    CASE
        WHEN dias_adicionados IS NULL THEN 'sin dato'
        WHEN dias_adicionados < 0 THEN 'negativo'
        WHEN dias_adicionados = 0 THEN '0'
        WHEN dias_adicionados <= 30 THEN '1 a 30'
        WHEN dias_adicionados <= 90 THEN '31 a 90'
        WHEN dias_adicionados <= 180 THEN '91 a 180'
        WHEN dias_adicionados <= 365 THEN '181 a 365'
        ELSE 'más de 365'
    END AS rango,
    count(*) AS contratos,
    min(dias_adicionados) AS minimo,
    max(dias_adicionados) AS maximo
FROM contratos
GROUP BY rango
ORDER BY min(coalesce(dias_adicionados, -1000000));
