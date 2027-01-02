# Calidad de los datos

> **Estado:** F8 · 23-dic-2026.
> **Cifras:** la foto del 22-dic-2026, con los contratos del Atlántico de todos los años (193.681). Se vuelven a calcular con `make build` y `make calidad`.

SECOP II lo llenan los funcionarios de cada entidad (unas 150 en el Atlántico), y trae errores. El radar no borra ningún registro en silencio: lo marca, lo cuenta y lo explica aquí. Una regla de calidad dice que un **dato** se debe revisar antes de usarlo. No dice nada malo del contrato, de la entidad ni del proveedor.

## Qué se encontró

`make calidad` imprime esta tabla. Sale de `dq_resultados`, que `make build` calcula en cada corrida.

| Regla | Tabla | Problema | Tratamiento | Registros | De | % | Tope |
|---|---|---|---|---:|---:|---:|---:|
| E01 | contratos | Sin fecha de firma, en cualquier estado | Se excluye | 2.133 | 193.681 | 1,10 | 5 % |
| E02 | modificaciones | Sin publicar | Se excluye | 22.117 | 158.422 | 13,96 | 30 % |
| N01 | contratos | Estado escrito con minúscula inicial | Se normaliza | 15.499 | 193.681 | 8,00 | — |
| N02 | contratos | Su proveedor no está en el registro | Se cuenta | 2.943 | 193.681 | 1,52 | 10 % |
| N03 | proveedores | Código repetido en el registro | Se excluye | 2 | 50.351 | 0,00 | 1 % |
| N04 | procesos | Directo y con contrato, pero dice que no se adjudicó | Se cuenta | 91.672 | 126.088 | 72,70 | — |
| N06 | modificaciones | Sin publicar, pero con fecha de aprobación | Se cuenta | 18.605 | 158.422 | 11,74 | — |
| N07 | contratos | No se sabe de qué proceso salió | Se marca | 41 | 193.681 | 0,02 | 5 % |
| N08 | adiciones | Sin su detalle en modificaciones | Se cuenta | 6.136 | 164.558 | 3,73 | 15 % |
| N09 | modificaciones | Valor imposible: negativo, o de 10.000 billones de pesos o más | Se cuenta | 3 | 158.422 | 0,00 | 1 % |
| N10 | contratos | Sin código UNSPSC | Queda nulo | 294 | 193.681 | 0,15 | 5 % |
| N11 | contratos | Sin ciudad | Queda nulo | 17.090 | 193.681 | 8,82 | — |
| N12 | adiciones | Sin tipo | Queda nulo | 32.567 | 164.558 | 19,79 | — |
| N13 | proveedores | Sin departamento | Queda nulo | 11.992 | 50.349 | 23,82 | — |
| N14 | contratos | Sin fecha de inicio o de fin | Se marca | 4.009 | 193.681 | 2,07 | 10 % |
| N15 | contratos | Fecha de firma, de inicio o de fin fuera del calendario | Se marca | 290 | 193.681 | 0,15 | 1 % |
| N16 | contratos | No se puede estimar cuánto valía al firmarse | Queda nulo | 25.229 | 193.681 | 13,03 | 30 % |
| N17 | contratos | No se puede estimar cuánto duraba al firmarse | Queda nulo | 7.667 | 193.681 | 3,96 | 10 % |
| N18 | contratos | El precio de su proceso no es creíble: está a diez veces o más de lo que valía | Se marca | 72 | 193.681 | 0,04 | 1 % |
| N19 | procesos | Competitivo y con contrato, pero dice que nadie ofertó | Queda nulo | 230 | 9.563 | 2,41 | 5 % |
| N20 | procesos | Competitivo y con contrato, pero sin una ventana de ofertas que se pueda medir | Queda nulo | 3 | 9.563 | 0,03 | 1 % |
| N21 | contratos | Se firmó antes de que su proveedor se registrara | Se cuenta | 901 | 191.548 | 0,47 | 2 % |
| N22 | contratos | Vale mucho menos que los contratos parecidos | Se cuenta | 419 | 191.548 | 0,22 | 1 % |
| N23 | contratos | No habilita el pago adelantado, pero trae un valor | Se cuenta | 13 | 193.681 | 0,01 | 1 % |
| Q01 | contratos | Termina antes de empezar | Se marca | 23 | 193.681 | 0,01 | 1 % |
| Q02 | contratos | Valor cero o negativo | Se marca | 654 | 193.681 | 0,34 | 2 % |
| Q03 | contratos | Sin fecha de firma en un estado que debería tenerla | Se marca | 0 | 193.681 | 0,00 | 1 % |
| Q04 | contratos | Sin departamento o sin modalidad | Se marca | 23 | 193.681 | 0,01 | 1 % |
| Q05 | contratos | Valor extremo: $100 mil millones o más, o sobre el percentil 99,9 | Se marca | 191 | 193.681 | 0,10 | 1 % |
| Q06 | contratos | Proveedor sin un documento válido | Se marca | 247 | 193.681 | 0,13 | 1 % |

