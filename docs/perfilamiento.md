# Perfilamiento de la fuente (F1)

> **Estado:** F1 · 21-dic-2026.
> **Documentos hermanos:** [Diccionario de datos](diccionario_datos.md) · [ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md) · [Diseño técnico](diseno_tecnico.md)
>
> - Las cifras salen de la muestra de la F1 (Atlántico, contratos firmados en 2025) y de consultas SoQL del mismo día. Sirven para diseñar, no para publicar.
> - Ningún dato de este informe identifica a una persona: para señalar un caso bastan el `id_contrato` y la entidad.
> - Un dato atípico no prueba ninguna irregularidad. A lo sumo, es una alerta para revisión.

## 1. Resumen en seis respuestas

1. **¿Cuántos contratos hay?** En 2025 se firmaron 31.793 contratos en el Atlántico, de 77 entidades, por $6,4 billones. En total, el Atlántico suma 193.681 contratos y los 8 departamentos del Caribe, 702.678. Esos totales incluyen los contratos sin fecha de firma: 2.133 y 7.269 (§3).
2. **¿Cuál es la clave?**
   - `id_contrato` es único: 31.793 filas y 31.793 valores.
   - También son únicos `id_del_proceso` en procesos, `identificador` en adiciones e `identificador_modificacion` en modificaciones.
   - En proveedores, `codigo` tiene un valor repetido (§4).
3. **¿Qué campos son confiables y cuáles no?**
   - **Confiables:** los identificadores, el código de la entidad, la modalidad, el tipo, los valores y la fecha de firma. No traen nulos ni relleno, y cruzan entre tablas.
   - **Confiables si se leen bien:**
     - `valor_del_contrato` es el valor actual, con las adiciones ya sumadas;
     - `valor_modificacion` es el total del contrato en cada versión;
     - las fechas de adiciones y modificaciones vienen en UTC, salvo `fecha_de_carga`, que no se verificó.
   - **Poco confiables:**
     - `procesos.adjudicado` en la contratación directa (N04);
     - `procesos.id_contrato`, que viene como «No definido» en el 92 %;
     - `ultima_actualizacion`, que es nula en el 54 %;
     - `adiciones.tipo`, que viene como «No definido» en el 18 %;
     - `proveedores.departamento`, que viene como «No Provisto» en el 21 %.
4. **¿Cómo se relacionan contratos, procesos y modificaciones?**
   - Un contrato cruza con los procesos de su portafolio (`proceso_de_compra` = `id_del_portafolio`) en el 100 % de los casos. Por `id_contrato` solo cruza el 5 %.
   - Si el portafolio tiene varios procesos, el aviso (`noticeUID` de `urlproceso`) escoge el del contrato. Así, los 31.793 quedan con un solo proceso.
   - Adiciones y modificaciones cuelgan del contrato por `id_contrato`, y se unen entre sí por `identificador` = `identificador_modificacion`.
   - El proveedor cruza por código en el 97,6 % (§4).
5. **Las preguntas (a)–(d).** El SQL sugiere:
   - (a) que el valor del contrato es el actual;
   - (b) que `valor_modificacion` es el total del contrato;
   - (c) que los contratos vienen en hora de Colombia y las modificaciones en UTC;
   - (d) que `respuestas_al_procedimiento` cuenta las ofertas.

   La validación manual de 10 contratos, con las páginas de SECOP II, confirma (a), (b) y (d), esta con un solo caso. De (c) confirma la zona horaria de las tablas, pero no pudo ver la hora real de firma ni la de aprobación (§5).
6. **¿Qué esconde el 84 %?**
   - Ese 84 % es la contratación directa del Atlántico desde 2015. En 2025 es el 80,7 % de los contratos, pero solo el 42,7 % del valor.
   - El 97,7 % de los contratos directos es de prestación de servicios, con una mediana de $19,5 millones. El 95,9 % de ellos lo firma alguien con cédula de ciudadanía.
   - Los otros 584 contratos directos son el 2,3 % y suman $1,27 billones: el 46,5 % del valor contratado de forma directa.

   El indicador solo dice algo si se segmenta (§6).

## 2. Cómo se obtuvo la muestra

- **Comandos.**
  - `make muestra` (es decir, `python -m radar.exploracion.muestra`) baja la muestra a `data/exploracion/muestra.duckdb`.
  - `make perfil` corre las consultas de [`sql/exploracion/`](../sql/exploracion/README.md) y guarda sus resultados en `data/exploracion/resultados/`.

  Ni la muestra ni los resultados se versionan.
