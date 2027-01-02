# Diccionario de datos

> **Estado:** F1 · 21-dic-2026. La F5 corrigió qué son `dias_adicionados` y `dias_extendidos`.
> Describe las 94 columnas que el radar descarga de SECOP II, que son la lista blanca de [`config/alcance.yml`](../config/alcance.yml). Una prueba (`tests/test_diccionario.py`) exige que las dos listas coincidan.
> Las columnas que salieron de la lista al cerrar la F1, y por qué, están en el [perfilamiento](perfilamiento.md) §8.

## Cómo leer este diccionario

- **Fuentes.**
  - Las definiciones son propias. Parten de la descripción oficial de cada columna: la ficha del dataset (`https://www.datos.gov.co/d/<id>`) y sus metadatos (`https://www.datos.gov.co/api/views/<id>.json`).
  - Cuando la evidencia de la F1 corrige o precisa la definición oficial, la fila lo dice.
  - El manual de datos abiertos de Colombia Compra Eficiente no trae un diccionario por columna. Dice tres cosas que importan aquí:
    - el portal se actualiza a diario;
    - la calidad de cada registro es responsabilidad de la entidad que lo publica;
    - un valor atípico se contrasta con los documentos del proceso.
- **Cifras.** Salen de la muestra de la F1:
  - los 31.793 contratos del Atlántico firmados en 2025;
  - los 20.758 procesos de sus portafolios;
  - sus 26.443 adiciones y sus 24.993 modificaciones;
  - sus 20.206 proveedores.

  Cómo se armó la muestra: [perfilamiento](perfilamiento.md) §2. Estas cifras no describen a todo SECOP II.
- **Tipo (fuente → radar).**
  - A la izquierda va el tipo de la columna en Socrata. A la derecha va el tipo en el staging de dbt ([`transform/models/staging/secop/`](../transform/models/staging/secop/)).
  - Algunas columnas cambian de nombre en el staging: ver «Nombres en el staging», al final.
  - Los identificadores se guardan como texto aunque Socrata los declare `number`.
  - Los enteros pasan por la macro `entero()`, que deja nulo lo que no es entero en vez de redondearlo.
- **% nulos.**
  - Es el porcentaje de filas vacías en la vista tipada. Un valor que no se puede convertir también cuenta como nulo.
  - El relleno («No Definido», «No definido») no es nulo: va en *Problemas*.
- **Dato personal.**
  - `sí`: la columna identifica, o ayuda a identificar, a una persona natural.
  - `texto libre`: la entidad escribe el texto a mano y puede traer cualquier cosa.
  - `no`: ninguna de las dos.

  Si no es `no`, el ejemplo va como «—».
- **Ejemplo.** El valor más frecuente de la muestra. Cuando el más frecuente no dice nada, va un valor típico, casi siempre del contrato `CO1.PCCNTR.7334578` (SENA, Regional Atlántico).
- **Problemas.**
  - Es lo que encontró la F1.
  - Q01–Q06 son las reglas de calidad del [diseño técnico](diseno_tecnico.md) §9. N01–N06 son los problemas nuevos de la F1 ([`09_calidad.sql`](../sql/exploracion/09_calidad.sql)).
  - Los códigos I y R son indicadores (§8) y reglas de alerta (§9) que usan la columna.
- **Horas.** La zona horaria se decide por columna: el staging les resta 5 horas solo a las que vienen en UTC ([perfilamiento](perfilamiento.md) §5, pregunta c).
  - **Hora de Colombia (UTC−5):**
    - en contratos, `fecha_de_firma`, `fecha_de_inicio_del_contrato`, `fecha_de_fin_del_contrato`, `ultima_actualizacion`, `fecha_inicio_liquidacion` y `fecha_fin_liquidacion`;
    - en procesos, `fecha_de_publicacion_del`, `fecha_de_ultima_publicaci`, `fecha_de_recepcion_de`, `fecha_de_apertura_de_respuesta`, `fecha_de_apertura_efectiva` y `fecha_adjudicacion`.

    Casi nunca caen entre las 0 y las 5 h: a lo sumo el 3 %. Además, el inicio, el fin y `ultima_actualizacion` cuadran con las fechas de modificaciones menos 5 h.
  - **UTC:**
    - `adiciones.fecharegistro` y, en modificaciones, `fecha_de_aprobacion`, `fecha_creacion`, `fecha_inicio_contrato`, `fecha_fin_contrato` y `fecha_version`. Menos 5 h, cuadran con el contrato: el inicio coincide en 14.309 de 14.309 contratos;
    - `proveedores.fecha_creacion`. No hay con qué cuadrarla, pero la hora lo dice. Como viene, solo el 43 % de los registros cae entre las 7 a. m. y las 7 p. m., y el 17 %, entre la medianoche y las 5 a. m. Menos 5 h son el 82 % y el 1 %, como en un día de oficina (F8, foto del 22 de diciembre de 2026).
  - **Sin verificar:** `modificaciones.fecha_de_carga`. No se convierte hasta verificarla.

