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
-- Las reglas que usan varios archivos también se definen aquí una sola vez:
--   relleno(x)                  el texto ocupa el lugar de un dato ausente («No Definido»…).
--   documento_valido(tipo, doc) el documento del proveedor tiene forma de documento.
--   aviso(url)                  el aviso (noticeUID) de una URL de SECOP II.
--   contrato_proceso            el proceso de cada contrato, por portafolio y aviso.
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

-- consulta: Macros de reglas
-- «No Provisto» es el relleno de proveedores.departamento.
CREATE OR REPLACE TEMP MACRO relleno(x) AS
    lower(trim(x)) IN ('no definido', 'no provisto', 'sin descripción');
-- Válido: empieza con un dígito y solo trae dígitos, puntos y guiones, y su tipo no es
-- «No Definido». Un tipo vacío no invalida el documento.
CREATE OR REPLACE TEMP MACRO documento_valido(tipo, documento) AS (
    regexp_full_match(coalesce(documento, ''), '[0-9][0-9.\-]*')
    AND lower(coalesce(tipo, '')) <> 'no definido'
);
-- La URL del contrato y la del proceso tienen formas distintas, pero comparten el aviso. Sin
-- aviso queda nulo, para que dos URL sin aviso no parezcan iguales.
CREATE OR REPLACE TEMP MACRO aviso(url) AS
    NULLIF(regexp_extract(url, '[?&]noticeUID=([^&"]+)', 1, 'i'), '');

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
    entero(respuestas_al_procedimiento) AS respuestas_al_procedimiento,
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

-- consulta: Vista del cruce contrato → proceso
-- Un portafolio puede tener varios procesos (uno cancelado y otro seleccionado, por ejemplo), y
-- escoger el adjudicado no siempre resuelve. El contrato se une al proceso de su portafolio que
-- comparte su aviso. Si ninguno lo comparte y el portafolio tiene un solo proceso, se une a ese.
-- Lo demás queda «ambiguo» (varios candidatos) o «sin proceso», y no se une a nada.
CREATE OR REPLACE TEMP VIEW contrato_proceso AS
WITH candidatos AS (
    SELECT
        c.id_contrato,
        p.id_del_proceso,
        coalesce(aviso(c.urlproceso) = aviso(p.urlproceso), false) AS mismo_aviso
    FROM contratos AS c
    JOIN procesos AS p ON p.id_del_portafolio = c.proceso_de_compra
),
por_contrato AS (
    SELECT
        id_contrato,
        count(DISTINCT id_del_proceso) FILTER (mismo_aviso) AS con_el_aviso,
        count(DISTINCT id_del_proceso) AS en_el_portafolio,
        min(id_del_proceso) FILTER (mismo_aviso) AS proceso_del_aviso,
        min(id_del_proceso) AS proceso_unico
    FROM candidatos
    GROUP BY id_contrato
)
SELECT
    c.id_contrato,
    CASE
        WHEN p.con_el_aviso = 1 THEN p.proceso_del_aviso
        WHEN p.con_el_aviso = 0 AND p.en_el_portafolio = 1 THEN p.proceso_unico
    END AS id_del_proceso,
    CASE
        WHEN p.id_contrato IS NULL THEN 'sin proceso'
        WHEN p.con_el_aviso = 1 THEN 'por aviso'
        WHEN p.con_el_aviso = 0 AND p.en_el_portafolio = 1 THEN 'por proceso único'
        ELSE 'ambiguo'
    END AS cruce
FROM contratos AS c
LEFT JOIN por_contrato AS p USING (id_contrato);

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