- **Fecha.** El 21-dic-2026 a las 17:51 UTC, sin token. Fueron 351 peticiones en 7 min 58 s.
- **Verificación.** Con la conciliación por lote, la misma descarga hace 700 peticiones: una más por lote, para su `count(*)`. Se repitió el 21-dic-2026 a las 21:09 UTC: tardó 8 min 59 s, cuadró en todos los lotes y trajo las mismas claves en las cinco tablas. Esa copia se borró.
- **Población.**
  1. **Contratos:** los del Atlántico firmados en 2025 (`departamento = 'Atlántico'` y `fecha_de_firma` dentro de 2025). Son 31.793, bajados en páginas de 50.000 ordenadas por `:id`.
  2. **Procesos:** todos los de los portafolios de esos contratos (`id_del_portafolio in (...)`, en lotes de 300). Son 20.758, publicados entre agosto de 2022 y diciembre de 2025. 627 no son el proceso de ningún contrato: 619 siguen en «Evaluación» y 8 están cancelados.
  3. **Adiciones y modificaciones:** las de esos contratos (`id_contrato in (...)`). Son 26.443 adiciones y 24.993 modificaciones.
  4. **Proveedores:** los de esos contratos, por su código en la plataforma (`codigo in (...)`). Son 20.206.
- **Lista blanca.** Toda petición lleva `$select` con las columnas de [`config/alcance.yml`](../config/alcance.yml). Las columnas sensibles del diseño técnico §11 nunca se piden.
- **Conciliación.** Antes de guardar la muestra se comprueban tres cosas. Si algo no cuadra, la descarga falla y la muestra anterior queda intacta.
  - **Contratos:** las filas, los `id_contrato` distintos y no vacíos y el `count(*)` de la API deben coincidir. Así un contrato repetido no puede tapar a uno perdido.
  - **Cada lote de las otras tablas:** sus filas se comparan con un `count(*)` del mismo filtro, y cada fila debe pertenecer a un ID del lote.
  - **Cada respuesta:** su encabezado trae exactamente las columnas pedidas, sin faltantes, sobrantes ni repetidas.
- **Limitaciones.**
  - La muestra cubre un departamento y un año. Por eso Q03 (sin fecha de firma) y la parte de departamento de Q04 dan 0 por construcción. En todo el Atlántico hay 2.133 contratos sin fecha de firma.
  - Es una foto del 21-dic-2026, y los contratos de 2025 se siguen modificando y pagando.
  - Las cifras describen la muestra, no a todo SECOP II.

## 3. Dimensionamiento con SoQL

SoQL es el SQL de la API de Socrata. Cada consulta es una URL, y sus parámetros son las cláusulas: `$select`, `$where`, `$group`, `$order`, `$limit` y `$offset`.

Aquí van sin codificar, para que se lean. El navegador, o `curl --get --data-urlencode`, codifica los espacios y las comillas. Todas corrieron sin token el 21-dic-2026, y `…` es `https://www.datos.gov.co/resource`.

| Pregunta | Consulta | Respuesta |
|---|---|---|
| ¿Cuántos contratos firmó el Atlántico en 2025? | `…/jbjy-vk9h.json?$select=count(*)&$where=departamento='Atlántico' AND fecha_de_firma between '2025-01-01T00:00:00' and '2025-12-31T23:59:59'` | 31.793 |
| ¿Y por año? | `…/jbjy-vk9h.json?$select=date_extract_y(fecha_de_firma) AS anio, count(*)&$where=departamento='Atlántico'&$group=anio&$order=anio` | 191.548 tienen año, de 2016 a 2026: van de 1 (2016) a 39.786 (2026). Otros 2.133 no tienen fecha de firma. En total, 193.681 |
| ¿Cuántos procesos publicó en 2025? | `…/p6dx-8zbt.json?$select=count(*)&$where=departamento_entidad='Atlántico' AND fecha_de_publicacion_del between '2025-01-01T00:00:00' and '2025-12-31T23:59:59'` | 50.249 |
| ¿Cuánto pesa el Caribe? | La de por año, con `$where=departamento='<cada departamento>'` | 702.678 contratos y 1.195.700 procesos. De ellos, 7.269 contratos no tienen fecha de firma y 12.500 procesos no tienen fecha de publicación; los demás son de 2016 a 2026. Cada consulta tarda entre 0,5 y 5,5 s. Sin `$where` no responde |
| ¿Cuántas adiciones y modificaciones hay en el país? | `…/cb9c-h8sn.json?$select=count(*)` | No responde en 90 s. La descarga masiva del ADR-003 trae 8.726.608 adiciones y 8.422.500 modificaciones. La ficha del portal dice 11,4 millones de modificaciones, pero está desactualizada |
| ¿Cómo se baja una tabla grande? | `…/jbjy-vk9h.csv?$select=<lista blanca>&$where=…&$order=:id&$limit=50000&$offset=50000` | En páginas de 50.000 filas. El orden por `:id` evita que las páginas repitan o salten filas |
| ¿Cómo se baja lo de unos contratos? | `…/cb9c-h8sn.csv?$select=<lista blanca>&$where=id_contrato in ('CO1.PCCNTR.7334578', …)` | En lotes de 300 IDs (unos 8 mil caracteres). Con 1.000 IDs la URL es demasiado larga (error 414) |
| ¿Sirve `:updated_at` para bajar solo lo que cambió? | `…/jbjy-vk9h.json?$select=min(:updated_at), max(:updated_at), count(*)&$where=departamento='Atlántico' AND …` | No: las 31.793 filas tienen el mismo `:created_at` y el mismo `:updated_at`, porque el dataset se recrea cada día ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)) |

