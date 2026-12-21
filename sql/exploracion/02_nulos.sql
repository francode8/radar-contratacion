-- 02 · Nulos y valores de relleno por columna, sobre las tablas crudas (*_raw).
--
-- «Relleno» es un texto que ocupa el lugar de un dato ausente: «No Definido» (con cualquier
-- mayúscula), «No Provisto» o «Sin Descripción»; lo define la macro relleno() de 00_tipos.sql.
-- Ojo: al cargar, DuckDB lee el texto vacío ("") como nulo, así que pct_vacio solo cuenta lo que
-- era puro espacio en blanco. Las columnas siguen el orden de la lista blanca.

-- consulta: Nulos, vacíos y relleno por columna
WITH largo AS (
    SELECT 'contratos' AS tabla, columna, valor
    FROM (FROM contratos_raw UNPIVOT INCLUDE NULLS (valor FOR columna IN (COLUMNS(*))))
    UNION ALL SELECT 'procesos', columna, valor
    FROM (FROM procesos_raw UNPIVOT INCLUDE NULLS (valor FOR columna IN (COLUMNS(*))))
    UNION ALL SELECT 'adiciones', columna, valor
    FROM (FROM adiciones_raw UNPIVOT INCLUDE NULLS (valor FOR columna IN (COLUMNS(*))))
    UNION ALL SELECT 'modificaciones', columna, valor
    FROM (FROM modificaciones_raw UNPIVOT INCLUDE NULLS (valor FOR columna IN (COLUMNS(*))))
    UNION ALL SELECT 'proveedores', columna, valor
    FROM (FROM proveedores_raw UNPIVOT INCLUDE NULLS (valor FOR columna IN (COLUMNS(*))))
),
orden AS (
    SELECT
        replace(table_name, '_raw', '') AS tabla,
        column_name AS columna,
        column_index AS posicion
    FROM duckdb_columns()
    WHERE ends_with(table_name, '_raw')
)
SELECT
    tabla,
    columna,
    count(*) AS filas,
    round(100.0 * count(*) FILTER (valor IS NULL) / count(*), 2) AS pct_nulo,
    round(100.0 * count(*) FILTER (trim(valor) = '') / count(*), 2) AS pct_vacio,
    round(100.0 * count(*) FILTER (relleno(valor)) / count(*), 2) AS pct_relleno,
    count(DISTINCT valor) AS distintos
FROM largo
JOIN orden USING (tabla, columna)
GROUP BY tabla, columna, posicion
ORDER BY tabla, posicion;