## contratos · jbjy-vk9h · SECOP II - Contratos Electrónicos

Cada fila es un contrato y la clave es `id_contrato`. La descarga filtra por `departamento` y por el año de `fecha_de_firma`.

| Columna | Definición | Tipo (fuente → radar) | % nulos | Dato personal | Ejemplo | Problemas |
|---|---|---|---|---|---|---|
| `nombre_entidad` | Nombre de la entidad que firma el contrato. | text → VARCHAR | 0 | no | DISTRITO ESPECIAL INDUSTRIAL Y PORTUARIO DE BARRANQUILLA | Hay 77 nombres para 75 NIT, porque el NIT 899999034 (SENA) agrupa tres entidades. La que identifica a la entidad es `codigo_entidad`. |
| `nit_entidad` | NIT de la entidad, sin dígito de verificación. | number → VARCHAR | 0 | no | 890102018 | Socrata lo declara `number` aquí y `text` en procesos. Se guarda como texto en los dos para poder cruzarlos. No es único por entidad. |
| `codigo_entidad` | Código de la entidad en SECOP II. Es la clave de la entidad. | number → VARCHAR | 0 | no | 702442096 | Coincide con el de procesos en el 100 % de los pares contrato–proceso. |
| `departamento` | Departamento donde está registrada la entidad. No es donde se ejecuta el contrato. | text → VARCHAR | 0 | no | Atlántico | Es el filtro de la descarga y lleva tilde: «Atlantico» sin tilde devuelve 0 filas sin avisar. En la muestra tiene un solo valor. |
| `ciudad` | Ciudad donde está registrada la entidad. | text → VARCHAR | 0 | no | Barranquilla | 7,17 % viene como «No Definido». |
| `orden` | Orden de la entidad: nacional, territorial o corporación autónoma. | text → VARCHAR | 0 | no | Territorial | Tiene 3 valores. |
| `sector` | Sector administrativo de la entidad. | text → VARCHAR | 0 | no | Servicio Público | Tiene 15 valores, y 5,84 % viene como «No aplica/No pertenece». |
| `rama` | Rama del poder público a la que pertenece la entidad. | text → VARCHAR | 0 | no | Ejecutivo | Tiene 4 valores. «Corporación Autónoma» aparece como rama y también como orden. |
| `entidad_centralizada` | Si la entidad es centralizada o descentralizada. | text → VARCHAR | 0 | no | Centralizada | Tiene 2 valores. |
| `proceso_de_compra` | Portafolio (proceso de compra) del que sale el contrato. | text → VARCHAR | 0 | no | CO1.BDOS.7429088 | Cruza con `procesos.id_del_portafolio` en 31.793 de 31.793 contratos. Si el portafolio tiene varios procesos, el aviso de `urlproceso` escoge el del contrato. Ojo: es el id del portafolio (CO1.BDOS…), no el del proceso (CO1.REQ…). Hay 20.131 portafolios, porque un portafolio puede tener varios contratos. |
| `id_contrato` | Identificador del contrato, generado por la plataforma. Es la clave de la tabla. | text → VARCHAR | 0 | no | CO1.PCCNTR.7334578 | Es único en la muestra. Une con adiciones y modificaciones. Con `procesos.id_contrato` solo une en 1.595 casos. |
| `referencia_del_contrato` | Número o código que la entidad le pone al contrato. Lo escribe la entidad, así que es texto libre. | text → VARCHAR | 0 | texto libre | — | No es único: hay 31.243 valores para 31.793 contratos, porque cada entidad numera a su manera. Casi siempre es un código, pero 26 tienen 50 caracteres o más. |
| `urlproceso` | Enlace a la página pública del proceso en SECOP II. | url → VARCHAR | 0 | no | https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.7453540&isFromPublicArea=True&isModal=true&asPopupView=true | Es la puerta para revisar una alerta a mano. En JSON llega como objeto y en CSV como texto. De los 31.793, 31.773 siguen la forma `…/OpportunityDetail/Index?noticeUID=…`. Su aviso (`noticeUID`) escoge el proceso del contrato dentro del portafolio. Los otros 20 no traen aviso, pero su portafolio tiene un solo proceso. |
| `estado_contrato` | Estado del contrato frente a su firma, ejecución o liquidación. | text → VARCHAR | 0 | no | En ejecución | N01: «terminado» y «cedido» vienen en minúscula (1.699 contratos). Se normalizan en el staging. |
| `codigo_de_categoria_principal` | Código UNSPSC de la categoría principal del bien o servicio. | text → VARCHAR | 0 | no | V1.80111600 | Trae el prefijo «V1.» antes de los 8 dígitos UNSPSC. Hay 1.002 códigos. Lo usan R06, R08 y `dim_categoria`. |
| `tipo_de_contrato` | Tipo de contrato según su marco jurídico. | text → VARCHAR | 0 | no | Prestación de servicios | Tiene 15 valores. |
| `modalidad_de_contratacion` | Modalidad de selección del contratista. | text → VARCHAR | 0 | no | Contratación directa | Tiene 12 valores. La directa es el 80,52 % de los contratos y el 42,33 % del valor. |
| `justificacion_modalidad_de` | Causal que la entidad invoca para usar esa modalidad. | text → VARCHAR | 0 | no | Servicios profesionales y apoyo a la gestión | Tiene 25 valores, que salen de una lista cerrada. Separa la contratación directa por causal ([perfilamiento](perfilamiento.md) §6). |
| `fecha_de_firma` | Fecha y hora de firma del contrato electrónico. Define el año del contrato. | calendar_date → TIMESTAMP | 0 | no | 2025-01-30 18:39:17 | Viene en hora de Colombia, con milisegundos. Q03 da 0 porque la muestra se arma con esta fecha. La usa R10, que pide la hora de Colombia, y esa es la que trae. |
| `fecha_de_inicio_del_contrato` | Fecha de inicio de las obligaciones del contrato. | calendar_date → TIMESTAMP | 0,51 | no | 2025-02-10 08:00:00 | Viene en hora de Colombia. Q01: 16 contratos terminan antes de empezar. |
| `fecha_de_fin_del_contrato` | Fecha de fin de las obligaciones, con las prórrogas ya incluidas. | calendar_date → TIMESTAMP | 0 | no | 2025-12-31 23:59:00 | La definición oficial no dice que incluye las prórrogas; la F1 lo midió. Coincide con el fin de la última modificación publicada (menos 5 h) en 13.825 de 14.309 contratos (pregunta e). El 56 % termina a las 23:59. |
| `ultima_actualizacion` | Fecha de la última versión del contrato, es decir, de su última modificación. | calendar_date → TIMESTAMP | 54,14 | no | 2025-12-09 10:52:03 | Es nula en los contratos que nunca se modificaron. Sigue a las modificaciones (al minuto en 13.650 de 14.309), pero no a los pagos: de los 17.214 contratos sin esta fecha, 6.540 ya tienen pagos. No sirve para cargas incrementales (ADR-003). |
| `fecha_inicio_liquidacion` | Inicio de la liquidación del contrato. | calendar_date → TIMESTAMP | 90,99 | no | 2026-01-01 12:00:00 | La tienen los 2.859 contratos con `liquidaci_n` = Si y solo 6 de los demás. |
| `fecha_fin_liquidacion` | Fin de la liquidación del contrato. | calendar_date → TIMESTAMP | 90,99 | no | 2026-04-30 23:59:00 | Es nula en los mismos contratos que la anterior. |
| `tipodocproveedor` | Tipo de documento del contratista (cédula, NIT…). | text → VARCHAR | 0 | no | Cédula de Ciudadanía | Tiene 9 valores, y 0,06 % viene como «No Definido». Ayuda a separar personas naturales de jurídicas, pero no basta: 24 contratos dicen «NIT» y su proveedor figura como «Persona Natural colombiana» en el registro (17 códigos). Para mostrar un nombre hace falta más ([ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md)). |
| `documento_proveedor` | Número de documento del contratista: cédula si es persona natural, NIT si es jurídica. | text → VARCHAR | 0 | sí | — | Q06: 37 contratos no traen un documento válido (vacío, «No Definido» o con letras; uno trae un correo electrónico). Trae puntos y guiones. No se publica: con él y la sal se hace `proveedor_key` ([ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md)). |
| `proveedor_adjudicado` | Nombre del contratista. | text → VARCHAR | 0 | sí | — | Para una persona natural es su nombre propio. Solo se publica el de una empresa sin ninguna duda ([ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md)). |
| `codigo_proveedor` | Código del contratista en SECOP II. | text → VARCHAR | 0 | sí | — | Identifica a una persona natural igual que su cédula. Cruza con `proveedores.codigo` en 31.037 contratos. N02: 756 contratos traen un código que no está en el registro de proveedores. |
| `es_grupo` | Si el contratista es un consorcio o una unión temporal. | text → BOOLEAN | 0 | no | No | Tiene 2 valores (Si/No). R07 lo usa para excluir los grupos. |
| `es_pyme` | Si el contratista es una pyme. | text → BOOLEAN | 0 | no | No | Aquí viene como Si/No; en proveedores, `espyme` viene como SI/NO. |
| `habilita_pago_adelantado` | Si el contrato permite pagar un anticipo. | text → BOOLEAN | 0 | no | No | Hay 77 «Si» y 1 «No Definido». |
| `liquidaci_n` | Si el contrato tiene liquidación. «Si» no quiere decir que ya se liquidó. | text → BOOLEAN | 0 | no | No | El nombre es «liquidación»: Socrata cambia la «ó» por «_». Hay 2.859 «Si»: 983 siguen «En ejecución» y 990 están «Modificado», y en 118 la liquidación empieza después del 21-dic-2026. |
| `el_contrato_puede_ser_prorrogado` | Si el contrato admite prórroga. | text → BOOLEAN | 0 | no | No | Tiene 2 valores. |
| `valor_del_contrato` | Valor **actual** del contrato, en pesos, con las adiciones ya sumadas. | number → DECIMAL(18,2) | 0 | no | 12000000.00 | La definición oficial dice «valor total». La F1 midió que incluye las adiciones (pregunta a): 150 de 156 contratos con adición en valor superan el valor adjudicado. Q02: 109 contratos valen ≤ 0. Q05: 32 valores extremos. |
| `valor_de_pago_adelantado` | Valor del anticipo pactado. | number → DECIMAL(18,2) | 0 | no | 0.00 | Casi siempre vale 0 (hay 79 valores distintos). Lo usa R09. |
| `valor_facturado` | Valor facturado a la fecha de la descarga. | number → DECIMAL(18,2) | 0 | no | 0.00 | Cambia sin mover `ultima_actualizacion` (ADR-003). Lo usa I11. |
| `valor_pendiente_de_pago` | Valor facturado que falta pagar, a la fecha. | number → DECIMAL(18,2) | 0 | no | 0.00 | Solo en 21.738 de 31.793 contratos es igual a `valor_facturado − valor_pagado`. |
| `valor_pagado` | Valor pagado a la fecha. | number → DECIMAL(18,2) | 0 | no | 0.00 | En 15 contratos lo pagado supera el valor del contrato. Lo usa I11. |
| `valor_pendiente_de_ejecucion` | Parte del valor del contrato que falta pagar. | number → DECIMAL(18,2) | 0 | no | 0.00 | Es `valor_del_contrato − valor_pagado` en los 31.793 contratos: es una columna derivada. |
| `dias_adicionados` | Días que agregó la última modificación. **No es el total.** | number → BIGINT | 0 | no | 0 | La F1 creyó que era un total. La F5 lo midió con la foto completa: en 13.833 contratos la última modificación y la suma de todas dan distinto, y esta columna coincide con la última en 13.332 y con la suma en 2. En 10.104 contratos dice cero aunque el fin se corrió. El total está en `fct_contratos.dias_adicionados`. |
| `duraci_n_del_contrato` | Duración del contrato, como texto: un número y una unidad. No hay una regla única sobre si ya trae las prórrogas. | text → BIGINT | 0 | no | 3 Mes(es) | Hay que separar el número de la unidad (Dia(s), Semana(s), Mes(es), Año(s) y, en un contrato, Hora(s)); hay 517 valores. En 3.121 de 5.426 contratos con días adicionados, la duración de inicio a fin se parece a esta, y en 1.179 a esta más lo adicionado. De 3.480 con duración en días, restarle los días adicionados da 0 en 13 y un número negativo en 127. Lo usa R02. |
| `origen_de_los_recursos` | Origen presupuestal de los recursos. | text → VARCHAR | 0 | no | Distribuido | Tiene 2 valores: Distribuido y Recursos Propios. |

