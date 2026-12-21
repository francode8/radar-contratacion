# Perfilamiento de la fuente (F1)

> **Borrador.** Por ahora este informe solo trae la hoja de validación manual (§5). Las demás
> secciones llegan al cerrar la fase.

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

### Qué muestra SECOP II (para llenar a mano)

1. Abre el enlace del contrato en el navegador y, desde la página del proceso, entra al contrato
   con ese `id_contrato`.
2. Anota lo que muestre SECOP II. Las horas van como aparecen en pantalla, con la zona horaria si
   la indica. Las ofertas solo aplican a los procesos competitivos (6 y 7).
3. Anota solo cifras, fechas y horas: ningún nombre ni documento de proveedor. Si un dato no
   aparece, escribe «no aparece».

| # | Valor inicial | Valor actual | Adiciones en valor (cuántas y de cuánto) | Hora de firma | Hora de aprobación de la última modificación | Ofertas recibidas | Notas |
|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |
| 2 |  |  |  |  |  |  |  |
| 3 |  |  |  |  |  |  |  |
| 4 |  |  |  |  |  |  |  |
| 5 |  |  |  |  |  |  |  |
| 6 |  |  |  |  |  |  |  |
| 7 |  |  |  |  |  |  |  |
| 8 |  |  |  |  |  |  |  |
| 9 |  |  |  |  |  |  |  |
| 10 |  |  |  |  |  |  |  |

### Cómo se concluye

- **(a)** Se confirma si, en los contratos 1 a 3, el valor actual de SECOP II es igual al valor
  del contrato de los datos y el valor inicial es menor.
- **(b)** Se confirma si el valor de la última modificación es igual al valor actual del contrato,
  y no a lo que se agregó.
- **(c)** Se confirma si la hora de firma de SECOP II es la de los datos, y la hora de aprobación es
  la de los datos menos 5 horas.
- **(d)** Se confirma si las ofertas recibidas son iguales a las respuestas de los datos.

Cada pregunta queda como confirmada, refutada o no concluyente.
