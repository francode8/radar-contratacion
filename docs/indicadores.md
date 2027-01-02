# Los indicadores

> **Estado:** F8 · 23-dic-2026.
> **Cifras:** la foto del 22-dic-2026, con los contratos del Atlántico de todos los años.
> **Qué son:** señales calculadas con datos públicos de SECOP II. Describen cómo contrata una entidad. No dicen si lo hace bien o mal, ni prueban una irregularidad: algo atípico puede tener una causa legítima o ser un error de captura. Antes de sacar conclusiones, se lee el expediente en SECOP II.

Salen en dos archivos, que se publican cada semana con los demás:

| Archivo | Una fila es… | Trae |
|---|---|---|
| `ind_entidad_anual` | una medida de una entidad, en un año y un ámbito | I01 a I08, I10 e I12 |
| `ind_proceso` | un proceso competitivo que terminó en contrato | I09, y los oferentes de I04 |

## Cómo se lee una fila

| anio | ambito | indicador | medida | numerador | denominador | valor | n_base | n_total | nota |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| 2025 | Todos | I04 | `pct_un_oferente` | 5 | 47 | 0,106383 | 47 | 47 | |
| 2025 | Todos | I10 | `pct_contratos_vispera_garantias` | | | | 62 | 62 | Año sin restricción |

La primera dice: de 47 procesos, 5 tuvieron un solo oferente, el 10,6 %. La segunda no muestra un valor, y la nota dice por qué.

- **`valor` no se suma ni se promedia.** Para juntar entidades o años se suman los numeradores, se suman los denominadores y se divide. Una fila sin numerador no se puede juntar: son las de I05 e I06, las de I10 en un año sin restricción o que no ha terminado, y las de I12 que dicen «Por privacidad». El mínimo de 30 se mira otra vez, en la suma de `n_base` de las filas que entran.
- **`n_base` y `n_total` dicen la cobertura:** cuántos contratos, o procesos, traen el dato y cuántos hay.
- **`unidad`:** una «participación» va de 0 a 1. Una «razón» puede pasar de 1. El HHI va en puntos, de 0 a 10.000.

### Las notas

| Nota | Qué quiere decir |
|---|---|
| «Año sin restricción» | Ese año no hubo restricción a la contratación directa (I10) |
| «Año incompleto» | El año no ha terminado, y falta diciembre (I10) |
| «Menos de 30 contratos» | Son tan pocos que uno solo mueve mucho el resultado |
| «Menos de 30 procesos» | Lo mismo, en I04 |
| «Por privacidad» | Con los totales casi se sabría si el contrato de una persona está en prioridad Alta (I12) |
| «El denominador es cero» | No hay con qué comparar: todos los contratos valen cero, por ejemplo |
| «IPC provisional» | El valor sí se muestra. Algún contrato es de un mes que todavía no tiene índice, y usa el último publicado |

### Los ámbitos

| Ámbito | Contratos firmados | Valor | Para qué sirve |
|---|---:|---:|---|
| «Todos» | 191.548 | $32,4 billones | El punto de partida |
| «Sin prestación de servicios» | 20.859 | $20,8 billones | Ver lo demás: el 89 % de los contratos son de prestación de servicios |
| «Sin extremos» | 191.361 | $18,9 billones | Que unos pocos contratos no tapen al resto |
| «Sin prestación de servicios ni extremos» | 20.712 | $8,8 billones | Las dos cosas |

Si una entidad no firmó contratos de un ámbito ese año, no tiene filas en él. I04, que cuenta procesos, e I12 solo van en «Todos».

## Lo que vale para todos