## procesos · p6dx-8zbt · SECOP II - Procesos de Contratación

Cada fila es un proceso (un requerimiento) y la clave es `id_del_proceso`. Un portafolio (`id_del_portafolio`) agrupa los procesos de una compra, y es el portafolio el que cruza con el contrato. Dentro del portafolio, el contrato se une al proceso que comparte su aviso (`noticeUID` de `urlproceso`). La muestra trae todos los procesos de los portafolios de sus contratos, aunque se hayan publicado antes de 2025: hay desde agosto de 2022. De ellos, 627 no son el proceso de ningún contrato: 619 siguen en «Evaluación» y 8 están cancelados. Los «pares» de esta sección son contrato–proceso del mismo portafolio: 32.475.

| Columna | Definición | Tipo (fuente → radar) | % nulos | Dato personal | Ejemplo | Problemas |
|---|---|---|---|---|---|---|
| `entidad` | Nombre de la entidad que publica el proceso. | text → VARCHAR | 0 | no | DISTRITO ESPECIAL INDUSTRIAL Y PORTUARIO DE BARRANQUILLA | Es igual al `nombre_entidad` del contrato en 32.313 de 32.475 pares contrato–proceso. |
| `nit_entidad` | NIT de la entidad. | text → VARCHAR | 0 | no | 890102018 | Es igual al del contrato en el 100 % de los pares. |
| `codigo_entidad` | Código de la entidad en SECOP II. | number → VARCHAR | 0 | no | 702442096 | Es igual al del contrato en el 100 % de los pares. |
| `departamento_entidad` | Departamento donde está registrada la entidad. | text → VARCHAR | 0 | no | Atlántico | En contratos la misma columna se llama `departamento`. |
| `id_del_proceso` | Identificador del proceso, generado por la plataforma. Es la clave de la tabla. | text → VARCHAR | 0 | no | CO1.REQ.7564820 | Es único en la muestra (20.758). |
| `id_del_portafolio` | Portafolio al que pertenece el proceso. | text → VARCHAR | 0 | no | CO1.BDOS.7429088 | Es la columna que cruza con `contratos.proceso_de_compra`, en el 100 % de los contratos. Hay 20.131 portafolios para 20.758 procesos: cuando un portafolio tiene varios, el aviso de `urlproceso` escoge el del contrato. |
| `id_contrato` | Contrato que salió del proceso. | text → VARCHAR | 0 | no | CO1.PCCNTR.7770235 | El 92,31 % viene como «No definido»: por aquí solo cruzan 1.595 contratos. Para cruzar se usa el portafolio. |
| `urlproceso` | Enlace a la página pública del proceso en SECOP II. Su parámetro `noticeUID` es el aviso del proceso. | url → VARCHAR | 0 | no | https://community.secop.gov.co/Public/Tendering/OpportunityDetail/Index?noticeUID=CO1.NTC.7453540 | La URL completa no coincide con la del contrato, que trae más parámetros, pero el aviso sí. Con él, los 31.793 contratos quedan con un solo proceso: 31.773 por aviso y 20 porque su portafolio tiene uno solo. 20.757 de 20.758 siguen la forma `…/OpportunityDetail/Index?noticeUID=…`, y 1 apunta a la página de ingreso. |
| `modalidad_de_contratacion` | Modalidad de selección del proceso. | text → VARCHAR | 0 | no | Contratación directa | Es igual a la del contrato en el 100 % de los pares. |
| `tipo_de_contrato` | Tipo de contrato que se busca con el proceso. | text → VARCHAR | 0 | no | Prestación de servicios | Tiene 15 valores. |
| `fase` | Fase en la que va el proceso. | text → VARCHAR | 0 | no | Presentación de oferta | Casi toda la contratación directa (13.993 de 14.000 procesos) se queda en «Presentación de oferta», aunque el portafolio ya tenga contrato. Mezcla idiomas («Clarification submission», «Pré-Calificación de competidores») y mayúsculas («Presentación de Observaciones»). |
| `estado_del_procedimiento` | Estado del procedimiento de compra. | text → VARCHAR | 0 | no | Seleccionado | Tiene 4 valores. |
| `estado_resumen` | Estado resumido del proceso. | text → VARCHAR | 0 | no | Presentación de oferta | Tiene 11 valores; 1.596 procesos vienen como «Adjudicado». |
| `adjudicado` | Si el proceso se adjudicó. | text → BOOLEAN | 0 | no | No | N04: 14.002 procesos de contratación directa dicen «No» aunque son el proceso de un contrato. Solo es confiable en los procesos competitivos. |
| `fecha_de_publicacion_del` | Fecha de la primera publicación del proceso. | calendar_date → TIMESTAMP | 0 | no | 2025-01-27 09:02:40 | Viene en hora de Colombia: solo 281 publicaciones caen entre las 0 y las 5 h. Para contratos de 2025 empieza en 2022-08, por eso los procesos se bajan por portafolio y no por año de publicación. La usan I09 y R04. |
| `fecha_de_ultima_publicaci` | Fecha de la última publicación del proceso. | calendar_date → TIMESTAMP | 0,01 | no | 2025-01-27 09:02:40 | Es igual a la primera en 20.756 de 20.758 procesos. |
| `fecha_de_recepcion_de` | Fecha límite para recibir las respuestas de los proveedores. | calendar_date → TIMESTAMP | 89,03 | no | 2025-04-03 10:00:00 | Está vacía en toda la contratación directa (14.000 procesos) y en 4.481 de los 6.758 procesos restantes. La usan I09 y R04. |
| `fecha_de_apertura_de_respuesta` | Fecha prevista para abrir las respuestas. | calendar_date → TIMESTAMP | 89,34 | no | 2025-04-03 10:01:00 | Casi siempre está vacía donde no hay respuestas, pero 622 procesos sin respuestas la tienen: una fecha no prueba que hubo ofertas. |
| `fecha_de_apertura_efectiva` | Fecha en que de verdad se abrieron las respuestas. | calendar_date → TIMESTAMP | 89,06 | no | 2025-04-03 11:31:40 | Igual que la anterior: 623 procesos sin respuestas la tienen. |
| `fecha_adjudicacion` | Fecha de adjudicación del proceso. | calendar_date → TIMESTAMP | 92,33 | no | 2025-04-10 17:15:04 | Solo la traen los procesos adjudicados. |
| `precio_base` | Presupuesto oficial (precio base) del proceso. | number → DECIMAL(18,2) | 0 | no | 12000000.00 | Es igual al valor del contrato en 13.792 de 32.475 pares. |
| `valor_total_adjudicacion` | Valor adjudicado. | number → DECIMAL(18,2) | 0 | no | 9497398.00 | Vale 0 en 30.823 de 32.475 pares: solo lo llenan los procesos adjudicados (1.596 de 1.597). De ellos, 1.303 son de las modalidades competitivas de R03 y 293 no: 233 de régimen especial con ofertas, 59 de contratación directa con ofertas y 1 de enajenación con subasta. La pregunta (a) lo usa. |
| `duracion` | Duración estimada del contrato que se busca, en la unidad de `unidad_de_duracion`. | number → BIGINT | 0 | no | 314 | 3.094 procesos vienen con 0. |
| `unidad_de_duracion` | Unidad de `duracion`. | text → VARCHAR | 0 | no | día(s) | Tiene 5 valores. Se escribe distinto que en contratos: «día(s)» frente a «Dia(s)». |
| `proveedores_invitados` | Total de proveedores invitados al proceso. | number → BIGINT | 0 | no | 0 | Vale 0 en 20.488 de 20.758 procesos. |
| `proveedores_con_invitacion` | Proveedores invitados de forma directa. | number → BIGINT | 0 | no | 0 | Vale 0 en 20.490 de 20.758 procesos. |
| `respuestas_al_procedimiento` | Respuestas al proceso, tanto de proveedores como de la propia entidad. | number → BIGINT | 0 | no | 1 | Un proveedor puede responder más de una vez: `n_oferentes` solo la usa si `proveedores_unicos_con` dice 0. Vale 0 en 19.105 procesos: los 14.000 de contratación directa y 5.105 más. En la mínima cuantía adjudicada, 303 de 909 procesos tienen una sola respuesta. |
| `proveedores_unicos_con` | Proveedores distintos que respondieron. | number → BIGINT | 0 | no | 1 | El nombre viene cortado. De aquí sale `n_oferentes`, que usan I04 y R03. Difiere de `respuestas_al_procedimiento` en solo 45 procesos. |
| `numero_de_lotes` | Número de lotes en que se divide el proceso. | number → BIGINT | 0 | no | 0 | Vale 0 en 18.719 de 20.758 procesos. |