**Tratamientos.**

- **Se marca:** el registro queda, con una columna que dice que tiene el problema. Cada indicador decide si lo usa.
- **Se cuenta:** el registro queda igual y solo se lleva la cuenta.
- **Se normaliza:** queda con el valor corregido.
- **Queda nulo:** no hay dato. La fuente escribe «No Definido» o algo parecido, dice algo que no puede ser, o no se puede estimar.
- **Se excluye:** no pasa al paso siguiente. Son solo tres casos, y van abajo.

**Tope.** Si una regla pasa su tope, `make build` se detiene. Un problema conocido no estorba, pero si de pronto afecta a muchos más registros, algo cambió en la fuente y no se debe publicar. Con menos de 1.000 registros el tope no se revisa. Una regla sin tope (—) es un problema que la fuente trae casi siempre.

## Qué se excluye, y por qué

| Regla | Qué queda por fuera | Registros | Por qué |
|---|---|---:|---|
| E01 | Los contratos sin fecha de firma, del mart mensual | 2.133 | El mart agrupa por mes de firma y no tienen mes. Todavía no se han firmado: 1.558 están en «Enviado Proveedor» y 575 en «En aprobación». Siguen en `stg_secop__contratos` y en `fct_contratos` |
| E02 | Las modificaciones sin publicar, de `fct_modificaciones` | 22.117 | No cambiaron el contrato: 12.352 están canceladas, 1.571 rechazadas, 8.190 en trámite y 4 no dicen su estado. Siguen en `stg_secop__modificaciones` |
| N03 | Las repeticiones de un código en el registro de proveedores | 2 | Sin quitarlas, un contrato se contaría dos veces al unirlo con su proveedor. Queda el primer registro (la `fecha_creacion` más antigua) |

La prueba `exclusiones_contadas` hace la resta en cada corrida: las filas de la fuente son las del staging más las que quitó N03, los contratos del staging son los del mart mensual más los que quitó E01, y las modificaciones del staging son las de `fct_modificaciones` más las que quitó E02. Los modelos intermedios y `fct_contratos` traen los mismos contratos del staging, uno por uno. Si sobra o falta uno solo, el build se detiene.

## Las reglas, una por una

### Contratos