## 4. Claves y cruces

| Tabla | Clave | Filas | Valores repetidos |
|---|---|---|---|
| contratos | `id_contrato` | 31.793 | 0 |
| procesos | `id_del_proceso` | 20.758 | 0 |
| adiciones | `identificador` | 26.443 | 0 |
| modificaciones | `identificador_modificacion` | 24.993 | 0 |
| proveedores | `codigo` | 20.206 | 1 (N03) |

| Cruce | Columnas | Resultado | Qué implica |
|---|---|---|---|
| Contrato → proceso | `proceso_de_compra` = `id_del_portafolio`, y dentro del portafolio el mismo aviso (`noticeUID` de `urlproceso`) | Los 31.793 contratos quedan con un solo proceso: 31.773 por aviso y 20 porque su portafolio tiene uno solo. Ninguno queda ambiguo | Es el cruce que sirve. Por portafolio solo, 17 portafolios con varios procesos y no un solo adjudicado dejan 24 contratos ambiguos ($26.460 millones). Por `procesos.id_contrato` solo cruzan 1.595 |
| Coherencia contrato–proceso | entidad, modalidad y categoría | NIT, código de entidad y modalidad son iguales en los 32.475 pares contrato–proceso del mismo portafolio; el nombre de la entidad, en 32.313; la categoría, en 31.770 | El proceso confirma lo que dice el contrato |
| Portafolio → procesos | `id_del_portafolio` | 19.711 portafolios tienen un solo proceso, 213 tienen dos y 207 tienen tres. 1.597 tienen un proceso adjudicado | Escoger el adjudicado no basta: en la contratación directa ninguno lo está (N04). Por eso se escoge por aviso |
| Portafolio → contratos | `proceso_de_compra` | 18.261 portafolios tienen un solo contrato, y 132 tienen más de 20 (4.833 contratos) | `fct_contratos` va por contrato, no por portafolio |
| Contrato → adiciones | `id_contrato` | 15.928 contratos tienen al menos una adición | — |
| Contrato → modificaciones | `id_contrato` | 15.419 contratos tienen al menos una modificación | — |
| Adición → modificación | `identificador` = `identificador_modificacion` | Las 24.993 modificaciones cruzan. 1.450 adiciones no tienen detalle, y 1.343 de ellas son de octubre a diciembre de 2026 | Modificaciones llega con retraso: en todo el país, el 93,5 % de las adiciones de noviembre de 2026 todavía no tiene detalle ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)) |
| Contrato → proveedor | `codigo_proveedor` = `codigo` | 31.037 de 31.793 contratos (97,6 %) | Los proveedores se bajan por código, no por documento. N02: 756 contratos no encuentran su proveedor (389 con cédula, 337 con NIT) |
| Documento → código | `documento_proveedor` | 10 documentos tienen dos códigos cada uno | El código no siempre es la persona: `dim_proveedor` agrupa por documento normalizado (F5) |

## 5. Preguntas de validación y hoja de trabajo

Cuatro preguntas sobre la fuente no se cierran solo con SQL: hay que comparar con lo que muestra
SECOP II. El SQL ya sugiere una respuesta para cada una (`sql/exploracion/07_preguntas.sql`). La
validación manual la confirma o la refuta.

| Pregunta | Qué sugiere el SQL | Qué se mira en SECOP II |
|---|---|---|
| (a) ¿`valor_del_contrato` es el valor inicial o el actual, con adiciones? | El actual: de 156 contratos con adición en valor, 150 superan el valor adjudicado | Valor inicial y valor actual (contratos 1 a 3) |
| (b) ¿Qué significa `valor_modificacion`? | El valor total del contrato en esa versión, no lo que se agrega: la última modificación publicada coincide con el valor del contrato en 13.819 de 14.309 contratos | Si el valor de la modificación es el total o la diferencia (contratos 1 a 6) |
| (c) ¿En qué zona horaria están las fechas? | Contratos en hora de Colombia y modificaciones en UTC: casi no hay aprobaciones entre las 5 y las 10, y las fechas de inicio de las modificaciones, corridas 5 h, coinciden con las del contrato en los 14.309 casos | Hora de firma (todos) y hora de aprobación de la última modificación (contratos 1 a 6) |
| (d) ¿`respuestas_al_procedimiento` cuenta las ofertas presentadas? | Sí: en mínima cuantía ningún proceso adjudicado tiene 0 respuestas, y `conteo_de_respuestas_a_ofertas` vale 0 en los 909 | Ofertas recibidas (contratos 6 y 7) |

Los 10 contratos salen de `sql/exploracion/10_validacion_manual.sql`, en cinco estratos: 3 con
adición en valor, 2 con días adicionados, 2 competitivos con una sola respuesta, 2 directos sin
modificaciones y 1 con valor ≤ 0. El orden por `md5(id_contrato)` hace que la misma muestra dé
siempre los mismos 10.

### Qué dicen los datos

Las horas van tal como llegan de la API. El enlace abre la página del proceso en SECOP II.