## adiciones · cb9c-h8sn · SECOP II - Adiciones

Cada fila es un evento de modificación, con su tipo, y la clave es `identificador`. El dataset no tiene departamento, así que se filtra por `id_contrato`. Las horas vienen en UTC.

| Columna | Definición | Tipo (fuente → radar) | % nulos | Dato personal | Ejemplo | Problemas |
|---|---|---|---|---|---|---|
| `identificador` | Identificador del evento de modificación. Es la clave de la tabla. | text → VARCHAR | 0 | no | CO1.CTRMOD.19193754 | Es el mismo valor que `modificaciones.identificador_modificacion`: los 24.993 cruzan. |
| `id_contrato` | Contrato modificado. | text → VARCHAR | 0 | no | CO1.PCCNTR.7334578 | 15.928 contratos tienen al menos una adición. |
| `tipo` | Tipo de modificación según su efecto en el contrato. | text → VARCHAR | 0 | no | Modificacion General | Tiene 7 valores, y 18,16 % viene como «No definido». Casi todos van sin tilde, pero «Reactivación» y «Suspensión» la llevan (819 eventos): el mapeo se hace sobre el catálogo tal como llega. «Adicion en el valor» (779 eventos) es la que mide la P4. |
| `fecharegistro` | Fecha en que se registró la modificación. | calendar_date → TIMESTAMP | 0 | no | 2025-05-28 21:58:48 | Viene en UTC. Es igual a `modificaciones.fecha_creacion` en los 24.993 pares. |