- **Entidad.** Es su NIT y su código de SECOP II. Dos NIT tienen varios códigos, y cada código compra por su cuenta.
- **Año.** El de la firma; en I04, el de la publicación del proceso. Los 2.133 contratos sin firma no tienen año y no entran (regla E01).
- **`anio_completo`.** Es verdadero si el año terminó diez días antes de la foto, o más, porque las firmas tardan en llegar: en la foto del 22 de diciembre, la última es del 17.
- **Mínimo 30.** Se cuenta en la base de cada medida. En «Todos» quedan a la vista 303 de 562 casillas (una entidad en un año), con el 99 % de los contratos. Sin prestación de servicios, 132 de 520, con el 85 %. I01 se muestra siempre, porque es un conteo.
- **Valor.** Es el de hoy, con sus adiciones. Uno negativo, hoy o al firmarse, contaría como contrato y sumaría cero; en esta foto no hay ninguno.
- **Pesos constantes.** Son de diciembre de 2025, con el IPC del DANE: valor × índice de diciembre de 2025 ÷ índice del mes de la firma. $100 de diciembre de 2018 son $152 de diciembre de 2025.
- **Extremo.** Lo marca la regla Q05: $100 mil millones o más, o sobre el percentil 99,9. Son 191 contratos, y los 187 firmados suman el 41,5 % del valor. Un extremo no es un error por sí mismo: en 183, el valor adjudicado o el precio base de su proceso es parecido (entre la mitad y el doble). Los otros 8 son los primeros por revisar en SECOP II.
- **Una cifra puede cambiar de una semana a otra.** Una modificación cambia el valor o el plazo de un contrato viejo, el percentil de Q05 se corre un poco o llega el índice de un mes que estaba provisional.

## Las fichas

