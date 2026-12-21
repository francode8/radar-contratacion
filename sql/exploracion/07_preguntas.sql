-- 07 · Preguntas abiertas sobre la fuente. Cada consulta junta la evidencia de una respuesta.
--
-- Sobre la hora: las fechas de modificaciones parecen venir en UTC y las de contratos en hora
-- de Colombia (UTC−5). La consulta (c) lo pone a prueba; las demás corren 5 horas las fechas de
-- modificaciones antes de compararlas con las del contrato.

-- consulta: Vista auxiliar: contratos con su valor adjudicado
-- Solo portafolios con un único contrato y un único proceso adjudicado: así el valor adjudicado
-- corresponde a ese contrato y a ningún otro.
CREATE OR REPLACE TEMP VIEW contrato_adjudicado AS
WITH proceso_unico AS (
    SELECT
        id_del_portafolio AS proceso_de_compra,
        any_value(valor_total_adjudicacion) AS valor_adjudicado
    FROM procesos
    WHERE adjudicado = 'Si'
    GROUP BY id_del_portafolio
    HAVING count(*) = 1
),
contrato_unico AS (
    SELECT proceso_de_compra FROM contratos GROUP BY proceso_de_compra HAVING count(*) = 1
)
SELECT c.id_contrato, c.valor_del_contrato, p.valor_adjudicado
FROM contratos AS c
JOIN contrato_unico USING (proceso_de_compra)
JOIN proceso_unico AS p USING (proceso_de_compra);

-- consulta: (a) Valor del contrato frente al valor adjudicado, según tenga adición en valor
SELECT
    CASE WHEN a.id_contrato IS NULL THEN 'sin adición en valor' ELSE 'con adición en valor' END
        AS grupo,
    count(*) AS contratos,
    count(*) FILTER (ca.valor_del_contrato = ca.valor_adjudicado) AS igual_al_adjudicado,
    count(*) FILTER (ca.valor_del_contrato > ca.valor_adjudicado) AS mayor,
    count(*) FILTER (ca.valor_del_contrato < ca.valor_adjudicado) AS menor,
    round(median(ca.valor_del_contrato / NULLIF(ca.valor_adjudicado, 0)), 4)
        AS mediana_contrato_sobre_adjudicado
FROM contrato_adjudicado AS ca
LEFT JOIN (SELECT DISTINCT id_contrato FROM adiciones WHERE tipo = 'Adicion en el valor') AS a
    USING (id_contrato)
GROUP BY grupo
ORDER BY grupo;

-- consulta: (b) valor_modificacion de la última modificación publicada frente al valor del contrato
SELECT
    count(*) AS contratos_con_modificacion_publicada,
    count(*) FILTER (u.valor = c.valor_del_contrato) AS igual_al_valor_del_contrato,
    count(*) FILTER (u.valor < c.valor_del_contrato) AS menor,
    count(*) FILTER (u.valor > c.valor_del_contrato) AS mayor
FROM (
    SELECT id_contrato, arg_max(valor_modificacion, fecha_de_aprobacion) AS valor
    FROM modificaciones
    WHERE estado_modificacion = 'Publicado'
    GROUP BY id_contrato
) AS u
JOIN contratos AS c USING (id_contrato);

-- consulta: (b) Con una sola adición en valor: ¿valor_modificacion es la diferencia o el total?
SELECT
    count(*) AS contratos,
    count(*) FILTER (
        m.valor_modificacion = ca.valor_del_contrato - ca.valor_adjudicado
    ) AS igual_a_contrato_menos_adjudicado,
    count(*) FILTER (m.valor_modificacion = ca.valor_del_contrato) AS igual_al_valor_del_contrato,
    count(*) FILTER (m.valor_modificacion = ca.valor_adjudicado) AS igual_al_adjudicado
FROM (
    SELECT m.id_contrato, any_value(m.valor_modificacion) AS valor_modificacion
    FROM modificaciones AS m
    JOIN adiciones AS a ON a.identificador = m.identificador_modificacion
    WHERE a.tipo = 'Adicion en el valor' AND m.estado_modificacion = 'Publicado'
    GROUP BY m.id_contrato
    HAVING count(*) = 1
) AS m
JOIN contrato_adjudicado AS ca USING (id_contrato);