| # | Contrato | Entidad | Estrato | Valor del contrato | Valor adjudicado | Valor de la última modificación | Firma | Aprobación de la última modificación | Días adicionados | Respuestas | Adiciones / modificaciones |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | [`CO1.PCCNTR.7334578`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.7453540&isFromPublicArea=True&isModal=true&asPopupView=true) | SENA REGIONAL ATLANTICO | adición en valor | $49.214.767 | — | $49.214.767 | 2025-01-30 18:39 | 2025-12-09 15:52 | 6 | — | 2 / 2 |
| 2 | [`CO1.PCCNTR.7627228`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.7785956&isFromPublicArea=True&isModal=true&asPopupView=true) | SENA-REGIONAL ATLANTICO -CENTRO PARA EL DESARROLLO AGROECOLOGICO Y AGROINDUSTRIAL | adición en valor | $35.285.401 | — | $35.285.401 | 2025-03-20 15:20 | 2025-10-03 18:42 | 0 | — | 3 / 3 |
| 3 | [`CO1.PCCNTR.8308766`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.8757160&isFromPublicArea=True&isModal=true&asPopupView=true) | INSTITUTO MUNICIPAL DE TRANSITO Y TRANSPORTEDE SOLEDAD | adición en valor | $8.750.000 | — | $8.750.000 | 2025-09-11 12:52 | 2025-12-09 15:00 | 0 | — | 1 / 1 |
| 4 | [`CO1.PCCNTR.7783916`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.8001429&isFromPublicArea=True&isModal=true&asPopupView=true) | CONCEJO DISTRITAL DE BARRANQUILLA | días adicionados | $58.500.000 | — | $58.500.000 | 2025-04-21 09:33 | 2026-03-27 20:27 | 92 | — | 2 / 2 |
| 5 | [`CO1.PCCNTR.7432265`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.7555048&isFromPublicArea=True&isModal=true&asPopupView=true) | SENA REGIONAL ATLANTICO Intercentros | días adicionados | $48.908.133 | — | $48.908.133 | 2025-02-08 12:38 | 2025-12-06 19:38 | 7 | — | 1 / 1 |
| 6 | [`CO1.PCCNTR.7770235`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.7914439&isFromPublicArea=True&isModal=true&asPopupView=true) | ARMADA NACIONAL ESCUELA NAVAL DE SUBOFICIALES ARC BARRANQUILLA | competitivo con una sola respuesta | $9.497.398 | $9.497.398 | $9.497.398 | 2025-04-14 19:03 | 2026-01-15 16:58 | 0 | 1 | 2 / 2 |
| 7 | [`CO1.PCCNTR.7796755`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.7999426&isFromPublicArea=True&isModal=true&asPopupView=true) | PERSONERIA MUNICIPAL DE PUERTO COLOMBIA | competitivo con una sola respuesta | $8.500.000 | $8.500.000 | — | 2025-04-21 14:52 | — | 0 | 1 | 0 / 0 |
| 8 | [`CO1.PCCNTR.7985838`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.8276887&isFromPublicArea=True&isModal=true&asPopupView=true) | DISTRITO ESPECIAL INDUSTRIAL Y PORTUARIO DE BARRANQUILLA | directo sin modificaciones | $15.000.000 | — | — | 2025-06-25 15:19 | — | 0 | — | 0 / 0 |
| 9 | [`CO1.PCCNTR.7974096`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.8272442&isFromPublicArea=True&isModal=true&asPopupView=true) | DISTRITO ESPECIAL INDUSTRIAL Y PORTUARIO DE BARRANQUILLA | directo sin modificaciones | $6.300.000 | — | — | 2025-06-16 20:48 | — | 0 | — | 0 / 0 |
| 10 | [`CO1.PCCNTR.8371678`](https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.8841461&isFromPublicArea=True&isModal=true&asPopupView=true) | SENA REGIONAL ATLANTICO | valor extremo o ≤ 0 | $0 | — | — | 2025-10-09 10:46 | — | 0 | — | 1 / 0 |

### Qué muestra SECOP II

Se llenó con las páginas públicas de SECOP II, guardadas en PDF el 21-dic-2026:

- **La página de cada proceso.** Trae el valor con que se adjudicó cada contrato («Información de
  la selección»), el cronograma planeado y, en mínima cuantía, la lista de respuestas.
- **La página del contrato, en los contratos 3, 4 y 6.** «Ver contrato» la abre encima de la del
  proceso, y el PDF solo guardó su primera pestaña, «Información general». Trae el inicio y el fin
  vigentes, los días adicionados, el estado y la liquidación.
- Nada de lo guardado trae el valor actual, la firma real ni las modificaciones. Esas columnas
  dicen «no aparece».
- Si el proceso tiene varios contratos, cada línea se reconoce por el proveedor, y aquí no se
  anotan nombres. Cuando todos valen lo mismo, el valor sirve igual.

Solo se anotan cifras, fechas y horas. Las ofertas solo aplican a los procesos competitivos (6 y 7).

