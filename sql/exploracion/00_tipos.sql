-- 00 · Vistas tipadas sobre las tablas *_raw de la muestra.
--
-- La muestra guarda todo como texto. Aquí cada columna recibe su tipo con cuatro macros, para que
-- cada conversión se defina una sola vez y las vistas y los controles usen la misma:
--   texto(x)  recorta espacios; el texto vacío queda nulo.
--   monto(x)  DECIMAL(18, 2): pesos con centavos.
--   fecha(x)  TIMESTAMP. La fuente trae milisegundos y no dice la zona horaria.
--   entero(x) BIGINT, solo si el valor es entero: DuckDB redondearía «30.5» a 31 sin avisar.
-- Lo que no convierte (por ejemplo «No Definido» en una fecha) queda nulo, y se cuenta abajo.
-- Los identificadores que la API publica como número (nit_entidad, codigo_entidad) se quedan
-- como texto: son códigos, no cantidades.
-- Todo es TEMP: vive en la conexión de `make perfil` y nunca modifica la muestra.

-- consulta: Macros de conversión
CREATE OR REPLACE TEMP MACRO texto(x) AS NULLIF(trim(x), '');
CREATE OR REPLACE TEMP MACRO monto(x) AS TRY_CAST(trim(x) AS DECIMAL(18, 2));
CREATE OR REPLACE TEMP MACRO fecha(x) AS TRY_CAST(trim(x) AS TIMESTAMP);
CREATE OR REPLACE TEMP MACRO entero(x) AS (
    CASE
        WHEN TRY_CAST(trim(x) AS DECIMAL(38, 6)) = trunc(TRY_CAST(trim(x) AS DECIMAL(38, 6)))
            THEN TRY_CAST(trim(x) AS DECIMAL(38, 6))::BIGINT
    END
);

-- consulta: Vista tipada de contratos
CREATE OR REPLACE TEMP VIEW contratos AS
SELECT * REPLACE (
    fecha(fecha_de_firma) AS fecha_de_firma,
    fecha(fecha_de_inicio_del_contrato) AS fecha_de_inicio_del_contrato,
    fecha(fecha_de_fin_del_contrato) AS fecha_de_fin_del_contrato,
    fecha(ultima_actualizacion) AS ultima_actualizacion,
    fecha(fecha_inicio_liquidacion) AS fecha_inicio_liquidacion,
    fecha(fecha_fin_liquidacion) AS fecha_fin_liquidacion,
    monto(valor_del_contrato) AS valor_del_contrato,
    monto(valor_de_pago_adelantado) AS valor_de_pago_adelantado,
    monto(valor_facturado) AS valor_facturado,
    monto(valor_pendiente_de_pago) AS valor_pendiente_de_pago,
    monto(valor_pagado) AS valor_pagado,
    monto(valor_pendiente_de_ejecucion) AS valor_pendiente_de_ejecucion,
    entero(dias_adicionados) AS dias_adicionados
)
FROM (SELECT texto(COLUMNS(*)) FROM contratos_raw);

-- consulta: Vista tipada de procesos
CREATE OR REPLACE TEMP VIEW procesos AS
SELECT * REPLACE (
    fecha(fecha_de_publicacion_del) AS fecha_de_publicacion_del,
    fecha(fecha_de_ultima_publicaci) AS fecha_de_ultima_publicaci,
    fecha(fecha_de_recepcion_de) AS fecha_de_recepcion_de,
    fecha(fecha_de_apertura_de_respuesta) AS fecha_de_apertura_de_respuesta,
    fecha(fecha_de_apertura_efectiva) AS fecha_de_apertura_efectiva,
    fecha(fecha_adjudicacion) AS fecha_adjudicacion,
    monto(precio_base) AS precio_base,
    monto(valor_total_adjudicacion) AS valor_total_adjudicacion,
    entero(duracion) AS duracion,
    entero(proveedores_invitados) AS proveedores_invitados,
    entero(proveedores_con_invitacion) AS proveedores_con_invitacion,
    entero(proveedores_que_manifestaron) AS proveedores_que_manifestaron,
    entero(respuestas_al_procedimiento) AS respuestas_al_procedimiento,
    entero(respuestas_externas) AS respuestas_externas,
    entero(conteo_de_respuestas_a_ofertas) AS conteo_de_respuestas_a_ofertas,
    entero(proveedores_unicos_con) AS proveedores_unicos_con,
    entero(numero_de_lotes) AS numero_de_lotes
)
FROM (SELECT texto(COLUMNS(*)) FROM procesos_raw);

-- consulta: Vista tipada de adiciones
CREATE OR REPLACE TEMP VIEW adiciones AS
SELECT * REPLACE (fecha(fecharegistro) AS fecharegistro)
FROM (SELECT texto(COLUMNS(*)) FROM adiciones_raw);