-- consulta: (b) valor_modificacion frente al valor del contrato, por tipo de adición
SELECT
    a.tipo,
    count(*) AS modificaciones,
    count(*) FILTER (m.valor_modificacion = c.valor_del_contrato) AS igual_al_valor_del_contrato,
    count(*) FILTER (m.valor_modificacion <= 1) AS menor_o_igual_a_1,
    count(*) FILTER (m.dias_extendidos > 0) AS con_dias_extendidos
FROM modificaciones AS m
JOIN adiciones AS a ON a.identificador = m.identificador_modificacion
JOIN contratos AS c ON c.id_contrato = m.id_contrato
GROUP BY a.tipo
ORDER BY modificaciones DESC, a.tipo;

-- consulta: Vista auxiliar: aumentos y reducciones entre versiones publicadas
-- Como valor_modificacion es el total del contrato en cada versión, cada cambio es la diferencia
-- con la versión publicada anterior: en orden de aprobación y, si empatan, de numero_version.
-- La variación neta (última − primera) no basta para R01: una reducción esconde una adición
-- anterior. El valor antes de la primera versión no está en modificaciones: estimarlo es una
-- decisión de la F5.
CREATE OR REPLACE TEMP VIEW cambios_de_valor AS
WITH cambios AS (
    SELECT
        id_contrato,
        valor_modificacion - lag(valor_modificacion) OVER (
            PARTITION BY id_contrato
            ORDER BY fecha_de_aprobacion, numero_version, identificador
        ) AS cambio
    FROM modificaciones
    WHERE estado_modificacion = 'Publicado' AND valor_modificacion IS NOT NULL
)
SELECT
    id_contrato,
    count(*) AS versiones_publicadas,
    coalesce(sum(cambio) FILTER (cambio > 0), 0) AS aumento_acumulado,
    coalesce(-sum(cambio) FILTER (cambio < 0), 0) AS reduccion_acumulada,
    coalesce(sum(cambio), 0) AS variacion_neta
FROM cambios
GROUP BY id_contrato;

-- consulta: (b) Aumentos y reducciones entre versiones publicadas
SELECT
    count(*) AS contratos_con_versiones_publicadas,
    count(*) FILTER (aumento_acumulado > 0) AS con_aumento,
    count(*) FILTER (reduccion_acumulada > 0) AS con_reduccion,
    count(*) FILTER (aumento_acumulado > 0 AND reduccion_acumulada > 0) AS con_aumento_y_reduccion,
    count(*) FILTER (aumento_acumulado > 0 AND variacion_neta <= 0)
        AS con_aumento_y_neta_cero_o_negativa
FROM cambios_de_valor;

-- consulta: (b) Contratos con aumentos y reducciones entre versiones publicadas
SELECT *
FROM cambios_de_valor
WHERE aumento_acumulado > 0 AND reduccion_acumulada > 0
ORDER BY id_contrato;

-- consulta: (c) Hora de firma de los contratos y de aprobación de las modificaciones
-- Si una columna está en UTC, el valle de la madrugada colombiana (0 a 5 h) cae de 5 a 10 h.
SELECT
    hora,
    count(*) FILTER (columna = 'fecha_de_firma') AS firmas,
    count(*) FILTER (columna = 'fecha_de_aprobacion') AS aprobaciones
FROM (
    SELECT hour(fecha_de_firma) AS hora, 'fecha_de_firma' AS columna FROM contratos
    UNION ALL
    SELECT hour(fecha_de_aprobacion), 'fecha_de_aprobacion' FROM modificaciones
)
WHERE hora IS NOT NULL
GROUP BY hora
ORDER BY hora;

-- consulta: (c) Horas más frecuentes en las fechas de fin
SELECT columna, hora, filas
FROM (
    SELECT
        'contratos.fecha_de_fin_del_contrato' AS columna,
        strftime(fecha_de_fin_del_contrato, '%H:%M:%S') AS hora,
        count(*) AS filas
    FROM contratos
    GROUP BY ALL
    UNION ALL
    SELECT
        'modificaciones.fecha_fin_contrato',
        strftime(fecha_fin_contrato, '%H:%M:%S'),
        count(*)
    FROM modificaciones
    GROUP BY ALL
)
QUALIFY row_number() OVER (PARTITION BY columna ORDER BY filas DESC, hora) <= 5
ORDER BY columna, filas DESC, hora;