## modificaciones · u8cx-r425 · SECOP II - Modificaciones a contratos

Cada fila es una versión del contrato y la clave es `identificador_modificacion`. Trae el estado de la modificación y cómo queda el contrato después de ella. El dataset no tiene departamento, así que se filtra por `id_contrato`. Las fechas vienen en UTC, salvo `fecha_de_carga`, que no se verificó.

| Columna | Definición | Tipo (fuente → radar) | % nulos | Dato personal | Ejemplo | Problemas |
|---|---|---|---|---|---|---|
| `identificador` | Identificador interno de la modificación en la plataforma. | text → VARCHAR | 0 | no | MarketplaceCO16255649 | Usa otra serie de identificadores («MarketplaceCO…»). Para unir con adiciones se usa `identificador_modificacion`. |
| `identificador_modificacion` | Identificador único de la modificación. Es la clave de la tabla y el grano de `fct_modificaciones` (diseño §7). | text → VARCHAR | 0 | no | CO1.CTRMOD.19193754 | Une con `adiciones.identificador` en el 100 % de las filas. |
| `id_contrato` | Contrato modificado. | text → VARCHAR | 0 | no | CO1.PCCNTR.7334578 | 15.419 contratos tienen al menos una modificación. |
| `estado_modificacion` | Estado de la modificación. | text → VARCHAR | 0 | no | Publicado | Tiene 10 valores. Para reconstruir el contrato se usan las publicadas. N06: 1.518 modificaciones canceladas, rechazadas o en edición traen fecha de aprobación. |
| `fecha_de_aprobacion` | Fecha y hora de aprobación de la modificación. | calendar_date → TIMESTAMP | 2,01 | no | 2025-05-29 23:13:45 | Viene en UTC, 5 h por delante del contrato: casi no hay aprobaciones entre las 5 y las 10 h. Está vacía en 503 modificaciones canceladas o en edición. Sirve para ordenar las versiones. |
| `fecha_creacion` | Fecha en que se creó la modificación. | calendar_date → TIMESTAMP | 0 | no | 2025-05-28 21:58:48 | Viene en UTC. Es igual a `adiciones.fecharegistro`. |
| `fecha_de_carga` | Fecha en que el registro se cargó al dataset. | calendar_date → TIMESTAMP | 0 | no | 2025-05-29 02:23:22 | Es una fecha del proceso de carga, no del contrato: el 80 % cae entre las 0 y las 5 h. Su zona horaria no se verificó, así que no se convierte: comparada en crudo con `fecha_creacion` (UTC), 4.770 cargas serían anteriores a su creación, y solo 2 si la creación se pasa a hora de Colombia. Podría servir para una carga incremental de modificaciones (ADR-003, cuándo reconsiderar). |
| `fecha_inicio_contrato` | Fecha de inicio del contrato en esta versión. | calendar_date → TIMESTAMP | 0 | no | 2025-02-10 13:00:00 | Viene en UTC. Menos 5 h, coincide con el inicio del contrato en 14.309 de 14.309. |
| `fecha_fin_contrato` | Fecha de fin del contrato en esta versión. | calendar_date → TIMESTAMP | 0 | no | 2025-12-23 23:00:00 | Viene en UTC: el fin más común es a las 04:59, que son las 23:59 en Colombia. La de la última publicada coincide con el fin del contrato en 13.825 de 14.309. |
| `dias_extendidos` | Días que agregó esta modificación. | number → BIGINT | 0 | no | 0 | No es un total, como sí lo es `valor_modificacion`. De 12.592 modificaciones con días que siguen a otra (foto completa, F5), en 7.900 el fin se corre justo esos días, y en 805 el número parece un total. |
| `valor_modificacion` | Valor **total** del contrato en esta versión. No es el valor que se adiciona. | number → DECIMAL(24,2) | 0 | no | 15000000.00 | La definición oficial dice «valor de la modificación»; la F1 midió que es el total (pregunta b). El de la última publicada coincide con el valor del contrato en 13.819 de 14.309. Sumarlo no tiene sentido. |
| `version_anterior_del_contrato` | Número de la versión que se modifica. | number → BIGINT | 0 | no | 2 | Tiene 13 valores. |
| `numero_version` | Número de esta versión. | number → BIGINT | 0 | no | 9 | No crece con el tiempo: en `CO1.PCCNTR.7334578` baja de 24 a 14. Para ordenar se usa `fecha_de_aprobacion`. |
| `fecha_version` | Fecha de esta versión del contrato. | calendar_date → TIMESTAMP | 0 | no | 2025-05-29 23:13:45 | Viene en UTC y queda décimas de segundo antes de `fecha_de_aprobacion` (mediana: 0,21 s). Menos 5 h, es la `ultima_actualizacion` del contrato en 13.181 de 14.295. |