| # | Valor inicial | Valor actual | Adiciones en valor (cuántas y de cuánto) | Hora de firma | Hora de aprobación de la última modificación | Ofertas recibidas | Notas |
|---|---|---|---|---|---|---|---|
| 1 | $46.301.743,50 | no aparece | no aparece | no aparece | no aparece | no aplica | Los 3 contratos del proceso valen eso |
| 2 | de $17.885.429 a $33.356.400 | no aparece | no aparece | no aparece | no aparece | no aplica | 23 contratos. Uno vale $29.281.007, lo mismo que las dos primeras versiones del contrato 2 en los datos: es el más probable |
| 3 | $7.500.000 | no aparece | no aparece | no aparece | no aparece | no aplica | Un solo contrato |
| 4 | $39.000.000 | no aparece | no aparece | no aparece | no aparece | no aplica | Un solo contrato |
| 5 | de $34.611.327 a $47.834.914 | no aparece | no aparece | no aparece | no aparece | no aplica | 58 contratos. Ninguno vale $48.908.133 |
| 6 | $9.497.398 | no aparece | no aparece | no aparece | no aparece | 1 | Un solo contrato. Valor adjudicado: $9.497.398 |
| 7 | $8.500.000 | no aparece | no aparece | no aparece | no aparece | no aparece | Un solo contrato. La página no trae la lista de respuestas |
| 8 | $15.000.000 | no aparece | no aparece | no aparece | no aparece | no aplica | 25 de los 36 contratos valen eso |
| 9 | $6.300.000 | no aparece | no aparece | no aparece | no aparece | no aplica | Los 7 contratos valen eso |
| 10 | $0 | no aparece | no aparece | no aparece | no aparece | no aplica | Un solo contrato: un convenio interadministrativo «de valor cero» |

La firma que trae el cronograma es una fecha planeada: no coincide con la de los datos en ninguno
de los 10. En el contrato 1, por ejemplo, dice 2025-01-27 18:00, y los datos, 2025-01-30 18:39.

### Qué más se pudo comparar

La página declara su zona horaria: «(UTC-05:00) Bogotá, Lima, Quito». Con eso se compararon otras
columnas.

| En la página | En los datos | Resultado |
|---|---|---|
| Fecha de publicación del proceso | `procesos.fecha_de_publicacion_del` | Igual, al segundo, en los 10 |
| Presentación de ofertas e informe de selección (6 y 7) | `fecha_de_recepcion_de` y `fecha_adjudicacion` | Iguales: 10:00 y 17:15 en el 6; 08:00 y 10:49 en el 7 |
| Precio estimado total | `procesos.precio_base` | Igual en los 10, salvo centavos: en el 2 la página dice $746.423.639,47, y los datos, $746.423.639 |
| Duración | `procesos.duracion` y `unidad_de_duracion` | Igual en los 10 |
| Valor adjudicado (6 y 7) | `procesos.valor_total_adjudicacion` | Igual |
| Inicio planeado del contrato 1: 2025-02-10 08:00 | `contratos.fecha_de_inicio_del_contrato` y `modificaciones.fecha_inicio_contrato` | 08:00 en contratos y 13:00 en modificaciones |
| Fin planeado del contrato 1: 2025-12-23 18:00 | `modificaciones.fecha_fin_contrato`, en su primera versión | 23:00 |
| Fin planeado del contrato 9: 2025-08-31 23:59 | `contratos.fecha_de_fin_del_contrato` | 23:59 |
| Inicio y fin vigentes de los contratos 3, 4 y 6, en la página del contrato | `contratos.fecha_de_inicio_del_contrato` y `fecha_de_fin_del_contrato`; `modificaciones.fecha_inicio_contrato` y `fecha_fin_contrato` | Iguales, al minuto, en contratos. En modificaciones, 5 h después: el fin del 6 es 2025-08-29 23:59 en la página y en contratos, y 2025-08-30 04:59 en modificaciones |
| Inicio y fecha de la liquidación del contrato 6 | `fecha_inicio_liquidacion` y `fecha_fin_liquidacion` | Iguales: 2025-08-30 08:00 y 2025-12-16 11:59 |
| Tiempo adiciones en días (3, 4 y 6) | `contratos.dias_adicionados` y `modificaciones.dias_extendidos` | Igual en el 3 y el 6 (0). En el 4, la página dice 91, y los datos, 92 |
| Estado del contrato (3, 4 y 6) | `contratos.estado_contrato` | Igual en el 4 y el 6 («Cerrado»). En el 3, la página dice «En ejecución», y los datos, «Modificado» |

Otros hallazgos:

- **En la contratación directa, ninguna columna trae el valor inicial.** El valor adjudicado vale 0
  en esos procesos, y las modificaciones solo traen el valor después de cada cambio: en el contrato
  3, su única versión ya trae los $8.750.000. Lo más cercano es `precio_base`. En un proceso de un
  solo contrato es el valor inicial (contratos 3 y 4), y en uno de varios lotes es la suma de los
  lotes (contrato 1: 4 × $46.301.743,50 = $185.206.974; contrato 9: 7 × $6.300.000 = $44.100.000).
  Le sirve a la F5, que decide cómo estimar el valor inicial.