- **Q01 · Termina antes de empezar.** La fecha de fin es anterior a la de inicio. Su duración no se puede usar.
- **Q02 · Valor cero o negativo.** Hoy todos son cero. En un comodato es correcto, porque es un préstamo sin precio (181 contratos). En los demás puede ser un dato que falta.
- **Q03 · Sin firma en un estado que debería tenerla.** Mira los estados a los que solo se llega firmado: En ejecución, Modificado, Cerrado, Terminado, Cedido y Suspendido. Hoy da cero.
- **Q04 · Sin departamento o sin modalidad.** Hoy a los 23 les falta la modalidad. En el mart salen como «No Definido».
- **Q05 · Valor extremo.** Vale $100 mil millones o más (31 contratos), o más que el 99,9 % de los contratos: hoy, más de $20.000 millones. Puede ser correcto, como una obra grande. Se marca porque un solo contrato así mueve cualquier promedio.
- **Q06 · Proveedor sin un documento válido.** El tipo o el número dicen «No Definido» (222 contratos), o el campo trae un nombre, un correo, una fecha o un código que no se puede leer (16), o un relleno: el mismo dígito repetido o menos de cinco caracteres (9). El documento queda nulo, para que ese texto no pase a las capas siguientes y para que un relleno como 999999999 no junte a proveedores distintos. Un número con signos de más, como «10,000,001», sí se lee. Las letras solo valen si el tipo no es cédula de ciudadanía ni NIT, como en un pasaporte.
- **E01 · Sin fecha de firma, en cualquier estado.** Ver «Qué se excluye».
- **N01 · Estado escrito con minúscula inicial.** La fuente mezcla «terminado» y «Suspendido» en la misma columna. En el staging todos van con mayúscula.
- **N02 · Su proveedor no está en el registro.** El código del proveedor no aparece en Proveedores Registrados. Los contratos quedan, sin los datos de ese registro.
- **N07 · No se sabe de qué proceso salió.** Un contrato se une al proceso de su portafolio que comparte su aviso (193.319). Si ninguno lo comparte y el portafolio tiene un solo proceso, a ese (321). Los otros 41 no se unen a ninguno. La columna `cruce` de `int_contratos__proceso` dice qué pasó con cada uno.
- **N10 · Sin código UNSPSC.** Hoy la fuente dice `UNSPECIFIED` en los 294. Un código que no sea `V1.` y ocho dígitos también quedaría nulo y contaría aquí.
- **N11 · Sin ciudad.** La ciudad es la de la entidad, no la del lugar donde se ejecuta el contrato.
- **N14 · Sin fecha de inicio o de fin.** A 4.008 les falta la de inicio y a uno la de fin. En la estrella van a la fila «Sin información» de `dim_fecha`.
- **N15 · Con una fecha fuera del calendario.** `dim_fecha` va de 2015 a 2027, los años con festivos conocidos: 289 contratos terminan después y uno empieza en 2007. Van a la fila «Fuera del calendario», y `fct_contratos` conserva la fecha.
- **N16 · No se sabe cuánto valía al firmarse.** La fuente solo trae el valor actual. Si el contrato cambió, se usa el de su primera versión, cuando ese primer cambio es de los que casi nunca tocan el valor, o el precio de su proceso. Los que quedan nulos no tienen ninguno de los dos: 24.983 comparten el proceso con otros contratos, en 169 el proceso no trae precio, en 51 el precio no es creíble (N18), 21 no tienen proceso y en 5 el proceso dice que es de otro contrato.
- **N17 · No se sabe cuánto duraba al firmarse.** 4.009 no traen la fecha de inicio (a uno le falta en su primera versión). 2.750 tienen una adición sin su detalle y ninguna versión anterior a ella: algo cambió y no se sabe qué. En 843 el plazo da cero o menos, y en 65 la fuente dice que se agregaron días, pero no hay ninguna modificación publicada.
- **N18 · El precio de su proceso no es creíble.** Hacía falta para estimar el valor inicial, pero está a diez veces o más de lo que valía el contrato: en 42 por encima y en 30 por debajo. En 13 de los 72 el contrato dice que valía cero. No se usa: 51 quedan sin valor inicial y en los otros 21, donde el raro era el adjudicado, sirve el precio base. La marca es `precio_no_creible`, en `int_contratos__inicial`.
- **N21 · Se firmó antes de que su proveedor se registrara.** Lo mira la regla de alerta R07, y con esos contratos no se puede evaluar. 892 de los 901 son de personas naturales. La mitad de los proveedores se registró 79 días o más después de la firma, así que no es un desfase de horas. Se miden solo los contratos firmados.
- **N22 · Vale mucho menos que los contratos parecidos.** Es el otro lado de la regla de alerta R08, que solo se activa por lo alto: los de la misma clase, el mismo tipo de contrato y el mismo tipo de proveedor, y un z robusto menor que −3,5. 50 valen menos de un millón de pesos, y esos sí parecen errores al escribir el valor. Los demás no: 272 son capacitaciones (clase 861017) contratadas con personas, donde los valores se parecen tanto que basta con valer menos de la tercera parte. También se miden solo los firmados.
- **N23 · No habilita el pago adelantado, pero trae un valor.** Son trece, y el pago va del 15 % al 50 % del contrato: parece que el error está en la casilla y no en el monto. La regla de alerta R09 mira el monto.

### Procesos

- **N04 · Directo y con contrato, pero dice que no se adjudicó.** La contratación directa no pasa por una adjudicación, y casi toda dice que no. Por eso `adjudicado` solo sirve en los procesos competitivos.
- **N19 · Nadie ofertó, según la fuente.** Se mide en `ind_proceso`, que solo trae procesos competitivos que terminaron en contrato: alguien tuvo que ofertar. 223 de los 230 dicen además que se adjudicaron, y 196 se publicaron en 2022. Quedan sin número de oferentes y no entran en I04.
- **N20 · Sin una ventana de ofertas que se pueda medir.** También en `ind_proceso`. Dos cierran antes de publicarse y uno no dice cuándo cierra. También contaría uno publicado fuera del calendario, y hoy no hay. No entran en I09.

### Adiciones y modificaciones