## proveedores · qmzu-gj57 · SECOP II - Proveedores Registrados

Cada fila es un proveedor registrado y la clave es `codigo`. Se baja por el código que traen los contratos, no por NIT ([perfilamiento](perfilamiento.md) §4).

| Columna | Definición | Tipo (fuente → radar) | % nulos | Dato personal | Ejemplo | Problemas |
|---|---|---|---|---|---|---|
| `codigo` | Código del proveedor en SECOP II. Es la clave de la tabla. | text → VARCHAR | 0 | sí | — | N03: hay 20.206 filas y 20.205 códigos. Uno se repite, así que se deduplica antes de unir. Cruza con 31.037 contratos (97,6 %); los otros 756 no encuentran su proveedor (N02). |
| `fecha_creacion` | Fecha del primer registro del proveedor en la plataforma. | calendar_date → TIMESTAMP | 0 | no | 2019-12-21 16:02:34 | La usa R07 (proveedor recién registrado). Viene en UTC (ver «Horas»): sin las 5 h de diferencia, un registro de la noche quedaría en el día siguiente. |
| `departamento` | Departamento de la sede principal, si el proveedor es colombiano. | text → VARCHAR | 0 | no | Atlántico | Tiene 35 valores, y 20,89 % viene como «No Provisto», que es el relleno de esta columna. |
| `tipo_empresa` | Tipo de persona o de empresa que declaró el proveedor al registrarse. | text → VARCHAR | 0 | no | Persona Natural colombiana | Tiene 29 valores; 2.755 proveedores vienen como «Otro». R07 lo usa para quedarse con las personas jurídicas. Es una de las condiciones para mostrar un nombre ([ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md)). 24 contratos con NIT tienen aquí «Persona Natural colombiana». |
| `espyme` | Si el proveedor se registró como pyme. | text → BOOLEAN | 0 | no | NO | Viene como SI/NO, en mayúsculas, a diferencia de `contratos.es_pyme` (Si/No). |