- **`adiciones.tipo` no dice si cambió el valor.** En los contratos 4 y 5, el valor subió en una
  «Modificacion General»: en el 4, de $39.000.000 a $58.500.000. En el 1, la segunda subida
  (+$1.073.219) también es una «Modificacion General». El estrato «adición en valor» de esta hoja
  se armó con ese tipo, y por eso el 4 y el 5 quedaron como «días adicionados». R01 no usa el tipo:
  mide las subidas entre versiones.
- **El $0 del contrato 10 es real.** Es un convenio interadministrativo «de valor cero», como dice
  su justificación en los datos. Q02 lo marca, pero no es un error.
- **Los días adicionados pueden diferir en uno.** En el contrato 4, la página dice 91, y los datos,
  92. Del 30 de septiembre, fin que trae la página del proceso, al 31 de diciembre hay 92 días de
  calendario, pero de las 18:00 a las 06:00 son 91 días y medio: quizá los datos cuentan días de
  calendario y la página, días completos. Es un solo caso, y para R02, que mide una proporción, un
  día pesa poco.

### Cómo se concluye

- **(a)** Se confirma si, en los contratos 1 a 3, el valor actual de SECOP II es igual al valor
  del contrato de los datos y el valor inicial es menor.
- **(b)** Se confirma si el valor de la última modificación es igual al valor actual del contrato,
  y no a lo que se agregó.
- **(c)** Se confirma si la hora de firma de SECOP II es la de los datos, y la hora de aprobación es
  la de los datos menos 5 horas.
- **(d)** Se confirma si las ofertas recibidas son iguales a las respuestas de los datos.

Cada pregunta queda como confirmada, refutada o no concluyente.

### Resultado

- **(a) Confirmada por descarte.** La página no muestra el valor actual, pero sí el inicial. En los
  contratos 1 a 5 es menor que el valor de los datos (en el 2 y el 5, lo son todos los del
  proceso). Entonces `valor_del_contrato` no es el valor inicial y, como es igual al de la última
  versión publicada, es el actual.
- **(b) Confirmada.** Lo agregado es el valor de los datos menos el inicial: $2.913.023,50 en el
  contrato 1, $1.250.000 en el 3 y $19.500.000 en el 4. La última modificación no trae eso, sino el
  total: $49.214.767, $8.750.000 y $58.500.000. Y las versiones que no cambian el valor, como las de
  cierre de los contratos 4 y 6, repiten el total en vez de traer 0.
- **(c) No concluyente en las dos horas previstas, confirmada para las tablas.** Lo guardado no
  muestra la firma real ni las modificaciones, así que esas dos horas no se pudieron comparar. Sí
  se confirmó la zona de las tablas: las fechas de las páginas, en hora de Colombia, son las de
  procesos y contratos, y en modificaciones aparecen 5 h después (contratos 1, 3, 4 y 6). Además,
  en los 6 contratos con modificaciones, `ultima_actualizacion` es la aprobación de la última
  menos 5 h, al minuto. Para la firma y la aprobación queda lo que sugiere el SQL.
- **(d) Confirmada, con un solo caso.** En el contrato 6 la página lista 1 respuesta, como los
  datos. La del 7 no trae la lista.

**Lo que queda abierto.** La hora real de firma, de la que depende R10, y la de aprobación. No
están en la pestaña «Información general» del contrato. Podrían estar en otras pestañas, como
«Modificaciones del contrato», que el PDF no guardó.

## 6. La contratación directa segmentada

**Modalidades.** Valores en miles de millones de pesos corrientes.

| Modalidad | Contratos | % de los contratos | Valor | % del valor |
|---|---|---|---|---|
| Contratación directa | 25.601 | 80,52 | 2.708,4 | 42,33 |
| Contratación régimen especial | 4.482 | 14,10 | 512,6 | 8,01 |
| Mínima cuantía | 956 | 3,01 | 57,3 | 0,90 |
| Licitación pública Obra Publica | 51 | 0,16 | 1.738,3 | 27,17 |
| Las otras 8 modalidades | 703 | 2,21 | 1.381,8 | 21,59 |
| **Total** | **31.793** | **100** | **6.398,4** | **100** |

**La contratación directa, separada por tipo.** Incluye los 62 contratos de «Contratación Directa (con ofertas)». Con ellos, la directa es el 80,7 % de los contratos y el 42,7 % del valor.

| Contratación directa | Contratos | Valor | Mediana del valor |
|---|---|---|---|
| Prestación de servicios | 25.079 (97,7 %) | 1.460,6 | $19,5 millones |
| Otros tipos | 584 (2,3 %) | 1.270,8 | $123,3 millones |

**Los otros tipos, por causal.**

| Causal (`justificacion_modalidad_de`) | Contratos | Valor |
|---|---|---|
| Contratos o convenios interadministrativos (valor cero) | 285 | 1.005,2 |
| Operaciones de crédito público | 10 | 181,3 |
| Arrendamiento de inmuebles | 178 | 39,0 |
| Convenios interadministrativos (con valor) | 22 | 20,3 |
| Las demás (pluralidad de oferentes, urgencia manifiesta, comodato, adquisición de inmuebles…) | 89 | 24,9 |