- **E02 · Sin publicar.** Ver «Qué se excluye».
- **N06 · Sin publicar, pero con fecha de aprobación.** Más de la mitad están canceladas (10.041); el resto, rechazadas o en trámite, y 4 no dicen su estado. La fecha no basta para saber si una modificación vale: para reconstruir un contrato solo sirven las publicadas.
- **N08 · Adición sin su detalle en modificaciones.** El detalle es la modificación con el mismo identificador y del mismo contrato. La tabla de modificaciones va atrasada en la fuente: 6.073 de los 6.136 casos son de 2026. Quedan, sin el detalle.
- **N09 · Valor imposible.** Tres versiones de un mismo contrato dicen que vale unos 288.000 billones de pesos. Es un error al escribirlo. El staging las deja como vienen; en `fct_modificaciones` quedan sin valor y con la marca `valor_imposible`. Un valor negativo también contaría aquí: hoy no hay ninguno.
- **N12 · Adición sin tipo.** No se sabe si cambió el valor, el plazo u otra cosa.

### Proveedores

- **N03 · Código repetido en el registro.** Ver «Qué se excluye».
- **N13 · Sin departamento.** 9.697 de los 11.992 son personas naturales.

No hay N05: era de una columna que ya no se baja.

## Qué detiene el build y qué solo avisa

Una prueba **detiene** si, con ese dato, las cifras saldrían mal: `dbt build` termina en error, no se construye lo que depende de ella y `make pipeline` no exporta nada. Tampoco se puede exportar aparte: `make export` exige que el último `make build` haya terminado bien. Una prueba **avisa** si el dato es raro pero no daña las cifras: el build sigue y dice cuántos son. Los avisos salen como `WARN` y conviene leerlos en cada corrida.

| Detiene | Prueba |
|---|---|
| Una clave repetida o vacía | `unique` y `not_null` en la clave de cada tabla |
| Un valor escrito que no convierte a su tipo: una fecha imposible o con zona horaria, un entero con decimales, una duración que no se entiende completa | `convierte`, en cada columna con tipo y en el NIT de la entidad |
| Una adición o una modificación sin su contrato | `adiciones_con_contrato`, `modificaciones_con_contrato` |
| Una tabla sin archivo en la fecha de la foto, o con uno más nuevo | `foto_de_una_sola_fecha` |
| Un registro perdido sin que una regla lo cuente | `exclusiones_contadas` |
| Un problema conocido que pasa su tope | `dq_resultados_bajo_su_tope` |
| Un departamento fuera de la región o una modalidad sin clasificar, a punto de publicarse | `mart_departamento_de_la_region`, `mart_modalidad_conocida` |
| Un hecho cuya clave no está en su dimensión | `fct_contratos_con_entidad`, `fct_contratos_con_proveedor`, `fct_contratos_con_modalidad`, `fct_contratos_con_categoria`, `fct_contratos_con_fecha_firma`, `fct_contratos_con_fecha_inicio`, `fct_contratos_con_fecha_fin`, `fct_modificaciones_con_contrato`, `fct_modificaciones_con_fecha` |
| Un contrato o una modificación que falta en la estrella, se repite o trae algo distinto de lo que dice el staging. El proveedor, las estimaciones y el orden de las versiones se comparan con el modelo intermedio que los calcula: eso prueba que llegan bien, no que la estimación acierte | `fct_contratos_vuelve_a_la_fuente`, `fct_modificaciones_vuelve_a_la_fuente` |
| Un dato de una entidad que no trae ninguno de sus contratos | `dim_entidad_vuelve_a_la_fuente` |
| Un proveedor que se conoce, pero quedó sin su clave | `proveedores_con_su_clave` |
| Un mart mensual distinto del que se calcula con la estrella. También pasa si un contrato llega sin su entidad: la estrella no sabría en qué departamento va | `mart_contratos_mensual_sale_de_la_estrella` |
| Un contrato firmado sin su valor en pesos constantes: falta un mes en medio del seed `ipc` | `fct_contratos_con_valor_constante` |
| Un contrato firmado sin salario mínimo: falta un año en medio del seed `smmlv` | `firmados_con_salario_minimo` |
| Unos umbrales de la regla de alerta R08 en pesos de otro mes, o sin una MAD con la que dividir | `umbrales_valor_con_su_base`, `umbrales_valor_con_mad` |
| Un proceso competitivo que falta en `ind_proceso`, sobra, o no lleva a su entidad, su modalidad o su fecha. También uno con un contrato firmado y una modalidad sin clasificar: podría ser competitivo | `ind_proceso_esta_completo`, `ind_proceso_con_entidad`, `ind_proceso_con_modalidad`, `ind_proceso_con_fecha` |
| Proveedores cuyas partes del valor de una entidad no suman uno | `participaciones_suman_uno` |
| Una alerta para revisión que falta, se repite, no trae su valor, su umbral o su frase, o no lleva a su contrato o a su regla | `alertas_se_explican`, `fct_alertas_con_contrato`, `fct_alertas_con_regla`, `evaluacion_con_regla` |
| Una alerta de un proveedor protegido: su contrato lleva a su nombre en SECOP II | `alertas_sin_protegidos` |
| Un contrato firmado sin puntaje, o con un puntaje o una prioridad que no salen de sus alertas | `prioridad_sale_de_sus_alertas` |
| Un indicador que falta o se repite, que no suma los mismos contratos que la estrella o que no lleva a su entidad o a su año | `ind_entidad_anual_grano_unico`, `ind_entidad_anual_cuadra`, `ind_entidad_anual_con_entidad`, `ind_entidad_anual_con_fecha` |
| Un indicador sin valor y sin una nota que diga por qué, con un valor que no sale de su numerador y su denominador, o sin totales cuando sí se puede juntar | `ind_entidad_anual_se_explica` |
| Un indicador fuera de su rango: una participación de 0 a 1, una razón desde 0, el HHI de 0 a 10.000 | `participaciones_entre_0_y_1`, `razones_desde_0`, `hhi_entre_0_y_10000`, `entre` |
| Un calendario al que le falta un día entre el 1 de enero de 2015 y el 31 de diciembre de 2027, o con un año sin festivos | `dim_fecha_sin_huecos` |
| Un mart que no suma lo mismo que el staging en cada mes, departamento y modalidad, o con un grupo repetido | `mart_contratos_mensual_concilia_con_staging`, `mart_contratos_mensual_grano_unico` |

