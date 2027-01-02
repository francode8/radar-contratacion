# El tablero

> **Estado:** F9 · boceto aprobado el 2-ene-2027. El modelo ya abre en Power BI, y con datos inventados sus medidas dan las mismas 15.900 cifras y frases que se calcularon aparte. Faltan las páginas. Las imágenes son del boceto, y [lo que cambió al construirlo](#lo-que-cambió-al-construirlo) está al final.
> **Cifras:** la foto del 1-ene-2027, con los contratos firmados del Atlántico. Los demás documentos usan la del 22-dic-2026, y por eso algunas cambian. Las de las alertas pueden cambiar con la [validación](validacion_alertas.md), que está en curso. Donde dice «Datos inventados», las entidades, los proveedores y sus números son de ejemplo.
> **Aviso:** Las alertas son señales calculadas con reglas sobre datos públicos de SECOP II. No constituyen prueba ni indicio de irregularidad: pueden tener causas legítimas o deberse a errores de captura en la fuente. Verifique siempre el expediente en SECOP II antes de sacar conclusiones. Fuente: Colombia Compra Eficiente, datos.gov.co (CC BY-SA 4.0).

Son ocho páginas que responden las [seis preguntas](diseno_tecnico.md#subpreguntas) del proyecto. Aquí se ve cada una, y se dice de dónde salen sus cifras, qué no se puede concluir de ella y cómo se construye en Power BI.

## Para quién y para qué

Es para un analista de riesgo, auditoría o cumplimiento que no conoce el proyecto y tiene poco tiempo. Llega con una pregunta: cómo contrata una entidad, de quién depende un proveedor o por dónde empezar a revisar. También lo va a mirar quien quiera saber si las cifras son confiables, y para eso está la última página.

**Metas**

- Las seis preguntas se responden en menos de dos minutos de lectura, sin ayuda de nadie.
- Cada cifra dice de cuántos contratos sale, o por qué no se muestra.
- De un contrato de la lista se llega a su expediente en SECOP II con un clic.

**No-metas**

- Comparar departamentos. Llega con el Caribe, en la F10.
- Una versión para el celular.
- Actualizarse solo en la nube: para eso Power BI pide una cuenta de trabajo o de estudio.

**Anti-metas**

- Que una página se pueda leer como una acusación.
- Que una lista ordene entidades o proveedores por cuántas alertas tienen.
- Que un porcentaje de doce contratos se vea igual que uno de doce mil.

## Cómo se lee una página

1. **Arriba, la pregunta y su respuesta,** en una o dos frases. No es un texto fijo: se calcula, y cambia con los filtros.
2. **Al lado, los filtros:** año, entidad y prestación de servicios, que se puede incluir o quitar. Se mantienen al pasar de una página a otra. En las alertas y en la ficha de proveedor el año empieza en «Todos», porque un contrato viejo puede seguir en plazo.
3. **En el centro, los gráficos** que prueban la respuesta. Lo que conviene mirar va en petróleo oscuro, y lo demás, en gris.
4. **El «?»** de cada gráfico dice qué se cuenta y qué no. Solo repite lo que ya está en los documentos, porque un lector de pantalla no lo alcanza.
5. **Abajo, el aviso completo** y la fecha de los datos.

## Lo que vale para todas

- **El año.** El filtro empieza en el último año completo, porque las firmas tardan en llegar (`anio_completo`). Hoy ese año es 2025, y 2026 lo será desde la foto del 11-ene-2027. El boceto usa 2026 para mostrar cómo se verá.
- **Los gráficos por año** empiezan en 2021, y lo dicen: antes, casi ninguna entidad usaba SECOP II. Los de porcentajes solo llevan años completos. Si a una entidad le falta un año, el subtítulo dice cuál y por qué; y el que va, que «todavía recibe firmas». Del 1 al 10 de enero tampoco ha terminado el anterior, y dice los dos.
- **El valor.** Va en pesos de diciembre de 2025 y sin los valores extremos: 35 contratos de 2026 suman el 41 % del valor del año y taparían al resto. El gráfico, o su «?», dice cuántos quedaron por fuera, y el Resumen muestra los dos totales. En las listas de contratos va como está en SECOP II, para poder compararlo, y ahí también salen los extremos.
- **Con menos de 30 contratos o procesos no hay porcentaje.** Se dice cuántos son. Si la tabla trae una [nota](indicadores.md#las-notas), se muestra la nota.
- **Cada color dice una sola cosa.** Azul, ocre y vino son las modalidades. Tres tonos de petróleo son las prioridades. Ningún dato depende solo del color: lleva su palabra, su número o un orden fijo.
- **Las personas, los consorcios y las uniones temporales** salen con un seudónimo ([ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md)). No tienen ficha ni aparecen en la lista de alertas ([ADR-007](decisiones/ADR-007-que-alertas-se-publican.md)), y la página lo dice.
- **Se habla de alertas para revisión,** con el [glosario](diseno_tecnico.md#11-privacidad-y-lenguaje) del proyecto.

## Las ocho páginas

### 1 · Resumen

![Página 1. Arriba, la frase que resume 2026. Debajo, seis cifras, una por pregunta, y los contratos firmados cada mes desde 2021, con dos picos en enero de 2022 y de 2026, justo antes de la Ley de Garantías.](img/tablero/1-resumen.png)

**Responde** todas, en una línea cada una, y lleva a la página que lo explica.

**La frase.** «En *2026*, *81* entidades firmaron *40.038* contratos. El *88 %* fue por contratación directa, y el *45 %* se firmó en *enero*.» El mes es el que tuvo más firmas. Con una entidad escogida, la frase habla de ella.

| Qué se ve | De dónde sale |
|---|---|
| Una cifra por pregunta | `fct_contratos`, `ind_proceso` e `ind_entidad_anual` |
| Contratos firmados cada mes | `fct_contratos`, por la fecha de firma |
| La sombra de la Ley de Garantías | `dim_fecha[ley_garantias_directa]`: los meses con la restricción puesta más de la mitad de los días |

**Qué no dice.** Que hoy se contrate más que antes. En 2021 firmaron 48 entidades y en 2026, 81: entrar a SECOP II no es contratar más.

### 2 · Cómo contratan

![Página 2. La parte de cada modalidad por año, con y sin prestación de servicios; los tipos de contrato por valor, y un mapa de calor con los contratos directos de cada mes, de 2021 a 2026.](img/tablero/2-como-contratan.png)

**Responde** cuánto, en qué y por qué modalidad se contrata (P1), y cuándo (P5).

**La frase.** «De cada 100 contratos, *88* son directos. Sin contar la prestación de servicios, son *16*, y *65* van por *régimen especial*.»

| Qué se ve | De dónde sale |
|---|---|
| Modalidad por año, con y sin prestación de servicios | `fct_contratos` y `dim_modalidad[grupo_modalidad]` |
| En qué se gasta | `fct_contratos[tipo_de_contrato]`, en valor |
| Qué parte de los contratos directos del año sale cada mes | `fct_contratos`, por la fecha de firma |

«Lo que cambia la Ley de Garantías» compara siempre el último año con restricción y el último sin ella, sin importar el filtro.

**Qué no dice.** Que firmar en enero esté mal. Una entidad que necesita seguir funcionando durante la restricción firma antes, y es legal ([primer hallazgo](hallazgos_preliminares.md)).

### 3 · Competencia

![Página 3. Cuántos oferentes tuvo cada proceso, la parte con un solo oferente en cada modalidad, cuánto suman los mayores proveedores y la concentración de cada entidad frente a su valor.](img/tablero/3-competencia.png)

**Responde** qué tanta competencia hay (P2) y qué tan concentrado está el gasto (P3).

**La frase.** «En el *34 %* de los procesos competitivos se presentó un solo oferente. Los 10 mayores proveedores reciben el *11 %* del valor.»

| Qué se ve | De dónde sale |
|---|---|
| Procesos según sus oferentes, y un solo oferente en cada modalidad | `ind_proceso[n_oferentes]` |
| Cuánto suman los 10, 50, 100… mayores proveedores, y quiénes son | `fct_contratos` y `dim_proveedor` |
| Concentración (HHI) y valor de cada entidad | `ind_entidad_anual`, medidas `hhi` y `valor_constante`, sin extremos |

El filtro de prestación de servicios cambia la concentración, pero no los oferentes: la tabla de procesos no trae ese dato, y el «?» lo dice.

**Qué no dice.** Que un solo oferente sea una falta: la norma permite adjudicar con uno. Tampoco desde cuánto es alta la concentración, porque no hay una norma para las compras de una entidad ([I06](indicadores.md#i06--hhi)).

### 4 · Cambios

![Página 4. Qué parte de los contratos se alargó o subió de valor cada año, de qué tamaño son los aumentos, cuántos días se alargan y una tabla por entidad.](img/tablero/4-cambios.png)

**Responde** cuánto cambian los contratos después de firmados (P4).

**La frase.** «De los contratos de *2026*, el *12 %* subió de valor y el *17 %* se alargó. El *52 %* de los aumentos quedó entre el 40 % y el 50 %.»

| Qué se ve | De dónde sale |
|---|---|
| Contratos que se alargaron y que subieron, por año | `ind_entidad_anual`, medidas `pct_contratos_con_dias` y `pct_contratos_con_adicion` |
| De qué tamaño son los aumentos | `valor_adicionado` ÷ `valor_inicial_estimado`, de `fct_contratos`. Cada grupo incluye su límite de arriba: un aumento del 50 % exacto va en «40 a 50» |
| Cuántos días se alargan | `fct_contratos[dias_adicionados]` |
| Cesiones y suspensiones | `fct_modificaciones[tipo]` |
| La tabla por entidad | `ind_entidad_anual` y `fct_contratos[n_modificaciones]`. Va de la que más contrata a la que menos, no por quién cambia más |

**Qué no dice.** Que pasar del 50 % sea un incumplimiento. El tope de la Ley 80 se mide en salarios mínimos, y el gráfico va en pesos. El régimen especial no lo tiene, y la interventoría tampoco.

### 5 · Alertas

![Página 5. Cuántos contratos hay en cada prioridad, cuántos activa cada regla, la lista de revisión y por qué salió el contrato escogido.](img/tablero/5-alertas.png)

**Responde** qué contratos revisar primero (P6).

**La frase.** «*1.009* contratos están en prioridad Alta, y *4* siguen en plazo: conviene empezar por esos.» Si ninguno sigue en plazo, lo dice y no recomienda nada.

| Qué se ve | De dónde sale |
|---|---|
| Cuántos hay en cada prioridad | `fct_contratos[prioridad]`. «Alta», «Media» y «Baja» son solo de empresas |
| Por qué salen | `fct_alertas` y `dim_regla`. Un contrato puede activar varias reglas |
| La lista de revisión | `fct_contratos`. Primero los que siguen en plazo, después por puntaje y después por valor |
| Por qué salió el contrato escogido | `fct_alertas[explicacion]`, `reglas_aplicables` y `reglas_evaluadas` |

**Qué no dice.** Que estén todos: los contratos con personas y consorcios no se listan. Ni que lo que no aparece esté bien: a muchos contratos les falta un dato, y alguna regla no se les puede evaluar.

### 6 · Ficha de entidad

![Página 6. Una entidad inventada frente a la mitad central y la mediana de sus pares en nueve indicadores, sus contratos por año, sus mayores proveedores y sus contratos para revisar.](img/tablero/6-entidad.png)

**Responde** las seis preguntas para una entidad. Se abre desde las listas de las páginas 4, 5 y 7.

**La frase.** «Firmó *612* contratos en *2026*, por *$21.300 millones*. Se aparta de sus pares en *la contratación directa*: el *71 %*, frente al *94 %*.» Nombra el indicador que más se aparta, si queda muy lejos: a más de una vez y media el ancho de la mitad central, contado desde su borde. Es la regla de los diagramas de caja. En 2026 le pasa a 18 de las 48 que se pueden comparar. A las demás les dice: «Está dentro de lo usual entre sus pares.» Con menos de 30 contratos: «Son muy pocos para compararla.» Así pasa con 33 de las 81 entidades de 2026, que juntas firmaron 200 contratos.

**Quiénes son sus pares.** Las entidades con 30 contratos o más ese año, en dos grupos: las que firman la mitad o más por régimen especial y las demás. En 2026 son 7 y 41. En cada fila entran las que tienen el dato. Con menos de cinco, solo se ve la cifra de la entidad.

| Qué se ve | Ámbito y medida de `ind_entidad_anual` |
|---|---|
| Contratación directa, con y sin prestación de servicios | «Todos» y «Sin prestación de servicios», `pct_contratos_directa` |
| Un solo oferente y oferentes por proceso | «Todos», `pct_un_oferente` y `oferentes_promedio` |
| Su mayor proveedor, los cinco mayores y el HHI | «Sin extremos», `pct_mayor_proveedor`, `pct_cinco_mayores` y `hhi` |
| Contratos que subieron y aumento total del valor | «Todos», `pct_contratos_con_adicion`; «Sin extremos», `razon_adiciones` |
| Contratos que se alargaron y aumento total del plazo | «Todos», `pct_contratos_con_dias` y `razon_dias` |
| Firmados en diciembre y antes de la restricción | «Todos», `pct_contratos_diciembre` y `pct_contratos_vispera_garantias` |
| Contratos competitivos en prioridad Alta | «Todos», `pct_competitivos_alta`. Va en una frase y no se compara |

Los días para ofertar salen de `ind_proceso[ventana_dias]`, solo en mínima cuantía: cada modalidad tiene su propio mínimo.

**Qué no dice.** Que apartarse de los pares sea malo. Puede ser por lo que la entidad compra, por su tamaño o por un año raro.

### 7 · Ficha de proveedor

![Página 7. Un proveedor inventado: con qué entidades contrata, cuánto cada año y cuáles de sus contratos hay para revisar.](img/tablero/7-proveedor.png)

**Responde** de quién depende un proveedor (P3) y qué contratos suyos revisar (P6). Se abre desde las listas de las páginas 3, 5 y 6.

**La frase.** «Tuvo *14* contratos con *3* entidades entre *2021* y *2026*, por *$9.840 millones*. El *72 %* de ese valor viene de una sola.»

| Qué se ve | De dónde sale |
|---|---|
| Con qué entidades contrata y cuánto cada año | `fct_contratos` y `dim_entidad` |
| Sus contratos para revisar | Lo mismo que en la página 5, solo los suyos |

**Qué no dice.** Cuánto vende la empresa: solo se ve lo que contrata en SECOP II con entidades del Atlántico.

### 8 · Calidad

![Página 8. Los problemas que traen los datos, con cuántos registros toca cada uno y qué se hace, las diez reglas de alerta y qué cubre el tablero.](img/tablero/8-calidad.png)

**Responde** qué tan confiables son las cifras.

**La frase.** «Salen de *193.826* contratos de SECOP II, con corte al *1 de enero de 2027*. De *30* revisiones de calidad, ninguna pasa su límite.» No puede decir otra cosa: si una lo pasa, esa semana no se publica nada.

| Qué se ve | De dónde sale |
|---|---|
| Los problemas que traen los datos | `dq_resultados`, que solo trae conteos |
| Las reglas de alerta | `dim_regla` |

## Cómo se construye en Power BI

> **Probado a medias.** El modelo ya abre, carga y se guarda bien en Power BI Desktop. Lo de los visuales sale de la documentación de Microsoft, y se prueba al armar cada página.

| Lo que se ve | Con qué se hace |
|---|---|
| La frase de arriba | Una medida que devuelve un texto, en una tarjeta |
| El menú | El [navegador de páginas](https://learn.microsoft.com/en-us/power-bi/create-reports/button-navigators), con las dos fichas ocultas |
| «Ver ficha» | Un [botón de drill-through](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-drill-through-buttons). Se enciende al escoger una fila |
| La sombra de la Ley de Garantías | Otra serie de columnas que llega hasta arriba en esos meses, con las [series superpuestas](https://learn.microsoft.com/en-us/power-bi/visuals/power-bi-visualization-customize-x-axis-and-y-axis) |
| El mapa de calor y las barras dentro de las tablas | [Formato condicional](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-conditional-table-formatting): color de fondo por reglas y barras de datos |
| La mitad central de los pares | [Barras de error](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-analytics-pane), del percentil 25 al 75 |
| La nube de entidades | Un [gráfico de dispersión](https://learn.microsoft.com/en-us/power-bi/visuals/power-bi-visualization-scatter) con el eje del valor en escala logarítmica y una línea en la mediana |
| El «?» | El ícono de ayuda del [encabezado del visual](https://learn.microsoft.com/en-us/power-bi/visuals/power-bi-visualization-format-pane-overview) |

**Dos filtros necesitan una tabla suelta,** sin relación con las demás:

- **El año.** Los gráficos con años muestran todos y solo resaltan el escogido. Si su eje fuera `dim_fecha`, el filtro los dejaría con una sola columna.
- **La prestación de servicios.** En los contratos es la columna `es_prestacion_servicios`, y en los indicadores, el `ambito`. Un solo filtro tiene que mover los dos.

**Escoger una regla no filtra la lista por sí solo.** Los filtros van del contrato a sus alertas, y no al revés ([modelo](../powerbi/README.md#7-las-alertas)). Esta medida, puesta como filtro de la lista («es 1»), deja solo los contratos con la regla escogida:

```dax
Tiene la regla elegida =
IF ( NOT ISEMPTY ( fct_alertas ), 1 )
```

Y la columna «Por qué salió» quita ese filtro, para que se vean también las otras reglas de cada contrato:

```dax
Por qué salió =
CONCATENATEX (
    CALCULATETABLE ( fct_alertas, REMOVEFILTERS ( dim_regla ) ),
    RELATED ( dim_regla[nombre] ),
    " + ",
    fct_alertas[regla_key]
)
```

**Qué se puede adelantar sin Windows.** El tema de colores, el modelo con sus medidas, las consultas de Power Query y las ocho páginas son archivos de texto en un [proyecto PBIP](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview). La tabla de calidad, `dq_resultados`, ya sale con las demás. Power BI Desktop solo corre en Windows: se abre en una máquina de GitHub, con datos inventados, y ahí se comparan las cifras y se ve cómo queda cada página. Los clics, el teclado y la prueba con alguien sí piden un PC. El paso a paso está en el [plan](planes/2027-01-02-f9-tablero.md).

**Cada cifra se calcula dos veces.** `make cifras-tablero` saca de los mismos archivos, sin Power BI, lo que tiene que decir cada medida: los números y las frases, con varios filtros. Con las cifras que dio Power BI en `LEIDAS=<archivo.csv>`, dice qué medida no coincide y en cuántas filas.

## Qué cambia frente al diseño técnico

Estos cambios ya están en el [§13](diseno_tecnico.md#13-tablero-power-bi).

| Página | Decía | Ahora | Por qué |
|---|---|---|---|
| 1 | Cinco tarjetas | Seis cifras, una por pregunta | Faltaban la concentración y los cambios |
| 3 | Un Pareto de proveedores | Cuánto suman los 10, 50, 100… mayores, y una tabla con sus nombres | Son 23.289 proveedores: en un Pareto no se leen. Además usa dos ejes, y eso confunde |
| 4 | Entidades con más modificaciones | La columna está, pero la tabla va por número de contratos | Una lista de las que más cambian se lee como una acusación |
| 5 | Una matriz de regla × entidad | Los contratos de cada regla, con un filtro de entidad | Por lo mismo: la matriz invita a comparar entidades por sus alertas |
| 6 | Todos los indicadores frente a sus pares | Todos menos tres: I03 sirve para escoger los pares, I11 no se publica e I12 no se compara | I12 dice por dónde empezar, no qué entidad contrata peor |

## Lo que cambió al construirlo

Las imágenes de arriba son del boceto. El tablero se ve distinto en esto:

| Página | En el boceto | En el tablero | Por qué |
|---|---|---|---|
| 1 | Textos largos debajo de las seis cifras | «432 de 1.262 procesos» | No caben en una tarjeta |
| 1, 2 y 4 | Los subtítulos no dicen desde cuándo | «desde 2021», y qué años faltan | El 7 % de los contratos es de antes, y a 115 de las 143 entidades que firmaron desde entonces les falta algún año |
| 2 | Un aro en los meses con la restricción | «○» al lado del número | Una matriz no dibuja bordes por celda |
| 2 | «Los otros 8 tipos» | «Los demás tipos» | La etiqueta de un eje no cambia con los filtros |
| 2 | Tres grupos de modalidad | Cuatro: el último es «Otra o sin dato» | Son 29 contratos de 191.800, y no se dejan por fuera en silencio |
| 6 | «Se aparta de sus pares» si queda por fuera de la mitad central | Solo si queda muy lejos | Con la primera regla lo dirían 291 de 300 fichas, y una frase que le sirve a casi todas no dice nada. Con esta son 77 |
| 6 | «Ver la lista» | «Ir a Alertas» | El botón no lleva el filtro: la entidad se escoge allá |
| 7 | «En los otros 10 no se activó ninguna regla» | «En los otros 10 no hay alertas» | Una regla, la de los días no hábiles, se mide pero no cuenta como alerta. En algunos sí se activa |

## Otros enfoques

| Enfoque | A favor | En contra |
|---|---|---|
| **A. Cada página abre con su pregunta y la responde en una frase (el elegido)** | Se entiende sin saber leer gráficos, y en poco tiempo | La frase se calcula, y hay que probarla con cada filtro |
| B. Tarjetas arriba y filtros a la izquierda | Es lo que la gente está acostumbrada a ver | La respuesta la tiene que encontrar quien mira |
| C. Una sola página larga | Se lee mejor en un celular | Se pierden las fichas, y el PDF no sale por páginas |

## Lo que se decidió con el boceto

1. **No hay matriz de regla × entidad.** Con el filtro de entidad se llega a lo mismo, de una en una.
2. **Los pares son los dos grupos de la página 6.** Separados también por sector, 24 de las 48 entidades quedarían en grupos de menos de cinco. Por tamaño, en competencia quedarían grupos de cinco a siete. Con el Caribe habrá más entidades, y se puede volver a mirar.

## Queda a criterio de quien construye

- Los nombres de las medidas y en qué carpetas van.
- El texto de cada «?», sacado de las fichas de [indicadores](indicadores.md) y de [alertas](alertas.md).
- Los tamaños, si algo no cabe. La letra no baja de 9 puntos.
- El texto alternativo de cada gráfico, que en Power BI admite 250 caracteres, y el orden de tabulación: primero la frase de arriba.
- La letra es Segoe UI, la de Power BI. El boceto usa Selawik, que mide lo mismo.

## Cómo se comprobó el boceto

- **Las cifras.** Cada cifra real se volvió a calcular desde las columnas que se publican y se comparó con lo que dice la página, hasta la altura de las columnas: 105 comprobaciones, sin diferencias. Las de la página 8 se compararon con la base: esa tabla todavía no se publicaba.
- **La lectura.** Todos los textos tienen 9 puntos o más y un contraste de 4,5 a 1 o más con su fondo. Los colores de las modalidades se distinguen también con daltonismo.
- **Falta** construirlo, y probarlo con alguien de afuera que responda las seis preguntas usando solo el tablero.