-- consulta: Vista tipada de modificaciones
CREATE OR REPLACE TEMP VIEW modificaciones AS
SELECT * REPLACE (
    fecha(fecha_de_aprobacion) AS fecha_de_aprobacion,
    fecha(fecha_creacion) AS fecha_creacion,
    fecha(fecha_de_carga) AS fecha_de_carga,
    fecha(fecha_inicio_contrato) AS fecha_inicio_contrato,
    fecha(fecha_fin_contrato) AS fecha_fin_contrato,
    fecha(fecha_version) AS fecha_version,
    entero(dias_extendidos) AS dias_extendidos,
    monto(valor_modificacion) AS valor_modificacion,
    entero(version_anterior_del_contrato) AS version_anterior_del_contrato,
    entero(numero_version) AS numero_version
)
FROM (SELECT texto(COLUMNS(*)) FROM modificaciones_raw);

-- consulta: Vista tipada de proveedores
CREATE OR REPLACE TEMP VIEW proveedores AS
SELECT * REPLACE (fecha(fecha_creacion) AS fecha_creacion)
FROM (SELECT texto(COLUMNS(*)) FROM proveedores_raw);

-- consulta: Columnas que cambian de tipo
SELECT table_name AS tabla, column_name AS columna, data_type AS tipo
FROM duckdb_columns()
WHERE database_name = 'temp' AND data_type <> 'VARCHAR'
ORDER BY tabla, column_index;

-- consulta: Valores que no convierten, por columna
-- Se compara cuántos valores no nulos hay en *_raw y en la vista: la diferencia es lo que la
-- macro dejó nulo. En una columna de texto solo cuenta lo que era puro espacio en blanco.
WITH crudo AS (
    SELECT 'contratos' AS tabla, columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM contratos_raw) ON COLUMNS(*) INTO NAME columna VALUE n)
    UNION ALL SELECT 'procesos', columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM procesos_raw) ON COLUMNS(*) INTO NAME columna VALUE n)
    UNION ALL SELECT 'adiciones', columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM adiciones_raw) ON COLUMNS(*) INTO NAME columna VALUE n)
    UNION ALL SELECT 'modificaciones', columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM modificaciones_raw) ON COLUMNS(*) INTO NAME columna VALUE n)
    UNION ALL SELECT 'proveedores', columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM proveedores_raw) ON COLUMNS(*) INTO NAME columna VALUE n)
),
tipado AS (
    SELECT 'contratos' AS tabla, columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM contratos) ON COLUMNS(*) INTO NAME columna VALUE n)
    UNION ALL SELECT 'procesos', columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM procesos) ON COLUMNS(*) INTO NAME columna VALUE n)
    UNION ALL SELECT 'adiciones', columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM adiciones) ON COLUMNS(*) INTO NAME columna VALUE n)
    UNION ALL SELECT 'modificaciones', columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM modificaciones) ON COLUMNS(*) INTO NAME columna VALUE n)
    UNION ALL SELECT 'proveedores', columna, n FROM (
        UNPIVOT (SELECT count(COLUMNS(*)) FROM proveedores) ON COLUMNS(*) INTO NAME columna VALUE n)
),
tipos AS (
    SELECT table_name AS tabla, column_name AS columna, data_type AS tipo
    FROM duckdb_columns()
    WHERE database_name = 'temp'
)
SELECT
    tabla,
    columna,
    tipo,
    crudo.n AS con_valor,
    crudo.n - tipado.n AS no_convierten,
    round(100.0 * (crudo.n - tipado.n) / crudo.n, 2) AS pct_no_convierten
FROM crudo
JOIN tipado USING (tabla, columna)
JOIN tipos USING (tabla, columna)
WHERE tipado.n < crudo.n
ORDER BY no_convierten DESC, tabla, columna;

-- consulta: Ejemplos de valores que no convierten (columnas que no son texto)
WITH tipos AS (
    SELECT table_name AS tabla, column_name AS columna, data_type AS tipo
    FROM duckdb_columns()
    WHERE database_name = 'temp' AND data_type <> 'VARCHAR'
),
largo AS (
    SELECT 'contratos' AS tabla, columna, valor
    FROM (FROM contratos_raw UNPIVOT (valor FOR columna IN (COLUMNS(*))))
    UNION ALL SELECT 'procesos', columna, valor
    FROM (FROM procesos_raw UNPIVOT (valor FOR columna IN (COLUMNS(*))))
    UNION ALL SELECT 'adiciones', columna, valor
    FROM (FROM adiciones_raw UNPIVOT (valor FOR columna IN (COLUMNS(*))))
    UNION ALL SELECT 'modificaciones', columna, valor
    FROM (FROM modificaciones_raw UNPIVOT (valor FOR columna IN (COLUMNS(*))))
    UNION ALL SELECT 'proveedores', columna, valor
    FROM (FROM proveedores_raw UNPIVOT (valor FOR columna IN (COLUMNS(*))))
)
SELECT tabla, columna, tipo, valor, count(*) AS veces
FROM largo
JOIN tipos USING (tabla, columna)
WHERE CASE
    WHEN tipo LIKE 'DECIMAL%' THEN monto(valor) IS NULL
    WHEN tipo = 'TIMESTAMP' THEN fecha(valor) IS NULL
    WHEN tipo = 'BIGINT' THEN entero(valor) IS NULL
END
GROUP BY ALL
ORDER BY veces DESC, tabla, columna, valor
LIMIT 50;