| Avisa | Prueba |
|---|---|
| Una modalidad, una causal de la contratación directa, un estado, un tipo de documento, una fase, un tipo de adición o un tipo de empresa que el proyecto no conoce | `contratos_modalidad_conocida`, `contratos_causal_conocida`, `contratos_estado_conocido`, `contratos_tipo_de_documento_conocido`, `procesos_modalidad_conocida`, `procesos_fase_conocida`, `adiciones_tipo_conocido`, `modificaciones_estado_conocido`, `proveedores_tipo_conocido` |
| Una clase UNSPSC sin nombre | `contratos_clase_con_nombre` |
| Una entidad que cambia de NIT, nombre, departamento, ciudad, orden, sector o rama. Si cambia el departamento, además se detiene: el mart mensual y la estrella ya no darían lo mismo | `entidades_sin_cambios` |
| Un contrato sin su proveedor en el registro o sin su proceso | `contratos_proveedor_registrado`, `contratos_con_proceso` |
| Un valor cero o negativo, o una fecha fuera de rango (antes de 2015, o más de diez años después de la foto) | `contratos_valor_positivo`, `contratos_fechas_en_rango` |
| Un mes que el DANE ya publicó y que falta en el seed `ipc` | `ipc_al_dia` |
| Un año que ya empezó y que falta en el seed `smmlv` | `smmlv_al_dia` |
| Unos umbrales de la regla de alerta R08 con más de un año, o a los que les falta el grupo de más del 1 % de los contratos | `umbrales_valor_al_dia` |
| Una tabla con más de diez días sin datos nuevos | `make frescura` |

Hoy `make build` da cinco avisos: 2.943 contratos sin su proveedor en el registro (N02), 654 con valor cero (Q02), 41 sin proceso (N07), 10 con una fecha fuera de rango y 6 con una clase UNSPSC sin nombre.

## Frescura de la fuente

`make frescura` mira la fecha más reciente de cada tabla y avisa si tiene más de diez días. No detiene nada: la fuente se atrasa sola y repetir la descarga no lo arregla. `make pipeline` la corre después de bajar la foto. Hoy avisa solo por modificaciones, que va hasta el 9 de diciembre.

## Seeds: las tablas que se mantienen a mano

Un *seed* es un CSV pequeño que se versiona con el código (`transform/seeds/`) y que `make build` carga en la base.