-- consulta: (c) Fechas del contrato frente a las de su última modificación, con y sin correr 5 h
SELECT
    count(*) AS contratos_con_modificacion_publicada,
    count(*) FILTER (c.fecha_de_fin_del_contrato = u.fin) AS fin_igual,
    count(*) FILTER (c.fecha_de_fin_del_contrato = u.fin - INTERVAL 5 HOUR) AS fin_igual_menos_5h,
    count(*) FILTER (c.fecha_de_inicio_del_contrato = u.inicio) AS inicio_igual,
    count(*) FILTER (
        c.fecha_de_inicio_del_contrato = u.inicio - INTERVAL 5 HOUR
    ) AS inicio_igual_menos_5h
FROM (
    SELECT
        id_contrato,
        arg_max(fecha_fin_contrato, fecha_de_aprobacion) AS fin,
        arg_max(fecha_inicio_contrato, fecha_de_aprobacion) AS inicio
    FROM modificaciones
    WHERE estado_modificacion = 'Publicado'
    GROUP BY id_contrato
) AS u
JOIN contratos AS c USING (id_contrato);

-- consulta: (d) Respuestas en procesos adjudicados, por modalidad
-- competitiva_r03 marca las modalidades de la regla R03: licitación, selección abreviada,
-- concurso de méritos y mínima cuantía.
SELECT
    modalidad_de_contratacion,
    regexp_matches(
        lower(modalidad_de_contratacion), '^(licitaci|selecci|concurso|mínima cuant)'
    ) AS competitiva_r03,
    count(*) AS procesos,
    count(*) FILTER (respuestas_al_procedimiento = 0) AS cero_respuestas,
    count(*) FILTER (respuestas_al_procedimiento = 1) AS una_respuesta,
    count(*) FILTER (respuestas_al_procedimiento >= 2) AS dos_o_mas,
    count(*) FILTER (respuestas_al_procedimiento IS NULL) AS sin_dato,
    count(*) FILTER (proveedores_unicos_con = respuestas_al_procedimiento) AS unicos_igual_a_respuestas
FROM procesos
WHERE adjudicado = 'Si'
GROUP BY modalidad_de_contratacion
ORDER BY procesos DESC, modalidad_de_contratacion;

-- consulta: (e) ¿La fecha de fin del contrato incluye las prórrogas?
-- Si las incluye, coincide con la fecha de fin de la última modificación publicada (corrida 5 h).
SELECT
    CASE WHEN c.dias_adicionados > 0 THEN 'con días adicionados' ELSE 'sin días adicionados' END
        AS grupo,
    count(*) AS contratos_con_modificacion_publicada,
    count(*) FILTER (c.fecha_de_fin_del_contrato = u.fin_ultima) AS fin_igual_a_la_ultima,
    count(*) FILTER (c.fecha_de_fin_del_contrato = u.fin_primera) AS fin_igual_a_la_primera,
    count(*) FILTER (u.fin_ultima > u.fin_primera) AS la_ultima_extiende_a_la_primera
FROM (
    SELECT
        id_contrato,
        arg_max(fecha_fin_contrato, fecha_de_aprobacion) - INTERVAL 5 HOUR AS fin_ultima,
        arg_min(fecha_fin_contrato, fecha_de_aprobacion) - INTERVAL 5 HOUR AS fin_primera
    FROM modificaciones
    WHERE estado_modificacion = 'Publicado'
    GROUP BY id_contrato
) AS u
JOIN contratos AS c USING (id_contrato)
GROUP BY grupo
ORDER BY grupo;

