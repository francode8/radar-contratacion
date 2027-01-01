# Validación de las alertas

> **Estado:** en curso. Falta revisar la primera ronda en SECOP II, y hasta entonces no se publica ninguna alerta.
> **Cifras:** la foto del 1-ene-2027, que es la de la hoja. Las fichas de las [reglas](alertas.md) usan la del 22-dic-2026.
> **Aviso:** Las alertas son señales calculadas con reglas sobre datos públicos de SECOP II. No constituyen prueba ni indicio de irregularidad: pueden tener causas legítimas o deberse a errores de captura en la fuente. Verifique siempre el expediente en SECOP II antes de sacar conclusiones. Fuente: Colombia Compra Eficiente, datos.gov.co (CC BY-SA 4.0).

La pregunta es si una alerta describe bien el contrato que señala. Para responderla, una persona compara una muestra con la página de SECOP II, uno por uno.

## Cómo se escogieron

`make validacion` escoge 80 contratos al azar, con una semilla fija: 40 en prioridad Alta y 40 sin alerta. Van en cuatro rondas de 20, y se puede parar en cualquiera.

- **Cada ronda trae Altas de las nueve [reglas](alertas.md) que suman puntaje.** Las demás se reparten por años. Así, quien pare en la primera ya vio las nueve.
- **Cada Alta va con un contrato sin alerta parecido:** la misma modalidad, los dos de servicios o ninguno, y de un año cercano. A esos se les pudieron evaluar todas las reglas, y no se activó ninguna.
- **Solo entran los que son los únicos de su proceso.** Si hay varios, la página de SECOP II no deja saber cuál es cada uno. Quedan por fuera 10 de las 1.273 Altas.
- **31 de las 40 Altas son de empresas,** y se publican una por una. Las otras 9 son de proveedores protegidos, y solo cuentan en las cifras de su entidad ([ADR-007](decisiones/ADR-007-que-alertas-se-publican.md)).

**Se revisa a ciegas, hasta donde se puede.** La hoja no dice cuáles tienen alertas, porque quien lo sabe mira distinto. Pero los datos están a la vista, y un solo oferente o una adición grande dejan adivinar.

## Qué se compara

En cada contrato se miran seis datos, y se anota cuáles no coinciden y cuáles no se ven. También se anota si el expediente explica lo que parezca raro. No cuentan los centavos, un día de diferencia ni lo que cambió después de la foto.

| Regla | Se comprueba con |
|---|---|
| R01 · Adición cercana al tope | El valor de hoy y el del momento de la firma |
| R02 · Plazo muy extendido | Las fechas de inicio y de fin, y los días adicionados |
| R03 · Un solo oferente | Cuántos se presentaron |
| R04 · Ventana de ofertas corta | Las fechas de publicación y de cierre, y la modalidad |
| R05 · Contratación directa de alto valor | El valor y la modalidad |
| R07 · Proveedor recién registrado | Solo el valor: la página no dice cuándo se registró el proveedor |
| R08 · Valor atípico | Solo el valor: la página no trae los contratos parecidos |
| R09 · Pago adelantado alto | El valor y el pago adelantado |
| R06 · Procesos seguidos con el mismo proveedor | Nada: son varios procesos, y la página es de uno solo |

Lo que no se ve en una página se comprobó por otro camino. Todas las reglas se volvieron a calcular en Python, desde el Parquet crudo y sin usar el SQL del proyecto: 1.126.860 resultados, los puntajes y las prioridades. No hubo ninguna diferencia, ni con esta foto ni con la del 22-dic-2026. Las [consultas de cada ficha](alertas.md#repetirlas-desde-el-parquet-crudo) dejan repetirlo contrato por contrato.

## El criterio

Se escribió antes de mirar: **las alertas se publican si 9 de cada 10 Altas que se puedan comprobar muestran en SECOP II los mismos datos.** Si no, se corrige la causa y se revisa otra ronda.

## Qué dio

Son los conteos de `make validacion`, que no nombran ningún contrato.

Revisados: 0 de 80 contratos. Rondas completas: 0 de 4.

## Lo que esto no prueba

- **Confirmar los datos no es confirmar una irregularidad.** Que SECOP II muestre un solo oferente dice que la alerta es exacta, y no que haya algo mal.
- **El porcentaje de la muestra no es el de todas las Altas.** La muestra asegura cuatro de cada regla, también de las más escasas: pesan más aquí que en los datos.
- **Con 40 contratos, el margen es amplio.** Si coinciden 36 de 40, el porcentaje real puede estar entre el 77 % y el 96 %.
- **No dice nada de los contratos en Media o Baja.** Se publican 4.764, y ninguno está en la muestra.
- **Un error de la entidad se ve igual en los dos lados.** Los datos abiertos y la página salen del mismo sistema. Si alguien escribió un cero de más, los dos lo traen: solo lo muestran los documentos del expediente.
- **La hace una sola persona,** que no es experta en contratación pública.