| Seed | Qué trae | Fuente | Cuándo se actualiza |
|---|---|---|---|
| `smmlv` | Salario mínimo por año, 2015–2027 | El decreto de cada año, con su enlace | Al salir el decreto del año siguiente ([cómo](operacion.md#qué-viene)) |
| `ipc` | Índice de precios por mes, desde enero de 2015 | DANE, serie de empalme (base diciembre de 2018 = 100) | Con cada boletín mensual ([cómo](operacion.md#qué-viene)) |
| `festivos` | Festivos de 2015 a 2027 | Ley 51 de 1983 y Ley 2578 de 2026 | Si cambia la ley o hacen falta más años |
| `ley_garantias` | Periodos en que se restringe la contratación por elecciones | Ley 996 de 2005 y las fechas de cada elección | Al fijarse una elección |
| `mapa_modalidades` | El grupo de cada modalidad | Propia | Si `make build` avisa de una modalidad nueva, o se detiene por ella |
| `mapa_causales` | Las causales de la contratación directa, y en cuáles hay con quién competir | Propia | Si `make build` avisa de una causal nueva |
| `mapa_fases` | La fase de cada proceso, en español | Propia | Si `make build` avisa de una fase nueva |
| `mapa_tipos_empresa` | Los tipos de empresa del registro, y cuáles muestran su nombre ([ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md)) | Propia | Si `make build` avisa de un tipo nuevo |
| `plazos_minimos` | Cuántos días hábiles hay, como mínimo, para presentar ofertas en cada modalidad | Decreto 1082 de 2015, Ley 1474 de 2011 y Decreto 1860 de 2021 | Si cambia la norma |
| `reglas_alerta` | Las reglas de alerta, con su peso, su umbral y su norma | Propia | Al cambiar una regla: se agrega otra versión |
| `reglas_calidad` | Estas reglas, con su tratamiento y su tope | Propia | Al cambiar una regla |
| `umbrales_valor` | Cuánto suelen valer los contratos parecidos, para la regla de alerta R08 | Propia, con los contratos de la foto | Con `make umbrales`, si `make build` avisa ([cómo](operacion.md#qué-viene)) |
| `unspsc` | Nombre de cada clase UNSPSC, su familia y su grupo | SECOP I ([`f789-7hwg`](https://www.datos.gov.co/d/f789-7hwg)), CC BY-SA 4.0 | Con `make unspsc`, si `make build` avisa de una clase nueva |

`unspsc` trae 1.088 de las 1.091 clases que usan los contratos: SECOP I tampoco les pone nombre a las otras tres.

Los enlaces a cada norma están en los propios CSV y en [`_seeds.yml`](../transform/seeds/_seeds.yml).

## Límites conocidos

- **Solo se detecta lo que tiene una regla.** Un valor equivocado pero posible, como un contrato de $50 millones escrito por $5 millones, pasa sin aviso.
- **No se compara con los documentos.** El radar lee los datos abiertos, no el expediente. Para sacar una conclusión sobre un contrato hay que abrirlo en SECOP II.
- **El mart mensual suma todo**, también los valores extremos y los ceros. Los [indicadores](indicadores.md) dicen qué contratos usa cada uno.
- **Los montos se guardan con centavos.** En 29 contratos el pago adelantado trae más de dos decimales, y se redondea.
- **Una fecha no tiene zona horaria verificada:** `fecha_de_carga` en modificaciones. Puede correrse unas horas.
- **Once documentos de once dígitos quedan como vienen** (17 contratos). Una cédula tiene máximo diez, así que sobra uno, pero no se sabe cuál. En otros 8 sí se supo: el último era su dígito de verificación, y se quitó. También quedan como vienen los 6 que empiezan por cero (12 contratos).
- **Dos seeds dependen de una decisión judicial.** Hay un proceso de nulidad contra el decreto del salario mínimo de 2026 ([Consejo de Estado, 2026-00004](https://normograma.mintic.gov.co/mintic/compilacion/docs/decreto_0159_2026.htm)). Y la ley que creó el festivo del 9 de julio está [demandada ante la Corte Constitucional](https://www.lasillavacia.com/en-vivo/demanda-pide-a-la-corte-constitucional-tumbar-el-festivo-del-9-de-julio/) desde junio de 2026, según la prensa. Al 22 de diciembre de 2026 no encontré un fallo en ninguno de los dos. Si uno cae, se corrige la fila de 2026 de `smmlv` o se quita la de 2027 de `festivos`, y cambian las [alertas](alertas.md) de esos años que miden en salarios mínimos (R01, R05 y R07) o en días hábiles (R04).
- **El percentil de Q05 depende de la foto.** Si llegan contratos más grandes, un contrato marcado hoy puede no estarlo mañana.
