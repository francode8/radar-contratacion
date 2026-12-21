-- 04 · Dominios: los valores de las columnas categóricas y su frecuencia (hasta 25 por columna).

-- consulta: Dominios de contratos
SELECT
    columna,
    valor,
    count(*) AS filas,
    round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY columna), 2) AS pct
FROM (
    FROM (
        SELECT
            modalidad_de_contratacion, tipo_de_contrato, estado_contrato, tipodocproveedor,
            orden, sector, rama, entidad_centralizada, es_grupo, es_pyme,
            habilita_pago_adelantado, liquidaci_n, el_contrato_puede_ser_prorrogado,
            origen_de_los_recursos
        FROM contratos
    )
    UNPIVOT INCLUDE NULLS (valor FOR columna IN (COLUMNS(*)))
)
GROUP BY columna, valor
QUALIFY row_number() OVER (PARTITION BY columna ORDER BY count(*) DESC, valor) <= 25
ORDER BY columna, filas DESC, valor;

-- consulta: Justificación de la modalidad (contratos)
SELECT modalidad_de_contratacion, justificacion_modalidad_de, count(*) AS contratos
FROM contratos
GROUP BY ALL
ORDER BY contratos DESC, modalidad_de_contratacion, justificacion_modalidad_de
LIMIT 40;

-- consulta: Forma de la duración del contrato (los números se cambian por N)
SELECT regexp_replace(duraci_n_del_contrato, '[0-9]+', 'N', 'g') AS forma, count(*) AS contratos
FROM contratos
GROUP BY forma
ORDER BY contratos DESC, forma;

-- consulta: Dominios de procesos
SELECT
    columna,
    valor,
    count(*) AS filas,
    round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY columna), 2) AS pct
FROM (
    FROM (
        SELECT
            fase, estado_del_procedimiento, estado_resumen, adjudicado,
            modalidad_de_contratacion, tipo_de_contrato, subtipo_de_contrato, unidad_de_duracion
        FROM procesos
    )
    UNPIVOT INCLUDE NULLS (valor FOR columna IN (COLUMNS(*)))
)
GROUP BY columna, valor
QUALIFY row_number() OVER (PARTITION BY columna ORDER BY count(*) DESC, valor) <= 25
ORDER BY columna, filas DESC, valor;

-- consulta: Tipo de las adiciones
SELECT tipo, count(*) AS adiciones, round(100.0 * count(*) / sum(count(*)) OVER (), 2) AS pct
FROM adiciones
GROUP BY tipo
ORDER BY adiciones DESC, tipo;

-- consulta: Estado y fuente de las modificaciones
SELECT
    estado_modificacion,
    fuente_del_registro,
    count(*) AS modificaciones,
    count(fecha_de_aprobacion) AS con_fecha_de_aprobacion
FROM modificaciones
GROUP BY ALL
ORDER BY modificaciones DESC, estado_modificacion;

-- consulta: Dominios de proveedores
SELECT
    columna,
    valor,
    count(*) AS filas,
    round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY columna), 2) AS pct
FROM (
    FROM (
        SELECT
            tipo_empresa, es_entidad, es_grupo, esta_activa, espyme, tama_o_entidad,
            pais, departamento
        FROM proveedores
    )
    UNPIVOT INCLUDE NULLS (valor FOR columna IN (COLUMNS(*)))
)
GROUP BY columna, valor
QUALIFY row_number() OVER (PARTITION BY columna ORDER BY count(*) DESC, valor) <= 25
ORDER BY columna, filas DESC, valor;