**Lo que se lee:**

- El 84 % suena alarmante, pero casi todo es prestación de servicios: contratos pequeños con personas naturales que apoyan la gestión de la entidad. De los 27.894 contratos con una persona natural, 24.165 son directos.
- La conversación está en los 584 contratos directos que no son de servicios. Son el 2,3 % de la contratación directa y casi la mitad de su valor.
- Dentro de ellos hay una alerta para revisión: la causal se llama «valor cero» y suma $1,0 billón. 224 de sus 285 contratos tienen un valor mayor que 0.
  - Puede tener una explicación en cómo se registran los convenios.
  - En la F8 se decidió que la regla R05 no mira los convenios: entre dos entidades no hay con quién competir ([alertas](alertas.md#r05--contratación-directa-de-alto-valor)).

Por eso el indicador de contratación directa se muestra siempre segmentado: prestación de servicios por un lado, y los demás tipos por causal.

## 7. Problemas de calidad → reglas Q

Las reglas Q no son alertas sobre el contrato: marcan un dato que hay que revisar antes de usarlo, y no suben el puntaje (diseño técnico §9). Las cifras salen de [`09_calidad.sql`](../sql/exploracion/09_calidad.sql) y del [diccionario](diccionario_datos.md).

| Problema | Afectados en la muestra | Regla | Tratamiento |
|---|---|---|---|
| Fecha de fin anterior a la de inicio | 16 contratos (0,05 %) | Q01 | Se marca y no entra a los indicadores de plazo |
| Valor del contrato ≤ 0 | 109 contratos (0,34 %) | Q02 | Se marca. 83 son de contratación directa de tipo «Otro», comodato o arrendamiento |
| Sin fecha de firma | 0 en la muestra (por construcción); 2.133 en todo el Atlántico | Q03 | Se marca. Sin firma no hay año, así que queda fuera de las tendencias |
| Departamento o modalidad «No Definido» | 0 en la muestra (por construcción) | Q04 | Se marca |
| Valor extremo (≥ $100 mil millones o > percentil 99,9) | 32 contratos (0,10 %); 7 de $100 mil millones o más | Q05 | Se marca y se verifica en SECOP II antes de usarlo |
| Proveedor sin documento válido | 37 contratos (0,12 %) | Q06 | Se marca. Un documento vacío no se seudonimiza |
| Estado con otras mayúsculas («terminado», «cedido») | 1.699 contratos (5,34 %), N01 | Staging | Se normaliza |
| Código de proveedor que no está en el registro | 756 contratos (2,38 %), N02 | Staging | El proveedor se arma con lo que trae el contrato |
| Código repetido en el registro de proveedores | 1 código, N03 | Staging | Se deduplica |
| Contratación directa con `adjudicado` = No aunque es el proceso de un contrato | 14.002 procesos, N04 | Modelo | `adjudicado` no se usa en la contratación directa |
| Modificación cancelada, rechazada o en edición con fecha de aprobación | 1.518 modificaciones (6,07 %), N06 | Modelo | Solo se usan las modificaciones publicadas |
| Fechas de adiciones y modificaciones en UTC | 6 columnas ([diccionario](diccionario_datos.md), «Horas») | Staging | Se les restan 5 horas. `fecha_de_carga` no se verificó y no se convierte. `proveedores.fecha_creacion` quedó pendiente aquí y se verificó en la F8: también viene en UTC |
| Adiciones sin detalle en modificaciones | 1.450 adiciones (5,48 %) | Reporte de calidad | Es casi siempre el retraso de la fuente: 1.443 son de 2026, pero 7 son de 2025 y siguen sin detalle. Se reportan cada semana |
| Relleno («No Definido», «No Provisto», «Sin Descripción») | `ciudad` 7,17 %; `adiciones.tipo` 18,16 %; `proveedores.departamento` 20,89 % («No Provisto») | Staging | Pasa a nulo (diseño técnico §7) |
| El mismo dato escrito de dos formas | `espyme` (SI/NO) frente a `es_pyme` (Si/No); «día(s)» frente a «Dia(s)»; `fase` en tres idiomas | Staging | Se normaliza con un mapa |

Hubo un problema N05: `conteo_de_respuestas_a_ofertas` valía 0 aunque hubiera respuestas. Salió con esa columna (§8).

## 8. Columnas que salieron de la lista blanca

La lista empezó con 114 columnas candidatas y quedó en 94.

- Una columna **se queda** si la usan la exploración, los cruces o alguna de las fases F2–F8.
- **Sale** en cualquiera de estos casos:
  - nada la usa;
  - es constante o casi, o está vacía;
  - es un dato personal o texto libre sin un uso previsto.

Volver a agregar una columna cuesta una línea en [`config/alcance.yml`](../config/alcance.yml) y otra descarga de la muestra.

| Dataset | Columna | Por qué salió |
|---|---|---|
| contratos | `objeto_del_contrato` | Texto libre que puede traer nombres. Qué se compra ya lo dice la categoría UNSPSC |
| procesos | `referencia_del_proceso` | La pone la entidad. Para cruzar está `id_del_proceso` |
| procesos | `subtipo_de_contrato` | Vale «No Definido» en el 100 % |
| procesos | `codigo_principal_de_categoria` | Repite la categoría del contrato (coinciden en 31.770 de 32.475 pares) |
| procesos | `id_adjudicacion` | El 92 % viene como «No Adjudicado». La adjudicación se lee de `adjudicado` y `fecha_adjudicacion` |
| procesos | `proveedores_que_manifestaron` | Vale 0 en todos los procesos |
| procesos | `respuestas_externas` | Vale 0 en el 99,8 % |
| procesos | `conteo_de_respuestas_a_ofertas` | Vale 0 en 20.755 de 20.758 procesos, aun con respuestas (era N05); los otros 3 valen 1, 3 y 6. Para la competencia está `respuestas_al_procedimiento` |
| procesos | `codigoproveedor` | Es un dato personal y repite el `codigo_proveedor` del contrato |
| adiciones | `descripcion` | Texto libre sin uso previsto |
| modificaciones | `fuente_del_registro` | Constante |
| modificaciones | `proposito_modificacion` | Texto libre sin uso previsto |
| modificaciones | `descripcion` | Texto libre sin uso previsto |
| proveedores | `nit` | Es un dato personal: para una persona natural es su cédula. Para cruzar está `codigo` |
| proveedores | `es_entidad` | Vale «No» en casi el 100 % |
| proveedores | `es_grupo` | Vale «No» en todos. R07 usa el `es_grupo` del contrato |
| proveedores | `esta_activa` | Vale «Si» en todos |
| proveedores | `codigo_categoria_principal` | Es relleno en el 99,23 % |
| proveedores | `pais` | Vale «CO» en 20.201 de 20.206 proveedores. Nada la usa |
| proveedores | `tama_o_entidad` | Viene como «No definido» en el 93,4 % |

## 9. Qué cambia en el diseño

Estos cambios ya están en el [diseño técnico](diseno_tecnico.md):

- **§3 Lo que ya verificamos.**
  - La contratación directa se mide también para 2025 y por segmento.
  - El cruce contrato ↔ proceso queda medido: por portafolio y aviso, con el proceso único como respaldo. Por eso `procesos.urlproceso` volvió a la lista blanca.
  - Se agregan tres hechos medidos:
    - qué significan `valor_del_contrato` y `valor_modificacion`;
    - la zona horaria de cada tabla;
    - que contratos y procesos se recrean cada día.
- **§6 Extracción.**
  - Los procesos se bajan por el portafolio de los contratos, no por el año de publicación: un contrato de 2025 puede venir de un proceso publicado en 2022.
  - Los proveedores se bajan por código, no por documento.
  - Adiciones y modificaciones se bajan como dice el [ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md): una foto completa por lotes de `id_contrato`.
- **§7 Modelo.**
  - El valor inicial ya no se calcula sumando modificaciones, porque `valor_modificacion` es un total.
  - Las fechas que vienen en UTC pasan a hora de Colombia en el staging, columna por columna. `fecha_de_carga` no se convierte hasta verificarla.
  - `fct_modificaciones` usa solo las modificaciones publicadas.
- **§9 Reglas.**
  - R01 mide el aumento acumulado entre versiones publicadas sobre el valor inicial, no la diferencia neta. Con la neta, una reducción esconde una adición anterior: 89 contratos tienen aumentos y reducciones, y 313 tienen alguna reducción. Cómo estimar el valor inicial sigue siendo decisión de la F5.
  - R02 no supone que la duración ya trae las prórrogas: no hay una regla única. De 5.426 contratos con días adicionados, en 3.121 el lapso de inicio a fin se parece a la duración declarada, y en 1.179 a la duración más los días. Restar siempre los días da un plazo inicial de 0 o negativo en 140 de 3.480 contratos con duración en días. Cómo estimar el plazo inicial se decide en la F5, como el valor inicial de R01. Si no se puede estimar, o da 0 o menos, el contrato queda «no evaluable». Una duración en horas (hay una) tampoco se evalúa.
  - R10 supone que `fecha_de_firma` viene en hora de Colombia. Lo sugiere el SQL, y el inicio y el fin de los contratos sí cuadran con SECOP II en hora de Colombia, pero la hora real de firma no se pudo ver (§5).
  - R07 usa el `es_grupo` del contrato.
- **§11 Privacidad.**
  - Un NIT no basta para mostrar un nombre: 17 códigos con NIT figuran como «Persona Natural colombiana» en el registro, en 24 contratos.
  - La clasificación usa `tipo_empresa` del registro de proveedores. El nombre solo se muestra cuando el registro dice que no es persona natural. Si hay duda, una contradicción o el contrato no cruza con el registro (756 contratos), se protege.

**Para las fases siguientes:**

- La F4 implementa los tratamientos de §7 en el staging.
- La F8 revisó la causal «valor cero»: R05 no mira los convenios entre entidades.