«En el Atlántico» junta todas las entidades y todos los años, salvo que diga otra cosa. El ejemplo es siempre la misma entidad en 2025, y sale de [las consultas del final](#el-ejemplo-desde-el-parquet-crudo).

### I01 · Contratos y valor

**Qué mide.** Cuántos contratos firmó la entidad ese año y cuánto valen hoy.

| Medida | Cuenta |
|---|---|
| `contratos` | Contratos firmados |
| `valor` | Σ valor, en pesos corrientes: los del día de cada firma |
| `valor_constante` | Σ valor, en pesos de diciembre de 2025 |

**Cómo se lee.** Para comparar años se usan los pesos constantes: con los corrientes, parte del aumento es inflación.

**Límites.**

- Entrar a SECOP II no es contratar más. En 2020 firmaron 27 entidades y en 2026, 80, y el primer año de cada una suele estar incompleto. El [tercer hallazgo](hallazgos_preliminares.md) separa las dos cosas.
- Unos pocos contratos pesan mucho: conviene leer el valor en «Sin extremos».
- Las adiciones pasan a pesos constantes con el índice del mes de la firma, aunque hayan llegado después.

**En el Atlántico:**

| Año | Contratos | Entidades | Valor constante, sin extremos (miles de millones) |
|---|---:|---:|---:|
| 2020 | 10.371 | 27 | 1.683 |
| 2021 | 20.685 | 48 | 2.914 |
| 2022 | 25.357 | 94 | 3.161 |
| 2023 | 33.565 | 102 | 2.964 |
| 2024 | 26.592 | 79 | 3.553 |
| 2025 | 31.793 | 77 | 3.599 |
| 2026 (hasta el 17 de diciembre) | 39.786 | 80 | 3.452 |

**Ejemplo.** 62 contratos por $6.843.662.391, que son $6.936.740.513 de diciembre de 2025.

### I02 · Peso de la contratación directa

**Qué mide.** Qué parte de lo que firma la entidad va por contratación directa: la modalidad en la que escoge al contratista sin una convocatoria abierta, por una causal que trae la ley.

| Medida | Cuenta |
|---|---|
| `pct_contratos_directa` | Contratos directos ÷ contratos |
| `pct_valor_directa` | Su valor ÷ el valor de todos |

**Cómo se lee.** Siempre con y sin prestación de servicios. El 97,6 % de los contratos directos son de prestación de servicios, y el 96,3 % de esos son con personas naturales. Con ellos, la directa es el 84,5 % de los contratos; sin ellos, el 18,4 %.

**Límites.**

- Un porcentaje alto no es una señal por sí solo: depende de qué contrata la entidad.
- En valor mandan pocos contratos. Los 3.834 directos que no son de prestación de servicios suman el 57,5 % del valor directo; sin los extremos, el 25,3 %.

**En el Atlántico,** porcentaje de los contratos que son directos:

| Año | Todos | Sin prestación de servicios |
|---|---:|---:|
| 2020 | 88,8 | 36,1 |
| 2021 | 92,9 | 38,8 |
| 2022 | 85,9 | 18,7 |
| 2023 | 77,2 | 9,4 |
| 2024 | 84,8 | 27,3 |
| 2025 | 80,7 | 14,7 |
| 2026 | 88,6 | 16,4 |

**Ejemplo.** 14 de 62 contratos son directos: el 22,6 %. Ninguno es de prestación de servicios, así que sin ella son 14 de 36: el 38,9 %.

### I03 · Peso del régimen especial

**Qué mide.** Qué parte de lo que firma la entidad va por régimen especial: reglas propias, distintas de las de la Ley 80. Así contratan legítimamente los hospitales públicos, las universidades y las empresas de servicios públicos, por ejemplo.

| Medida | Cuenta |
|---|---|
| `pct_contratos_regimen_especial` | Contratos de régimen especial ÷ contratos |
| `pct_valor_regimen_especial` | Su valor ÷ el valor de todos |

**Cómo se lee.** Casi siempre es todo o nada: de 303 casillas, en 43 pasa del 90 % y en 248 no llega al 10 %. Dice qué tipo de entidad es, más que cómo decidió contratar.

**Límites.** Una entidad de régimen especial no se compara con una alcaldía en I02 ni en I04: no usan las mismas modalidades.

**En el Atlántico.** El 10,3 % de los contratos y el 15,9 % del valor. Sin prestación de servicios, el 57,4 % de los contratos.

**Ejemplo.** 0 de 62 contratos.

### I04 · Competencia

**Qué mide.** Cuántos proveedores se presentan a los procesos competitivos de la entidad.

| Medida | Cuenta |
|---|---|
| `oferentes_promedio` | Oferentes ÷ procesos con ese dato |
| `pct_un_oferente` | Procesos con un solo oferente ÷ procesos con ese dato |

**Cómo se lee.** El promedio lo suben unos pocos procesos con muchos oferentes: en el Atlántico es 3,9, pero la mitad de los procesos tuvo 2 o menos. Cuenta procesos y no contratos, porque un proceso puede dar varios. Entran las siete modalidades competitivas, que están en la tabla de I09.

**Límites.**

- Solo están los procesos que terminaron en contrato. Los desiertos no se ven. En 55, el contrato todavía no está firmado.
- Si un proceso dice cero oferentes y tiene contrato, el dato está errado: sale de la cuenta (regla N19). Son 230, y 196 son de 2022.
- Cada modalidad tiene su nivel. Si cambia la mezcla de modalidades, cambia el indicador, aunque la competencia sea la misma. Por modalidad se calcula desde `ind_proceso`.
- Un solo oferente es común en mercados pequeños o muy especializados.

**En el Atlántico.** 3.144 de 9.333 procesos tuvieron un solo oferente: el 33,7 %.

**Ejemplo.** 333 oferentes en 47 procesos: 7,1 en promedio. En 5 se presentó uno solo: el 10,6 %.

### I05 · Concentración en los mayores proveedores

**Qué mide.** Qué parte del valor del año reúnen el proveedor más grande y los cinco más grandes.

| Medida | Cuenta |
|---|---|
| `pct_mayor_proveedor` | Valor del mayor proveedor ÷ valor de todos |
| `pct_cinco_mayores` | Valor de los cinco mayores ÷ valor de todos |

**Cómo se lee.** Con `pct_cinco_mayores` en 0,60, cinco proveedores reúnen el 60 % del valor.

**Límites.**

- Con pocos contratos la concentración es alta por construcción: con tres, alguno pesa al menos un tercio. Por eso el mínimo de 30.
- Un consorcio cuenta como otro proveedor, aunque sus miembros también contraten por su cuenta. Son 879 contratos, con el 18,2 % del valor: la concentración real puede ser mayor.
- Un contrato que no dice quién es su proveedor queda fuera del reparto, porque juntos parecerían uno solo. En esta foto no hay ninguno.
- La prestación de servicios reparte el valor entre muchas personas y la baja. Para ver a los demás proveedores se usa «Sin prestación de servicios».

**En el Atlántico.** En la casilla del medio (la mediana), el mayor proveedor tiene el 15,9 % del valor y los cinco mayores, el 43,5 %. Sin prestación de servicios, el 26,7 % y el 64,3 %.

**Ejemplo.** De 53 proveedores, el mayor tiene el 24,9 % del valor y los cinco mayores, el 61,9 %.

### I06 · HHI

**Qué mide.** La concentración de todos los proveedores en un solo número: el índice Herfindahl-Hirschman.

| Medida | Cuenta |
|---|---|
| `hhi` | Σ (parte de cada proveedor en el valor, en %)² |

**Por qué al cuadrado.** Sin el cuadrado, la suma siempre da 100 y no dice nada. Con él, el grande pesa más que su tamaño: una parte de 50 aporta 2.500, y una de 5, solo 25.

| Cómo se reparte el valor | Cuenta | HHI |
|---|---|---:|
| Un proveedor con todo | 100² | 10.000 |
| Uno con 70 % y tres con 10 % | 70² + 3 × 10² | 5.200 |
| Dos, por mitades | 2 × 50² | 5.000 |
| Cien, con 1 % cada uno | 100 × 1² | 100 |

**Cómo se lee.** 10.000 ÷ HHI dice a cuántos proveedores iguales equivale: 2.000 es como repartir entre cinco. I05 mira solo a los primeros; el HHI, a todos.

**Cuánto es alto.** No hay una norma para las compras de una entidad, y por eso la tabla no pone etiquetas. Los cortes que se suelen citar, 1.500 y 2.500, son de la guía de fusiones de empresas de Estados Unidos de 2010; la de 2023 volvió a [1.000 y 1.800](https://www.justice.gov/atr/herfindahl-hirschman-index). Es mejor comparar a una entidad con ella misma en otros años, o con la mediana del Atlántico: 581 en «Todos» y 1.245 sin prestación de servicios.

**Límites.** Los de I05. En Power BI, la medida `HHI entidad` del [diseño técnico](diseno_tecnico.md#13-tablero-power-bi) hace la misma cuenta para una entidad, pero no aplica el mínimo de 30.

**Ejemplo.** 1.233 puntos: como repartir entre ocho proveedores iguales.

### I07 · Adiciones en valor

**Qué mide.** Cuánto cambió el valor de los contratos después de firmarse.

| Medida | Cuenta |
|---|---|
| `pct_contratos_con_adicion` | Contratos que valen más que al firmarse ÷ contratos con valor inicial |
| `razon_adiciones` | Σ lo que subió ÷ Σ valor inicial |
| `razon_reducciones` | Σ lo que bajó ÷ Σ valor inicial |

**Cómo se lee.** Lo que sube y lo que baja van aparte: juntos, uno taparía al otro. Una `razon_adiciones` de 0,14 dice que las adiciones suman el 14 % de lo que se firmó.

**Límites.**

- La fuente no trae el valor inicial: se estima ([diseño, §7](diseno_tecnico.md#decisiones-de-modelado)). Falta en 25.229 contratos firmados, y no son cualquiera: 24.219 tienen cambios publicados. El porcentaje real está entre el 11,3 %, si ninguno subió, y el 24,5 %, si subieron todos.
- Un contrato reciente todavía puede cambiar: el último año suele salir más bajo.
- Una adición es legal y puede tener muchas causas.

**En el Atlántico.** Subieron 21.646 de 166.319 contratos: el 13,0 %. Lo que subió suma el 13,7 % del valor inicial, y lo que bajó, el 0,4 %.

**Ejemplo.** Subieron 23 de 62 contratos: el 37,1 %. Son $1.437 millones sobre $5.467 millones: el 26,3 %. Lo que bajó son $60 millones: el 1,1 %.

### I08 · Extensiones de plazo

**Qué mide.** Cuánto se alargaron los contratos después de firmarse.

| Medida | Cuenta |
|---|---|
| `pct_contratos_con_dias` | Contratos que terminan después de lo pactado al firmar ÷ contratos con plazo conocido |
| `razon_dias` | Σ días adicionados ÷ Σ plazo inicial |

**Cómo se lee.** Una `razon_dias` de 0,08 dice que los días adicionados suman el 8 % de los pactados. Un contrato largo pesa más que uno corto.

**Límites.**

- Los días son el fin de hoy menos el fin pactado al firmar. La columna de la fuente solo trae los de la última modificación: se queda en 24.381 contratos de los 34.485 que se alargaron.
- 108 contratos terminaron antes. Cuentan como contratos sin días y no restan.
- En 5.684 contratos firmados no se conoce el plazo inicial.

**En el Atlántico.** Se alargaron 34.485 de 185.864 contratos: el 18,6 %. Los días suman el 8,3 % del plazo inicial.

**Ejemplo.** Se alargaron 27 de 62 contratos: el 43,5 %. Son 2.505 días sobre 10.014: el 25,0 %.

### I09 · Ventana de ofertas

**Qué mide.** Cuántos días de calendario hubo entre la publicación de un proceso y el cierre para presentar ofertas. Es la columna `ventana_dias` de `ind_proceso`, una por proceso: no se resume por entidad.

**Cómo se lee.** Solo dentro de la misma modalidad, porque cada una tiene sus plazos. El percentil 10 dice cuántos días tuvo, como mucho, el 10 % de los procesos con menos plazo. «Con dato» son los que dicen cuántos se presentaron: de ellos sale el porcentaje. Con menos de 30, la fila queda vacía.

| Modalidad | Procesos | Con dato | Un solo oferente | Días (mediana) | Días (percentil 10) |
|---|---:|---:|---:|---:|---:|
| Mínima cuantía | 7.056 | 6.878 | 32,9 % | 5 | 2 |
| Selección abreviada de menor cuantía | 1.486 | 1.455 | 40,5 % | 5 | 2 |
| Selección abreviada por subasta inversa | 472 | 460 | 25,9 % | 9 | 6 |
| Licitación pública | 215 | 212 | 41,5 % | 13 | 9 |
| Concurso de méritos abierto | 172 | 168 | 31,0 % | 9 | 6 |
| Licitación pública de obra | 149 | 147 | 16,3 % | 15 | 11 |
| Selección abreviada de menor cuantía, sin manifestación de interés | 13 | 13 | — | — | — |

**Límites.**

- Como en I04, solo están los procesos que terminaron en contrato.
- En 3 procesos no se puede medir: uno no dice cuándo cierra y dos dicen que cerraron antes de publicarse (regla N20).
- En 25 procesos es cero: abrieron y cerraron el mismo día. Puede ser una fecha mal escrita o un proceso que se volvió a abrir.

**Ejemplo.** Los 47 procesos dieron entre 3 y 15 días. La mitad dio 6 o menos.

### I10 · Estacionalidad

**Qué mide.** Qué parte del año se firma en dos momentos: en diciembre, y justo antes de que la Ley de Garantías restrinja la contratación directa.

| Medida | Cuenta |
|---|---|
| `pct_contratos_diciembre` | Contratos firmados en diciembre ÷ los del año |
| `pct_valor_diciembre` | Su valor ÷ el del año |
| `pct_contratos_vispera_garantias` | Contratos firmados en la víspera ÷ los del año |
| `pct_valor_vispera_garantias` | Su valor ÷ el del año |

**Cómo se lee.** La víspera son los 30 días antes de la restricción, sin salir del año. La restricción empezó el 27 de enero de 2018, el 29 de enero de 2022 y el 31 de enero de 2026, así que la víspera va del 1 de enero al día anterior. Si las firmas se repartieran por igual, cada mes tendría el 8,3 %.

**Límites.**

- Firmar en diciembre es frecuente, porque el presupuesto es de un año. Adelantarse a una restricción es previsible y legal.
- Cuenta todos los contratos, no solo los directos.
- No mide la otra restricción, la de los convenios antes de las elecciones territoriales: aplica solo a algunas entidades y a un tipo de contrato.
- El año en que una entidad empieza a usar SECOP II está incompleto, y su diciembre pesa más.

**En el Atlántico,** porcentaje de los contratos del año:

| Año | En diciembre | En la víspera |
|---|---:|---:|
| 2018 | 16,5 | 11,1 |
| 2019 | 4,5 | — |
| 2020 | 5,7 | — |
| 2021 | 4,2 | — |
| 2022 | 5,7 | 48,0 |
| 2023 | 2,9 | — |
| 2024 | 6,5 | — |
| 2025 | 3,4 | — |
| 2026 | incompleto | incompleto |

**Ejemplo.** 1 de 62 contratos se firmó en diciembre: el 1,6 %, con el 0,7 % del valor. En 2025 no hubo restricción.

### I11 · Ejecución financiera

**No se publica.** Sería el valor pagado ÷ el valor facturado, pero depende de que cada entidad registre sus facturas y sus pagos en SECOP II, y muchas no lo hacen. El 23,4 % de los contratos firmados no tiene nada facturado y el 56,8 %, nada pagado. De 2020 a 2025, 112 de 427 casillas no tienen ni una factura. Por entidad, diría quién registra sus pagos, no quién paga.

| Año | Contratos con algo facturado | Con algo pagado | Pagado ÷ facturado |
|---|---:|---:|---:|
| 2020 | 62,5 % | 42,5 % | 20,6 % |
| 2021 | 74,5 % | 47,9 % | 38,8 % |
| 2022 | 79,1 % | 47,3 % | 46,1 % |
| 2023 | 72,4 % | 39,9 % | 56,1 % |
| 2024 | 84,3 % | 60,8 % | 43,0 % |
| 2025 | 83,2 % | 50,5 % | 29,4 % |
| 2026 | 75,5 % | 23,6 % | 15,7 % |

### I12 · Exposición a alertas

**Qué mide.** Qué parte de los contratos de la entidad quedó en prioridad Alta: los primeros que merecen una segunda mirada, según las [reglas de alerta](alertas.md).

| Medida | Cuenta |
|---|---|
| `pct_competitivos_alta` | Competitivos en prioridad Alta ÷ competitivos |
| `pct_directos_alta` | Directos en prioridad Alta ÷ directos |

**Cómo se lee.** Dice por dónde empezar a revisar, no qué entidad contrata peor. Son dos medidas porque a los competitivos los miran más reglas: en una sola, una entidad saldría mejor por no abrir procesos a competencia. Cuenta también los contratos con personas, que no se listan uno por uno ([ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md)).

**Límites.**

- Es un piso. A 5.721 de los 9.944 competitivos y a 30.167 de los 161.797 directos les falta evaluar alguna regla. Siguen en el denominador: sin ellos quedarían muy pocas casillas.
- Un año reciente sale más bajo. Casi todas las Altas competitivas cambiaron de valor o de plazo después de la firma, y eso toma tiempo: lo ha hecho el 35,7 % de los de 2025 y el 11,9 % de los de 2026.
- El régimen especial no tiene esta medida: solo lo miran dos o tres reglas.
- No va en valor. Al restar los contratos que sí se listan, se sabría cuánto vale el de una persona.
- **«Por privacidad».** Las Altas de las empresas se listan, así que una resta dice cuántas son de proveedores protegidos. La casilla se tapa si tiene de uno a cuatro contratos con ellos, o si más de la mitad de los suyos está en Alta. Son 194 de 1.124, y 10 de ellas tienen 30 contratos o más. Hay un caso que la nota no esconde: con cinco protegidos o más, taparla dice que más de la mitad está en Alta. Hoy no pasa en ninguna.

**En el Atlántico.** 1.050 de 9.944 competitivos: el 10,6 %. De los directos, 217 de 161.797: el 0,13 %. Por año, en porcentaje y con las casillas que no se tapan:

| Año | Competitivos en Alta | Directos en Alta |
|---|---:|---:|
| 2020 | 7,9 | 0,26 |
| 2021 | 12,7 | 0,22 |
| 2022 | 13,7 | 0,25 |
| 2023 | 14,5 | 0,08 |
| 2024 | 12,6 | 0,11 |
| 2025 | 14,6 | 0,09 |
| 2026 | 4,7 | 0,08 |

**Ejemplo.** 1 de 47 competitivos: el 2,1 %. De 14 directos, ninguno, y con menos de 30 el porcentaje no se muestra. No sale de las consultas del final: cada regla tiene la suya en [Las alertas](alertas.md#repetirlas-desde-el-parquet-crudo).

## El ejemplo, desde el Parquet crudo

Es la casilla de 2025 con menos contratos, entre las que muestran todo lo que se puede mostrar ese año: 62 contratos y 47 procesos. Se escogió por corta, no por su resultado. La entidad va por su código de SECOP II.

Las cuatro consultas leen los archivos como llegaron de la API y no usan el SQL del proyecto. Son para esta casilla: no traen las reglas del modelo para casos que aquí no aparecen, como un contrato en cero o un proceso que dice cero oferentes. Para repetirlas, con esa foto en `data/raw/`, copia una en `data/consulta.sql` (Git no lo sigue) y corre:

```bash
uv run --locked python -c "import duckdb; duckdb.sql(open('data/consulta.sql').read()).show(max_width=250)"
```

**1. Contar y sumar: I01, I02, I03 e I10**

```sql
with casilla as (
    select
        date_trunc('month', cast(fecha_de_firma as date)) as mes,
        modalidad_de_contratacion ilike 'contratación directa%' as directo,
        modalidad_de_contratacion ilike 'contratación régimen especial%' as especial,
        tipo_de_contrato = 'Prestación de servicios' as servicios,
        cast(valor_del_contrato as decimal(18, 2)) as valor
    from 'data/raw/contratos/fecha_extraccion=2026-12-22/contratos.parquet'
    where codigo_entidad = '700661036' and fecha_de_firma like '2025-%'
)
select
    count(*) as contratos,
    sum(valor) as valor,
    sum(valor * 152.27 / indice) as valor_constante,
    count(*) filter (directo) as directos,
    count(*) filter (not servicios) as sin_servicios,
    count(*) filter (directo and not servicios) as directos_sin_servicios,
    count(*) filter (especial) as especiales,
    count(*) filter (month(casilla.mes) = 12) as en_diciembre,
    sum(valor) filter (month(casilla.mes) = 12) as valor_en_diciembre
from casilla
inner join 'transform/seeds/ipc.csv' as ipc on casilla.mes = ipc.mes
```

**2. Repartir entre proveedores: I05 e I06**

```sql
with proveedores as (
    select documento_proveedor, sum(cast(valor_del_contrato as decimal(18, 2))) as valor
    from 'data/raw/contratos/fecha_extraccion=2026-12-22/contratos.parquet'
    where codigo_entidad = '700661036' and fecha_de_firma like '2025-%'
    group by documento_proveedor
),
partes as (
    select
        100 * valor / sum(valor) over () as parte,
        row_number() over (order by valor desc) as puesto
    from proveedores
)
select
    count(*) as proveedores,
    max(parte) as el_mayor,
    sum(parte) filter (puesto <= 5) as los_cinco_mayores,
    sum(parte * parte) as hhi
from partes
```

**3. Mirar los procesos: I04 e I09**

```sql
with avisos as (
    select distinct regexp_extract(urlproceso, 'CO1[.]NTC[.][0-9]+') as aviso
    from 'data/raw/contratos/fecha_extraccion=2026-12-22/contratos.parquet'
    where codigo_entidad = '700661036'
),
procesos as (
    select
        modalidad_de_contratacion as modalidad,
        cast(proveedores_unicos_con as integer) as oferentes,
        cast(fecha_de_recepcion_de as date) - cast(fecha_de_publicacion_del as date) as dias
    from 'data/raw/procesos/fecha_extraccion=2026-12-22/procesos.parquet'
    where
        regexp_extract(urlproceso, 'CO1[.]NTC[.][0-9]+') in (from avisos)
        and fecha_de_publicacion_del like '2025-%'
)
select
    modalidad,
    count(*) as procesos,
    sum(oferentes) as oferentes,
    count(*) filter (oferentes = 1) as con_uno,
    median(dias) as mediana_dias,
    min(dias) as minimo,
    max(dias) as maximo
from procesos
where modalidad not ilike 'contratación%' and modalidad not ilike 'enajenación%'
group by rollup (modalidad)
order by procesos desc
```

**4. Comparar con el día de la firma: I07 e I08**

```sql
with casilla as (
    select
        id_contrato,
        regexp_extract(urlproceso, 'CO1[.]NTC[.][0-9]+') as aviso,
        cast(valor_del_contrato as decimal(18, 2)) as valor,
        cast(fecha_de_inicio_del_contrato as date) as inicio,
        cast(fecha_de_fin_del_contrato as date) as fin
    from 'data/raw/contratos/fecha_extraccion=2026-12-22/contratos.parquet'
    where codigo_entidad = '700661036' and fecha_de_firma like '2025-%'
),
-- Lo que se adjudicó en el proceso o, si no lo dice, su precio base.
precios as (
    select
        regexp_extract(urlproceso, 'CO1[.]NTC[.][0-9]+') as aviso,
        coalesce(
            nullif(cast(valor_total_adjudicacion as decimal(18, 2)), 0),
            cast(precio_base as decimal(18, 2))
        ) as precio
    from 'data/raw/procesos/fecha_extraccion=2026-12-22/procesos.parquet'
    where codigo_entidad = '700661036'
),
-- Cómo quedó el contrato con su primer cambio. Las horas vienen en UTC: Colombia va cinco atrás.
primer_cambio as (
    select
        cambios.id_contrato,
        cast(cast(fecha_inicio_contrato as timestamp) - interval 5 hour as date) as inicio,
        cast(cast(fecha_fin_contrato as timestamp) - interval 5 hour as date)
        - if(tipo = 'Modificacion General', cast(dias_extendidos as integer), 0) as fin
    from 'data/raw/modificaciones/fecha_extraccion=2026-12-22/modificaciones.parquet' as cambios
    left join 'data/raw/adiciones/fecha_extraccion=2026-12-22/adiciones.parquet' as adiciones
        on cambios.identificador_modificacion = adiciones.identificador
    where estado_modificacion = 'Publicado'
    qualify
        row_number() over (
            partition by cambios.id_contrato
            order by fecha_de_aprobacion, fecha_version, cast(numero_version as integer)
        ) = 1
),
-- Sin cambios publicados, el valor y el fin de hoy son los de la firma.
firmados as (
    select
        casilla.valor,
        if(primer_cambio.id_contrato is null, casilla.valor, precios.precio) as valor_inicial,
        coalesce(primer_cambio.fin, casilla.fin)
        - coalesce(primer_cambio.inicio, casilla.inicio) as plazo_inicial,
        casilla.fin - coalesce(primer_cambio.fin, casilla.fin) as dias
    from casilla
    left join precios on casilla.aviso = precios.aviso
    left join primer_cambio on casilla.id_contrato = primer_cambio.id_contrato
)
select
    count(valor_inicial) as con_valor_inicial,
    sum(valor_inicial) as valor_inicial,
    count(*) filter (valor > valor_inicial) as suben,
    sum(valor - valor_inicial) filter (valor > valor_inicial) as lo_que_sube,
    sum(valor_inicial - valor) filter (valor < valor_inicial) as lo_que_baja,
    sum(plazo_inicial) as plazo_inicial,
    count(*) filter (dias > 0) as con_dias,
    sum(dias) filter (dias > 0) as dias
from firmados
```

**Lo que dan, contra la tabla:**

| Indicador | Desde el crudo | `ind_entidad_anual` |
|---|---:|---:|
| I01 · contratos | 62 | 62 |
| I01 · valor | 6.843.662.390,55 | 6.843.662.390,55 |
| I01 · valor constante | 6.936.740.512,71 | 6.936.740.512,70 |
| I02 · directos | 14 | 14 |
| I02 · directos, sin prestación de servicios | 14 | 14 |
| I02 · contratos, sin prestación de servicios | 36 | 36 |
| I03 · de régimen especial | 0 | 0 |
| I04 · procesos | 47 | 47 |
| I04 · oferentes | 333 | 333 |
| I04 · con un solo oferente | 5 | 5 |
| I05 · el mayor proveedor, % | 24,87 | 24,87 |
| I05 · los cinco mayores, % | 61,88 | 61,88 |
| I06 · HHI | 1.232,97 | 1.232,97 |
| I07 · valor inicial | 5.467.032.006,00 | 5.467.032.006,00 |
| I07 · contratos que subieron | 23 | 23 |
| I07 · lo que subió | 1.436.820.093,55 | 1.436.820.093,55 |
| I07 · lo que bajó | 60.189.709,00 | 60.189.709,00 |
| I08 · plazo inicial, días | 10.014 | 10.014 |
| I08 · contratos que se alargaron | 27 | 27 |
| I08 · días adicionados | 2.505 | 2.505 |
| I10 · firmados en diciembre | 1 | 1 |
| I10 · su valor | 47.066.400,00 | 47.066.400,00 |

La única diferencia es un centavo en los pesos constantes: la tabla redondea contrato por contrato.

**Qué enseñó repetir la cuenta.** La primera versión de estas consultas no daba igual, y las dos diferencias tenían causa:

- **La hora.** Las modificaciones traen la hora en UTC, y la madrugada del 1 de enero en UTC todavía es 31 de diciembre en Colombia. Sin restar cinco horas, el plazo inicial de los 62 contratos sumaba 36 días de más.
- **Vender no es comprar.** Salían 48 procesos y no 47: uno era la venta de unos bienes de la entidad («Enajenación de bienes con subasta»).

**En todas las casillas.** El 23-dic-2026 se rehízo la cuenta desde el crudo, con otro SQL, para todas las entidades y años. En las 562 casillas dan igual los contratos, el valor, la directa y el régimen especial. Diciembre y la víspera dan igual en los años en que la tabla los trae. También dan igual los 9.563 procesos con sus oferentes, y los días de los 89.953 contratos con cambios que se pueden comparar. El HHI da igual en 299 de 303 casillas; en las otras cuatro difiere en 8 puntos o menos, porque un mismo documento está escrito de dos maneras o falta en un contrato y está en otro. Importa cómo se reconoce al proveedor: 215 contratos firmados no traen su documento, y contarlos como si fueran de uno solo cambiaría el HHI de una casilla en 1.464 puntos.