-- consulta: (e) Duración de inicio a fin frente a la pactada, según tenga días adicionados
-- La duración pactada sale del texto «N Dia(s)», «N Mes(es)»… (un mes = 30 días, un año = 365).
-- «Hora(s)» no se convierte: ese contrato queda fuera.
WITH duracion AS (
    SELECT
        dias_adicionados,
        date_diff('day', fecha_de_inicio_del_contrato, fecha_de_fin_del_contrato) AS dias_inicio_a_fin,
        TRY_CAST(regexp_extract(duraci_n_del_contrato, '^\s*(\d+)', 1) AS INTEGER) * CASE
            WHEN duraci_n_del_contrato ILIKE '%d_a%' THEN 1
            WHEN duraci_n_del_contrato ILIKE '%semana%' THEN 7
            WHEN duraci_n_del_contrato ILIKE '%mes%' THEN 30
            WHEN duraci_n_del_contrato ILIKE '%año%' THEN 365
        END AS dias_pactados
    FROM contratos
)
SELECT
    CASE WHEN dias_adicionados > 0 THEN 'con días adicionados' ELSE 'sin días adicionados' END
        AS grupo,
    count(*) AS contratos,
    median(dias_inicio_a_fin - dias_pactados) AS mediana_fin_menos_pactado,
    count(*) FILTER (
        abs(dias_inicio_a_fin - dias_pactados) <= greatest(5, dias_pactados // 50)
    ) AS cerca_de_lo_pactado,
    count(*) FILTER (
        abs(dias_inicio_a_fin - dias_pactados - dias_adicionados) <= greatest(5, dias_pactados // 50)
    ) AS cerca_de_lo_pactado_mas_lo_adicionado
FROM duracion
WHERE dias_pactados IS NOT NULL AND dias_inicio_a_fin IS NOT NULL
GROUP BY grupo
ORDER BY grupo;

-- consulta: (e) Duración menos días adicionados, en contratos con duración en días
-- Si la duración ya trae la prórroga, restarle los días adicionados da un plazo inicial de 0 o
-- negativo: con ese plazo R02 no se puede calcular.
WITH duracion AS (
    SELECT
        TRY_CAST(regexp_extract(duraci_n_del_contrato, '^\s*(\d+)', 1) AS INTEGER)
            - dias_adicionados AS inicial
    FROM contratos
    WHERE dias_adicionados > 0 AND duraci_n_del_contrato ILIKE '%d_a%'
)
SELECT
    count(*) AS contratos,
    count(*) FILTER (inicial = 0) AS da_cero,
    count(*) FILTER (inicial < 0) AS da_negativo
FROM duracion
WHERE inicial IS NOT NULL;

-- consulta: (e) Unidades de duraci_n_del_contrato
SELECT
    regexp_replace(duraci_n_del_contrato, '^\s*\d+\s*', '') AS unidad,
    count(*) AS contratos,
    count(*) FILTER (dias_adicionados > 0) AS con_dias_adicionados
FROM contratos
GROUP BY ALL
ORDER BY contratos DESC, unidad;

-- consulta: (f) ¿ultima_actualizacion se mueve cuando se aprueba una modificación?
-- Evidencia para el ADR-003: si no se moviera, una carga incremental por esa columna se perdería
-- el cambio. SECOP II guarda la versión del contrato unas décimas de segundo antes de aprobar la
-- modificación, así que se compara con un minuto de holgura (y corriendo las 5 h de UTC).
SELECT
    count(*) AS contratos_con_modificacion_publicada,
    count(*) FILTER (c.ultima_actualizacion IS NULL) AS sin_ultima_actualizacion,
    count(*) FILTER (
        abs(epoch(c.ultima_actualizacion) - epoch(u.aprobada - INTERVAL 5 HOUR)) <= 60
    ) AS al_dia_con_la_ultima_aprobacion,
    count(*) FILTER (
        c.ultima_actualizacion > u.aprobada - INTERVAL 5 HOUR + INTERVAL 1 MINUTE
    ) AS actualizado_despues,
    count(*) FILTER (
        u.aprobada - INTERVAL 5 HOUR > c.ultima_actualizacion + INTERVAL 1 MINUTE
    ) AS aprobada_despues
FROM (
    SELECT id_contrato, max(fecha_de_aprobacion) AS aprobada
    FROM modificaciones
    WHERE estado_modificacion = 'Publicado'
    GROUP BY id_contrato
) AS u
JOIN contratos AS c USING (id_contrato);

-- consulta: (f) Contratos sin ultima_actualizacion que ya tienen facturas o pagos
-- Los pagos cambian la fila sin mover ultima_actualizacion: otra razón para la foto completa.
SELECT
    count(*) AS contratos_sin_ultima_actualizacion,
    count(*) FILTER (valor_facturado > 0) AS con_facturas,
    count(*) FILTER (valor_pagado > 0) AS con_pagos
FROM contratos
WHERE ultima_actualizacion IS NULL;