## Nombres en el staging

El staging conserva los nombres de la fuente, salvo los que están cortados, abreviados o dicen otra cosa.

| Tabla | En la fuente | En el staging |
|---|---|---|
| contratos | `proceso_de_compra` | `id_del_portafolio`, como se llama en procesos |
| contratos | `urlproceso` | `url_proceso` y `aviso`, el `noticeUID` que trae la URL |
| contratos | `codigo_de_categoria_principal` | `codigo_unspsc` (ocho dígitos) y `clase_unspsc` (los seis primeros) |
| contratos | `justificacion_modalidad_de` | `justificacion_modalidad` |
| contratos | `tipodocproveedor` | `tipo_documento_proveedor` |
| contratos | `liquidaci_n` | `tiene_liquidacion` |
| contratos | `el_contrato_puede_ser_prorrogado` | `puede_ser_prorrogado` |
| contratos | `duraci_n_del_contrato` | `duracion` (BIGINT) y `unidad_de_duracion` (VARCHAR) |
| procesos | `entidad` | `nombre_entidad` |
| procesos | `departamento_entidad` | `departamento` |
| procesos | `urlproceso` | `url_proceso` y `aviso` |
| procesos | `fecha_de_publicacion_del` | `fecha_de_publicacion` |
| procesos | `fecha_de_ultima_publicaci` | `fecha_de_ultima_publicacion` |
| procesos | `fecha_de_recepcion_de` | `fecha_de_recepcion_de_respuestas` |
| procesos | `proveedores_unicos_con` | `proveedores_unicos_con_respuestas` |
| adiciones | `fecharegistro` | `fecha_registro` |
| proveedores | `codigo` | `codigo_proveedor` |
| proveedores | `espyme` | `es_pyme` |

Además, todas las tablas traen `fecha_extraccion`, el día en que se bajó la foto.

Las columnas de la estrella se describen en [`_core__models.yml`](../transform/models/marts/core/_core__models.yml).
