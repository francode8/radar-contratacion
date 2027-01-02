# Bitácora

Una entrada por sesión de trabajo, la más reciente arriba. Escríbela con tus palabras: si no puedes explicar algo aquí, todavía no lo aprendiste.

Formato fijo:

```markdown
## AAAA-MM-DD · Fase

**Qué hice:**
**Qué aprendí:**
**Qué decidí y por qué:**
```

---

## 2027-01-01 · F8 Alertas

**Qué hice:**
- Diez [reglas](alertas.md) miran los 191.548 contratos firmados. Cada una dice si se activa, si no, si no se puede evaluar o si no aplica. Al activarse guarda qué midió, desde cuánto se revisa y una frase que lo explica.
- De ahí salen un puntaje y una prioridad de revisión: 1.272 contratos quedan en Alta, 6.852 en Media y 8.188 en Baja. En 2025 fueron 18 Altas al mes, que una persona alcanza a revisar.
- Cada regla tiene su ficha: de qué norma sale, a quién no le aplica, qué explicaciones legítimas tiene y una consulta para repetirla desde el archivo crudo.
- Solo se listan las alertas de contratos con empresas: 7.476, de 5.739 contratos. Los demás dicen «Solo en cifras», tengan alertas o no, y cuentan en un indicador nuevo de su entidad, el I12.
- `make validacion` escoge 80 contratos, la mitad en Alta y la mitad sin alertas, y arma una hoja para compararlos con SECOP II sin saber cuál es cuál. Está hecha y falta llenarla. Mientras tanto, una prueba queda en rojo a propósito: esta rama no se puede fusionar sin [validar](validacion_alertas.md).
- Las novedades de cada semana avisan si los contratos en Alta cambian más de 30 %.
- Tres reglas de calidad nuevas. Ya son 30.
- Todas las reglas se volvieron a calcular en Python, desde el crudo y sin usar el SQL del proyecto: 1.125.186 resultados, y ninguno distinto.
- El salario mínimo de 2027 ya está en su tabla de referencia. Las reglas que miden en salarios mínimos lo necesitan desde el primer contrato del año.

**Qué aprendí:**
- Un percentil siempre encuentra a alguien. Si se marca el 10 % con menos días para ofertar, sale un 10 % aunque todos cumplan. Con el mínimo de la norma quedaron 31 contratos, y no 570.
- Una regla tiene que saber a quién no le aplica. El tope del 50 % en las adiciones es de la Ley 80: el régimen especial y la interventoría no lo tienen, y en la primera versión salían igual.
- Para comparar con los parecidos, tienen que parecerse. Los honorarios de una persona se comparaban con los contratos de empresas. Al separarlos, los valores atípicos pasaron de 1.890 a 130.
- Dos señales pueden ser un solo hecho. Alargar un contrato y subirle el valor suele ser la misma decisión. Por eso las reglas van en familias, y de cada una cuenta solo la que más pesa.
- «No se pudo evaluar» no es «sin alerta». A 39.466 contratos les falta algún dato, y eso no quiere decir que estén bien.
- Un vacío también habla. Si la prioridad faltara solo en los contratos de personas que tienen una alerta, el vacío los señalaría. Una cifra por entidad también puede: con una resta se sabe de quién es. Por eso 194 casillas del I12 dicen «Por privacidad».
- Un umbral que se recalcula solo cambia alertas viejas. Entre los de hace un año y los de hoy, 28 contratos ganaban o perdían la suya sin haber cambiado. Ahora están fijos, y moverlos es otra versión de la regla.
- Un nulo en una lista lo deja pasar todo. En SQL, si la lista trae un vacío, ningún texto «no está» en ella. La guarda de datos personales iba a comparar con una lista así. Ahora los quita, y una prueba lo cuida.
- Un dato de prueba demasiado parejo esconde errores. El código se dañó a propósito 396 veces, de a un daño, y ninguna prueba notó 29. Uno cambiaba la mediana por el promedio: en los treinta contratos inventados daban lo mismo. A 22 les faltaba un caso, y ya lo tienen; los otros 7 no cambian ningún valor.
- Un commit que no se sube no está a salvo. Casi toda esta fase estaba solo en mi computador. Para seguir en la nube hubo que rehacerla, paso por paso, y ahora cada paso se sube apenas termina. La foto cruda no se sube nunca, así que en la nube hubo que bajar otra, la del 1-ene-2027. Con ella no falla ninguna prueba de los datos, el recálculo aparte da igual y se armó de nuevo la hoja de la validación.

**Qué decidí y por qué:** (el detalle está en el [plan](planes/2026-12-23-f8-reglas.md) y en el [ADR-007](decisiones/ADR-007-que-alertas-se-publican.md))
- Nada se publica antes de validar, y el criterio quedó escrito antes de mirar: en 9 de cada 10 Altas que se puedan comprobar, SECOP II muestra los mismos datos.
- Listar solo los contratos con empresas. Agregar un nombre después es fácil; retirarlo cuando alguien ya lo descargó, imposible.
- Reglas, y no un modelo que aprende. Un modelo necesita casos en los que ya se sepa qué pasó, y no los hay. Una regla dice qué midió, y cualquiera la puede discutir.
- La contratación directa de alto valor cuenta también los servicios. Sin ellos serían 36 contratos, y no 1.093.
- Firmar en un día no hábil pesa cero. Esos contratos no tienen más alertas de otro tipo que los demás, sino menos. Se mide, y no suma.

---

## 2026-12-23 · F7 Indicadores

**Qué hice:**
- Nueve indicadores de cada entidad, por año, en una sola tabla: `ind_entidad_anual` (41.861 filas). Cada fila es una medida, con su numerador, su denominador y sobre cuántos contratos se calculó. Si no se puede mostrar el valor, una nota dice por qué.
- `ind_proceso` (9.563 filas) dice cuántos proveedores se presentaron a cada proceso competitivo y cuántos días hubo para ofertar.
- Cada contrato trae ahora su valor en pesos de diciembre de 2025 y si es un valor extremo.
- Las [fichas](indicadores.md) dicen qué mide cada indicador, cómo se lee y qué límites tiene. El ejemplo se repite con cuatro consultas sobre los archivos crudos, sin usar el SQL del proyecto: las 22 cifras dan igual, salvo un centavo de redondeo.
- También rehíce desde el crudo la cuenta de las 562 casillas (una entidad en un año). Los contratos, el valor, la directa y el régimen especial dan igual en todas. Diciembre y la víspera, en los años en que la tabla los trae.
- Escribí [tres hallazgos preliminares](hallazgos_preliminares.md), cada uno con una explicación legítima y lo que no dice.
- La ejecución financiera (I11) no se publica: el 23 % de los contratos no tiene nada facturado. Por entidad, diría quién registra sus pagos, no quién paga.
- Dos reglas de calidad nuevas. Ya son 27.
- Las pruebas corren en cuatro procesos a la vez. En GitHub tardaban entre siete y nueve minutos; en la primera corrida tardaron menos de cuatro y medio, y eso que son más. El CI completo tardó poco más de cinco, y su límite es quince. En mi Mac tardan unos dos minutos y medio.
- Codex revisó toda la rama: 1 hallazgo crítico, 19 importantes y 12 menores, con 4 repetidos. De los 28 distintos se corrigieron 18, y cada prueba nueva falla con el código anterior o al dañarlo a propósito. Los otros 10 quedan como están, con el motivo en el PR. En la tabla real solo cambiaron 12 filas que no muestran valor: su total pasó de vacío a cero.
- Otra sesión de Claude la revisó después. Rehízo las dos tablas completas en Python, desde el crudo: dan igual, salvo un centavo en diez sumas. También dañó el código 113 veces, de a un daño, y las pruebas no notaron 15. Con cuatro de ellos cambiaban cifras publicadas y el build terminaba en verde. Doce ya tienen prueba; los otros tres no cambian ninguna cifra.

**Qué aprendí:**
- Un total puede ser una sola entidad. Las 25 que contratan todos los años firmaban 65 % más, y ya tenía escrito que todas contrataban más. Al mirarlas una por una, el aumento era de una. Las otras 24 firman lo mismo.
- Repetir la cuenta por otro camino encuentra lo que las pruebas no buscan. Mi primera consulta a mano daba 48 procesos y no 47, porque contaba una venta como si fuera una compra. Y daba 36 días de más, porque esas fechas vienen en hora UTC.
- Los porcentajes no se promedian. Para juntar dos entidades se suman los numeradores, se suman los denominadores y se divide. Por eso la tabla trae los dos.
- Pero no todo se puede juntar. Al sumar todos los años, la víspera de la Ley de Garantías daba 15,9 % y no 45,4 %: contaba los contratos de años que no tuvieron restricción. Ahora esas filas no traen totales.
- Un cero puede ser un dato que falta. En 230 procesos la fuente dice que nadie ofertó, pero terminaron en contrato.
- Un vacío sin explicación confunde. Puede ser que haya pocos contratos, que el año no haya terminado o que ese año no hubiera restricción. Son cosas distintas, y ahora cada fila lo dice.
- Los cortes del HHI que cita todo el mundo, 1.500 y 2.500, son de una guía de fusiones de empresas de Estados Unidos. Allá ya los cambiaron. No sirven para decir si una entidad está «muy concentrada».
- Una mediana no dice qué pasa en cada caso. Había escrito que la directa bajaba «entidad por entidad» al separar los servicios, porque la mediana bajaba. Al contar, baja en 74 casillas de 132, y en 24 sube.
- Una guarda puede fallar por su propia excepción. La de datos personales dejaba pasar todo lo que tuviera forma de etiqueta, y «Persona natural · » con las diez cifras de una cédula la tiene. Ahora esas diez tienen que salir de la clave del proveedor. En la foto real no había pasado.
- El mismo NIT puede venir escrito de dos maneras. Al comparar por NIT cruzaban 511 de las 562 casillas; por el código de la entidad, todas.
- Una prueba solo mira los casos que uno le pone. Mis procesos inventados tenían uno o tres oferentes, y ninguno tenía dos. Contar dos como si fueran uno habría cambiado 285 filas publicadas sin que nada avisara.
- Un número muy grande no siempre cabe. Multiplicar un valor por el índice de precios se desborda en `DECIMAL(18,2)`, y DuckDB detiene el build. Hay que convertirlo antes.

**Qué decidí y por qué:** (el detalle está en el [plan](planes/2026-12-23-f7-indicadores.md))
- Una tabla larga, con una fila por medida, y no una columna por indicador. Así cada valor trae su nota, y la F8 agrega el suyo sin cambiar las columnas. A cambio, la columna `valor` nunca se suma.
- Mínimo 30 contratos. Con tres, un proveedor siempre pesa al menos un tercio, y eso no dice nada de la entidad.
- Los pesos constantes son siempre de diciembre de 2025. Si el mes base se moviera solo, todas las cifras publicadas cambiarían cada semana.
- Todo se calcula con y sin prestación de servicios, y con y sin extremos: 187 contratos suman el 41,5 % del valor.
- Ninguna etiqueta de «alto» o «malo», y ninguna lista ordenada. Un indicador describe, no acusa.

**Con mis palabras:**

*¿Qué mide el HHI y por qué eleva al cuadrado la participación de cada proveedor?*

El HHI, o índice de Herfindahl-Hirschman, mide el nivel de concentración de un mercado o de la contratación entre diferentes proveedores. Permite identificar si los recursos se distribuyen entre muchos proveedores o si están concentrados en unos pocos.

Se eleva al cuadrado la participación de cada proveedor para dar mayor peso a aquellos que tienen una participación más alta. De esta manera, el indicador es más sensible a situaciones de concentración. Un HHI elevado no prueba ninguna irregularidad, pero sí puede indicar un patrón que merece ser analizado.

*¿Por qué hay que mirar la contratación directa con y sin prestación de servicios?*

Porque los contratos de prestación de servicios representan una parte importante de la contratación directa y responden a dinámicas particulares de funcionamiento de las entidades públicas.

Si analizamos toda la contratación directa sin hacer esta distinción, podríamos obtener porcentajes elevados que no necesariamente reflejan una falta de competencia en otros tipos de contratación.

Calcular el indicador con y sin prestación de servicios permite entender mejor la composición de la contratación directa y realizar comparaciones más contextualizadas entre entidades y períodos.

*¿Qué diferencia hay entre pesos corrientes y constantes, y cuándo usas cada uno?*

Los pesos corrientes representan el valor monetario de un contrato en el momento en que fue registrado, sin realizar ajustes por inflación. Los pesos constantes ajustan esos valores utilizando un período de referencia para que sean comparables en términos de poder adquisitivo.

Utilizaría pesos corrientes para conocer el valor nominal de los contratos y los recursos comprometidos en un período específico. Utilizaría pesos constantes para comparar la contratación entre diferentes años y determinar si realmente aumentó o disminuyó, descontando el efecto de la inflación.

*¿Qué es el sesgo de adopción de SECOP II y cómo puede engañar al comparar años?*

Es una distorsión que se produce porque las entidades públicas no comenzaron a utilizar SECOP II al mismo tiempo ni con el mismo nivel de cobertura.

Un aumento en la cantidad de contratos registrados entre dos años podría deberse a que más entidades comenzaron a utilizar la plataforma o trasladaron sus procesos desde SECOP I, y no necesariamente a un crecimiento real de la contratación pública.

Por eso, antes de interpretar una tendencia, es importante revisar la cobertura de la información, identificar qué entidades están presentes en cada período y realizar comparaciones entre grupos equivalentes cuando sea posible.

*De entrevista: dame un hallazgo que te sorprendió y cómo lo validaste.*

Uno de los hallazgos que más me sorprendió fue que una sola entidad explicaba más de la mitad del aumento en la cantidad de contratos registrados entre los períodos analizados.

Esto demuestra que una tendencia agregada puede ocultar comportamientos muy particulares. Inicialmente, el crecimiento total podría interpretarse como un aumento generalizado de la contratación, cuando en realidad una parte importante está explicada por una sola entidad.

Para validar este hallazgo, revisaría la variación de contratos desagregada por entidad, calcularía la contribución individual al crecimiento total y repetiría la comparación excluyendo esa entidad. También revisaría si el comportamiento puede estar relacionado con cambios en la adopción de SECOP II.

Este hallazgo demuestra la importancia de no limitarse a observar los indicadores agregados, sino de comprender qué factores explican sus resultados.

---

## 2026-12-23 · F6 Actualización semanal

**Qué hice:**
- Cada lunes, GitHub corre la cadena completa en un servidor suyo y publica un release con los ocho Parquet y las novedades de la semana. Está programada para las 06:17 de Bogotá, con dos respaldos que solo trabajan si la semana todavía no tiene datos: el lunes a las 12:17 y el martes a las 06:17.
- Sale todo o no sale nada. Los archivos se suben a un borrador que nadie más ve, se comprueba que llegaron iguales y un solo cambio los hace visibles.
- Antes de publicar, compara cada contrato con el de la semana anterior. Se detiene si más del 1 % cambió de clave de proveedor, que quiere decir que la sal es otra, o si más del 1 % desapareció, que quiere decir que la fuente respondió a medias. Con eso queda cerrado el hallazgo que Codex dejó pendiente en la F5.
- `make resumen` dice qué prueba detuvo la corrida, cuántas filas halló y qué hacer. Sale en la página de la corrida, y nunca trae el dato. Si lo que falla es otra cosa, el motivo también sale ahí.
- La documentación de dbt quedó en línea, hecha con la muestra inventada: <https://francode8.github.io/radar-contratacion/>.
- La [guía de operación](operacion.md) dice qué mirar cada lunes, qué hacer con cada fallo y cómo devolver una publicación.
- Lo ensayé en GitHub antes de fusionar, hasta un borrador que nadie más ve. Bajar la foto completa tardó 32 minutos una vez y 20 la otra; todo lo demás, menos de dos. En los registros no aparece ninguno de los 50.434 nombres ni de los 51.338 documentos de la foto.
- Mi computador bajó la misma foto a la misma hora. Los ocho archivos traen las mismas filas, en el mismo orden.
- Quité a propósito una modalidad del catálogo. La corrida se detuvo en las pruebas, no publicó nada y el resumen dijo qué hacer.
- Codex revisó toda la rama: 31 hallazgos, 7 críticos. Se corrigieron 26, y ninguno de los que tocaban datos personales se cumplía en la foto real. Los otros 5 están explicados en el PR.
- Otra sesión de Claude la revisó después y dañó el código 105 veces, de a un daño. Las pruebas no notaron tres, y el peor habría borrado los releases ya publicados. Ya tienen prueba.

**Qué aprendí:**
- El horario de GitHub es una intención, no una promesa. Una corrida que falla manda un correo; una que nunca empieza, no. Por eso la fecha de los datos está en el README.
- Lo medí con un archivo de prueba. El 23 de diciembre, la corrida de las 06:17 empezó a las 12:56, y la de las 12:17, a las 16:56. De otras 19, una por hora, solo salieron dos. Por eso, un lunes los datos pueden salir por la tarde.
- En un repositorio público, los registros también se publican. Un error de dbt puede traer el valor que no pudo convertir, y en una prueba salió el nombre, inventado, de una persona. Ahora dbt corre allí sin escribir nada.
- Que pasen todas las pruebas no quiere decir que los datos estén bien. Con otra sal, dbt termina en verde y ninguna clave cruza con las de la semana anterior. Solo se nota al comparar.
- Un secreto vacío no falla. El token quedó vacío y la corrida siguió como si nada, con menos cuota. Ahora la página de la corrida lo avisa.
- Quedarse sin tiempo no siempre cuenta como fallar. Lo medí: si se le acaba a un paso, la corrida falla y avisa. Si se le acaba al job entero, GitHub la da por cancelada y no hay ni resumen. Por eso cada paso tiene su límite.
- Un tope en cero también es un error. Una cesión cambia el proveedor de un contrato, así que «ningún cambio» habría detenido semanas buenas.
- Un secreto no llega a toda la corrida, sino al paso que lo pide. Y el permiso de escribir, solo al job que publica, que no ve ningún secreto.
- «Ya está publicado» tampoco basta. Una etiqueta con la fecha de hoy puede ser de un release a medias, y `latest` puede llevar a otro. Hay que mirar lo que de verdad lee el tablero.

**Qué decidí y por qué:** (el detalle está en el [ADR-006](decisiones/ADR-006-publicacion-semanal.md))
- GitHub Actions y no mi computador: no depende de que esté encendido, y cualquiera puede ver qué corrió.
- Un release nuevo cada semana, y no reemplazar los archivos del último: mientras se reemplazan, habría archivos de dos semanas distintas.
- Dos clases de etiqueta. `datos-AAAA-MM-DD` es lo que lee el tablero; `vX.Y.Z` es el código.
- Un estado de contrato que no conocemos detiene la semana. Es texto libre de la fuente, y no se publica nada que no se haya revisado.
- Sin *keepalive*. Publicar cada semana ya es la actividad que GitHub pide para no apagar el horario.

**Con mis palabras:**

*¿Por qué el horario dice 11 y la corrida sale a las 6? ¿Por qué en el minuto 17 y no en la hora en punto?*

Porque el horario está configurado en UTC y Colombia tiene una diferencia de cinco horas menos. Por eso las 11:17 UTC corresponden a las 6:17 a. m. en Colombia.

Se eligió el minuto 17 para evitar la congestión que suele presentarse en GitHub Actions al inicio de cada hora, reduciendo la posibilidad de retrasos.

Además, tenemos una ejecución de respaldo a las 12:17 p. m. que solo trabaja si la primera no consiguió publicar los datos de esa semana.

*¿Qué es un secret, quién puede verlo y a qué pasos llega?*

Un secret es una variable que permite almacenar información sensible de manera segura en GitHub, evitando exponerla en el código.

Una vez guardado, su valor no se puede consultar directamente desde la configuración de GitHub. El flujo puede utilizarlo únicamente cuando se le proporciona explícitamente.

En nuestro proyecto tenemos dos secretos principales:

- SOCRATA_APP_TOKEN: permite autenticarnos ante la API de datos abiertos durante la extracción.
- SAL_SEUDONIMOS: permite generar identificadores consistentes para proteger la identidad de las personas.

Ambos se utilizan exclusivamente en los pasos que los necesitan dentro de la construcción de los datos, siguiendo el principio de mínimo privilegio.

*¿Para qué sirve una puerta de calidad?*

Es un mecanismo de control que impide que se publiquen datos que no cumplen con las condiciones de calidad establecidas.

En nuestro radar, por ejemplo, se detiene la publicación si:

- Desaparece más del 1 % de los contratos o modificaciones.
- Cambia la clave del proveedor en más del 1 % de los contratos existentes.
- Se detecta información personal que no debería publicarse.
- Falta alguno de los ocho archivos esperados.
- Fallan las pruebas obligatorias de dbt.

Su finalidad es garantizar que una actualización defectuosa no termine afectando la información que consumen los usuarios.

*¿Qué pasa si algo falla antes de publicar? ¿Y justo al publicar?*

Si algo falla antes de publicar, se conserva la última versión válida de los datos. La nueva información se prepara en un borrador y únicamente se hace pública cuando todos los archivos han sido verificados.

Si GitHub deja de responder justo en el momento de publicar, debemos comprobar manualmente cuál es la versión marcada como `Latest` antes de repetir la ejecución, porque existe la posibilidad de que la publicación sí se haya realizado.

Esto se conoce como publicación atómica, porque se publican los ocho archivos juntos o se mantiene la versión anterior, evitando mezclar información de diferentes semanas.

*De entrevista: ¿cómo monitoreas un pipeline en producción?*

Monitoreo un pipeline en producción mediante controles de ejecución, calidad y actualización de los datos. Reviso que las ejecuciones programadas se hayan realizado, sus tiempos de procesamiento, los registros de errores y las variaciones en el volumen de información.

También implemento pruebas automatizadas y alertas que permiten identificar inconsistencias antes de publicar los resultados.

En el caso del Radar de Contratación Pública, utilizo GitHub Actions para supervisar las ejecuciones, dbt para validar la calidad de los datos y mecanismos de comparación con la última versión publicada. Adicionalmente, cuento con una ejecución de respaldo y con la posibilidad de recuperar versiones anteriores.

Finalmente, verifico que los datos publicados estén actualizados, porque la ausencia de errores no garantiza que el proceso se haya ejecutado.

---

## 2026-12-22 · F5 Modelo en estrella

**Qué hice:**
- Los datos limpios quedan en una estrella. En el centro, dos tablas de hechos: `fct_contratos` (193.681 filas) y `fct_modificaciones` (136.305). Alrededor, cinco dimensiones: entidad, proveedor, fecha, modalidad y categoría. El grano de cada una está escrito en su `.yml`.
- Las personas aparecen con un seudónimo, como «Persona natural · 3F9A1C2B7D». Solo muestran su nombre 4.059 empresas sin ninguna duda. La regla está en el [ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md).
- Cada contrato dice cuánto valía y cuánto duraba al firmarse, y cómo se supo. Donde no se puede estimar queda nulo y contado: el valor en el 13 % de los contratos y el plazo en el 4 %.
- Seis reglas de calidad nuevas. Ya son 25.
- Cualquier cifra se puede seguir hasta la respuesta de la API. Los pasos están en el [diseño técnico](diseno_tecnico.md#cómo-rastrear-un-número-hasta-la-fuente). En cada corrida, las pruebas comparan los dos hechos con el staging, fila por fila y columna por columna. Lo que la fuente no trae, como el valor inicial, se compara con el modelo que lo calcula.
- `make export` saca ocho Parquet, todos o ninguno. Antes busca en cada celda el nombre o el documento de una persona protegida. El mart mensual quedó idéntico al de la v0.2.0.
- `make docs` arma la documentación de dbt en una sola página, y antes revisa que no traiga la sal ni rutas de mi equipo.
- Lo comprobé con la foto completa. La estrella suma lo mismo que la fuente, $32,88 billones, y un cálculo hecho aparte da lo mismo en todos los contratos. Eso prueba que el código sigue la regla, no que la estimación acierte. Lo segundo solo se puede medir donde el valor inicial se conoce, y ahí acierta en 98 de cada 100.
- Codex revisó toda la rama por su cuenta: 14 hallazgos críticos, 14 importantes y 2 menores. Se corrigieron 29, y en 5 de ellos solo la parte que sí era un problema; el motivo está en el PR. Cada prueba nueva falla con el código anterior o al dañarlo a propósito. El que falta, comprobar que la sal no cambió, necesita una versión anterior con la que comparar y queda para la F6.

**Qué aprendí:**
- Un hash solo no protege. Hay tan pocas cédulas posibles que un portátil las prueba todas en minutos. Hace falta una sal: un dato secreto que se mezcla con el documento.
- Un secreto puede quedar escrito donde uno no mira. Si un modelo lee la sal con `env_var()`, dbt la deja en `target/`, en el mismo archivo que publicará la documentación. Ahora llega por una variable de la sesión de DuckDB, que se borra al terminar.
- Un error dentro del SQL puede no detener nada. DuckDB lo quitó al simplificar la consulta, y dbt terminó «bien» sin sal y con todas las claves vacías. Por eso la sal se exige antes de empezar.
- El registro de proveedores no dice quién es una persona. En 23.382 contratos llama de otra forma a alguien que se identificó con cédula o con otro documento que no es un NIT.
- Una columna puede no ser lo que dice su nombre. `dias_adicionados` solo trae los días de la última modificación: en 10.104 contratos dice cero aunque el plazo creció. Lo había entendido mal en la F1, y corregí el diccionario.
- Unos pocos datos raros pueden cambiar un total. En 42 contratos, el precio del proceso era diez veces o más lo que valía el contrato. Si se usaba, aparecían 2,85 billones de pesos en reducciones que no son creíbles. En otros 30 pasaba al revés, y la regla N18 cuenta los 72.
- Un dato que no está puede salir de otro. Suspender o concluir un contrato casi nunca cambia su valor: pasó en 1 de 21.414 versiones. Por eso, la primera versión de 24.756 contratos dice cuánto valían al firmarse.
- Un dato que falta no es lo mismo que uno que no cabe. Por eso el calendario tiene dos filas aparte: «Sin información» y «Fuera del calendario».
- Los datos reales encuentran lo que una muestra inventada no. La guarda detuvo la primera exportación porque 52 proveedores se llaman, según la fuente, «Persona natural», igual que nuestra etiqueta.
- Contar respuestas no es contar oferentes: un proveedor puede responder dos veces. Al contar proveedores distintos, el número cambió en 122 contratos, y 23 competitivos más quedaron con uno solo.
- Que las pruebas pasen no quiere decir que lo miren todo. Con la revisión final, dañé el código a propósito más de 260 veces, de a un daño, y ninguna prueba notó 43. A 40 les faltaba un caso, y ya lo tienen; los otros 3 eran código que sobraba.

**Qué decidí y por qué:**
- Ante la duda, proteger. Hay 1.150 proveedores con NIT de empresa que quedan sin nombre, y suman el 36 % del valor. Conservan su clave, así que la concentración se calcula igual. Mostrar un nombre después es fácil; retirarlo, imposible.
- No inventar el valor inicial. Cada contrato dice con qué método se obtuvo, y se puede escoger en cuáles confiar.
- Dimensiones tipo 1: si una empresa cambia de nombre, queda el último. El historial saldrá de comparar una semana con otra, en la F6.
- El calendario llega hasta 2027, los años con festivos conocidos. Los 290 contratos con una fecha por fuera conservan su fecha y se cuentan aparte.
- Un solo PR, y no uno para las dimensiones y otro para los hechos: la integridad se prueba con las dos partes juntas.

**Con mis palabras:**

*¿Qué es el grano de una tabla? ¿Cuál es el de fct_contratos y cuál el de fct_modificaciones?*

El grano define qué representa exactamente cada fila de una tabla y, por tanto, su nivel de detalle. En fct_contratos, cada fila representa un contrato, mientras que en fct_modificaciones cada fila representa una modificación individual de un contrato.

Es importante mantener esta diferencia porque un contrato puede tener varias modificaciones y, si mezclamos ambos niveles de detalle, podríamos duplicar los valores contractuales y obtener indicadores incorrectos.

*¿Qué diferencia hay entre un hecho y una dimensión?*

Un hecho representa un evento o elemento del negocio que queremos analizar y contiene medidas o información cuantificable, como el valor de un contrato. Una dimensión contiene los atributos descriptivos que permiten contextualizar, agrupar y filtrar esos hechos, como el proveedor, la entidad contratante o la fecha.

En nuestro proyecto, los hechos nos permiten medir la contratación y las dimensiones nos permiten entender quién contrata, a quién, cuándo y bajo qué características.

*¿Qué diferencia hay entre una clave natural y una sustituta? ¿Por qué el contrato no lleva sustituta?*

Una clave natural es un identificador que proviene directamente del sistema de origen y tiene un significado dentro del negocio. Una clave sustituta es un identificador generado internamente para facilitar las relaciones entre tablas, independientemente de los identificadores originales.

Entiendo que el contrato no necesita una clave sustituta porque SECOP ya proporciona un identificador que podemos utilizar como clave natural, siempre que hayamos comprobado que es único, estable y confiable. Generar otro identificador sería innecesario y dificultaría la trazabilidad con la fuente original.

*¿Qué son las dimensiones tipo 1 y tipo 2 (SCD), y cuál usamos?*

Las dimensiones lentamente cambiantes, o SCD, permiten gestionar los cambios en los atributos de las dimensiones a lo largo del tiempo.

En el tipo 1, cuando un atributo cambia, se reemplaza el valor anterior por el nuevo, sin conservar su historial dentro de la dimensión. En el tipo 2, se crea una nueva versión del registro, conservando tanto la información anterior como la nueva y sus respectivos períodos de vigencia.

Entiendo que para esta primera versión utilizamos el tipo 1, priorizando la simplicidad del modelo y la información vigente. El tipo 2 sería útil si posteriormente necesitáramos analizar cómo eran las características de una entidad o proveedor en el momento exacto de una contratación.

*¿Qué es una fecha con rol?*

Es una misma dimensión de fechas que cumple diferentes funciones dependiendo del campo con el que se relaciona.

Por ejemplo, un contrato puede tener una fecha de firma, una fecha de inicio y una fecha de finalización. Todas pueden relacionarse con la misma dimensión de calendario, pero cada una cumple un rol diferente y permite responder preguntas distintas.

Esto evita tener que construir una tabla de calendario independiente para cada tipo de fecha.

*¿Para qué sirve la fila «Sin información», el miembro desconocido?*

Sirve para mantener la integridad de las relaciones cuando un hecho no tiene información suficiente para asociarse con una dimensión.

Por ejemplo, si un contrato no tiene un proveedor identificable, podemos relacionarlo con el miembro «Sin información», en lugar de eliminar el contrato o dejar una relación inconsistente.

Esto permite conservar todos los contratos en los análisis, mantener los totales correctos y, al mismo tiempo, identificar y cuantificar los registros con información faltante.

*De entrevista: ¿por qué un modelo en estrella y no una tabla plana?*

Porque el modelo en estrella permite separar los hechos que queremos analizar de las dimensiones que los contextualizan. Esto reduce la repetición innecesaria de información, facilita el mantenimiento de los datos y permite construir relaciones y medidas más consistentes.

En Radar de Contratación necesitamos analizar contratos, modificaciones, proveedores, entidades y fechas desde diferentes perspectivas. Una tabla plana podría generar duplicidades, especialmente cuando un contrato tiene varias modificaciones.

El modelo en estrella nos permite mantener el nivel de detalle de cada tabla, reutilizar dimensiones, facilitar las consultas analíticas y construir indicadores confiables en herramientas como Power BI. Además, proporciona una estructura más organizada y escalable para incorporar nuevas fuentes e indicadores en el futuro.

---

## 2026-12-22 · F4 Staging y calidad de datos

**Qué hice:**
- Las cinco tablas quedan limpias en dbt: fechas, montos y Sí/No con su tipo, «No Definido» como nulo, el NIT con una sola escritura y los contratos unidos al proceso del que salieron (todos menos 41).
- Ocho tablas de referencia (*seeds*): salario mínimo, IPC, festivos, Ley de Garantías, grupos de modalidad, fases, reglas de calidad y nombres UNSPSC.
- 19 reglas de calidad. `make calidad` dice cuántos registros toca cada una, y [`docs/calidad_datos.md`](calidad_datos.md) las explica.
- Ningún registro se pierde sin contarlo, y una prueba lo comprueba en cada corrida. Hoy solo quedan por fuera 2.133 contratos sin firma, que no entran al mart mensual, y 2 proveedores repetidos.
- El CI corre `dbt build` sobre una muestra inventada, con un caso por cada problema. `make frescura` avisa si la fuente lleva más de diez días sin datos nuevos.
- Lo comprobé con la foto completa: el mart quedó idéntico al de la F3 (904 filas y 191.548 contratos), y las 19 cifras coinciden con consultas hechas aparte sobre los datos crudos.
- Codex revisó toda la rama por su cuenta: 5 hallazgos críticos, 18 importantes y 4 menores. Se corrigieron 23, y cada prueba nueva falla con el código anterior o al dañarlo a propósito. Otros 2 quedaron explicados en los documentos y los 2 últimos quedan como están, con el motivo en el PR.

**Qué aprendí:**
- Convertir puede borrar sin avisar. Si un texto no se puede pasar a número, `try_cast` lo deja nulo y sigue. Había tres valores tan grandes que no cabían en el tipo, y se perdían. Ahora una prueba detiene el build si algo que venía escrito queda nulo.
- El NIT viene de dos formas, con el dígito de verificación y sin él, y la misma empresa parecía dos. Pero no se puede quitar el último dígito a ciegas: ocho cédulas terminan, por casualidad, en un dígito válido.
- Un contrato sin fecha de firma no es un error. Los 2.133 están esperando la firma; ninguno está en un estado que debería tenerla.
- El mismo campo puede servir en un caso y en otro no. Casi toda la contratación directa dice que no se adjudicó, aunque ya tenga contrato.
- Un problema conocido no debe detener todo, pero sí si de pronto crece. Por eso 13 de las 19 reglas tienen un tope.
- Un total que cuadra puede esconder un error. Si un contrato cambia de modalidad, la suma no se mueve. Por eso el mart se compara con el staging grupo por grupo.
- Detener el build no basta si se puede exportar aparte: la base se queda con el mart rechazado. Ahora `make export` exige que el último `make build` haya terminado bien.
- La licencia también decide la fuente. El catálogo UNSPSC original no se puede redistribuir; los nombres que publica SECOP I, sí.

**Qué decidí y por qué:**
- Marcar y contar en lugar de borrar. Cada indicador decidirá después si usa el registro, y cualquiera puede revisar cuántos quedaron por fuera.
- El mart mensual no cambia y Power BI no nota nada. Sigue sumando los valores extremos: sacarlos de un indicador se decide en la F7.
- Una modalidad nueva avisa en el staging y detiene la publicación. Así no llega al tablero sin que alguien decida a qué grupo pertenece.
- Un documento que no parece documento queda nulo, para que un nombre o un correo mal escrito no pase a las capas siguientes.
- Un solo PR para el staging y la calidad, y no dos: `main` nunca tuvo datos limpios sin sus pruebas.

**Con mis palabras:**

Entiendo que la F4 tiene como objetivo transformar los datos originales que obtuvimos en la F3 en información limpia, estandarizada y confiable para las siguientes etapas del proyecto.

En esta fase normalizamos los formatos, validamos la calidad de los registros e identificamos inconsistencias que podrían afectar los análisis. Por ejemplo, si un mismo proveedor aparece con su número de identificación escrito de diferentes maneras, podríamos terminar contabilizándolo como varios proveedores y obtener resultados incorrectos sobre la concentración de la contratación.

También incorporamos tablas de referencia, como el salario mínimo, el IPC, los festivos y los períodos de la Ley de Garantías, que nos permitirán contextualizar la información y construir indicadores más precisos.

Considero importante conservar los datos originales y mantener la trazabilidad de las transformaciones, de manera que podamos identificar qué se modificó, por qué se modificó y evitar perder información relevante.

En resumen, mientras que la F3 garantiza una extracción confiable de los datos, la F4 busca garantizar que esos datos sean adecuados y confiables para su análisis y para la futura generación de alertas.

*¿Qué diferencia hay entre una prueba que detiene y una que avisa?*

Una prueba que detiene identifica un error crítico que puede comprometer la integridad de los datos y que debe solucionarse antes de continuar. Una que avisa identifica una inconsistencia que merece revisión, pero que no necesariamente impide seguir procesando la información.

*¿Por qué marcar los datos malos en lugar de borrarlos?*

Porque necesitamos conservar la información original y garantizar su trazabilidad. Además, una inconsistencia puede ser un hallazgo relevante para nuestro proyecto, teniendo en cuenta que precisamente buscamos identificar comportamientos atípicos en la contratación pública. Marcarlos nos permite identificarlos, analizarlos y decidir posteriormente cómo tratarlos sin perder información.

*¿Qué es un seed?*

Es un archivo CSV que dbt carga como una tabla de referencia y que contiene información relativamente estable, como catálogos, clasificaciones o equivalencias que podemos utilizar para estandarizar y transformar los datos.

*¿Qué hace ref() y qué es el grafo de dependencias?*

La función ref() permite referenciar otros modelos o seeds dentro de dbt. También permite establecer las dependencias entre ellos, de manera que dbt pueda determinar en qué orden debe ejecutarlos. El grafo de dependencias representa visualmente esas relaciones y permite identificar qué otros modelos podrían verse afectados si modificamos alguno.

*De entrevista: ¿cómo sabes que tus números son correctos?*

Mediante pruebas automatizadas, cálculos independientes y comparaciones con los datos originales y los resultados de fases anteriores. En este caso, la sesión principal verificó de manera independiente las 19 reglas de calidad y comprobó que los resultados coincidieran. También se confirmó que la tabla de Power BI mantiene las 904 filas y los 191.548 contratos de la F3. Esto aumenta la confianza en que las transformaciones no han alterado indebidamente los resultados.

---

## 2026-12-22 · F3 Extracción robusta

**Qué hice:**
- `make extract` baja la foto completa de las cinco fuentes del Atlántico: 692.861 filas en 3.776 consultas y 38 minutos, sin un solo reintento. En Parquet pesa 42 MB. `make pipeline ANIO=2025` hace una prueba rápida con un solo año, en `data/prueba/`.
- Ante una falla pasajera, el cliente hace hasta siete intentos, con esperas de 2 a 60 segundos. Con lo que no va a cambiar, falla de una vez.
- Un contrato de esquema: los nombres y tipos de las 94 columnas están en `config/alcance.yml` y se comparan con la fuente antes de pedir datos.
- Los contratos se piden por año, más una partición para los que no tienen fecha de firma. Lo demás, por lotes de 300 IDs. Cada consulta se compara con su propio `count(*)`, y cada fila con lo que se pidió.
- Un Parquet y un `_manifiesto.json` por tabla. La foto nueva reemplaza a la anterior solo cuando las cinco tablas están completas.
- En dbt, los contratos sin fecha de firma se quedan en el staging y no entran al mart, que agrupa por mes de firma.
- Lo comprobé con datos reales: dos fotos completas seguidas dieron los cinco Parquet idénticos byte a byte. Un corte a propósito al minuto dejó intacta la foto anterior. Una corrida de un año tampoco la tocó. Y una segunda extracción a la vez se detuvo sola.
- Codex revisó toda la rama por su cuenta: 2 hallazgos críticos, 8 importantes y 8 menores. Se corrigieron 12, y cada prueba nueva falla con el código anterior o al dañarlo a propósito. Los otros 6 quedan como están, con el motivo en el PR.

**Qué aprendí:**
- Un conteo que cuadra no basta. Si un CSV se corta después de la última coma, la última fila parece completa y el conteo da bien. Todo CSV de la API termina en salto de línea; si falta, la respuesta llegó cortada.
- La fuente puede actualizarse a mitad de una descarga. Cada respuesta trae la fecha de sus datos en un encabezado, así que se puede detectar y parar antes de mezclar dos versiones.
- El manifiesto sirve para explicar diferencias. Entre dos fotos de la misma madrugada, `adiciones` pasó de 164.319 a 164.558 filas. No era un error: `fuente.version` muestra que SECOP II actualizó esa tabla a la 1:08, entre una y otra. Repetí la foto y salió idéntica.
- Repetir un pedido solo sirve si la falla puede pasar. Un 503 se reintenta; un 403 no, y con token casi siempre significa que el token está mal.
- El token no hace más rápida cada consulta (0,43 s contra 0,48 s de mediana): lo que da es más cuota.
- dbt lee la fecha más reciente. Una prueba de un año en la misma carpeta habría dejado el mart con un solo año, sin ningún aviso.
- Deshacer también puede salir mal. Si el Ctrl+C caía justo entre mover una carpeta y anotarlo, la vuelta atrás se saltaba ese paso y se perdía una tabla de la foto anterior. La solución fue anotar antes de mover. Y si también falla la vuelta atrás, la foto anterior no puede estar en una carpeta que se borra sola.
- Leer un texto «como se pueda» cambia datos sin avisar. Ante un byte dañado, `httpx` pone � y sigue: un ID podía cambiar y todo cuadraba. Ahora se lee de forma estricta y, si no se puede, se repite la petición.
- Dañar el código a propósito muestra qué no vigila ninguna prueba. De 58 cambios de una línea, 6 pasaban sin que nadie lo notara, entre ellos quitar el tiempo límite de las peticiones.

**Qué decidí y por qué:**
- La foto completa es el modo normal y la de un año es la prueba. Van en carpetas distintas, y el extractor se niega a escribir una prueba donde ya hay una foto completa.
- Una columna nueva en la fuente no detiene la carga, porque no la pedimos. Que falte o cambie de tipo una de las nuestras, sí.
- Reintentos propios, sin `tenacity`: son unas 30 líneas que puedo leer y explicar.
- Si la fuente cambia durante la descarga, la extracción falla y se vuelve a correr. Es más barato que explicar una mezcla.
- Las filas se ordenan antes de escribir el Parquet. Así, dos corridas con los mismos datos dan el mismo SHA-256, y comprobarlo es comparar un texto.
- Los lotes siguen en serie. Pedirlos en paralelo se verá en la F10, con el Caribe.

**Con mis palabras:**

*¿Por qué se descarga por páginas y siempre en el mismo orden?*

Porque el volumen de información que estamos manejando es demasiado grande para descargarlo en una sola petición. Dividirlo por páginas permite controlar el consumo de memoria y evitar sobrecargar la API. Mantener un orden estable y único permite que la extracción sea consistente y reduce el riesgo de saltarnos registros o descargarlos duplicados.

*Si la API falla, ¿por qué se espera cada vez más antes de repetir? ¿Qué errores no vale la pena repetir?*

Porque la falla puede deberse a una saturación temporal del servidor o a problemas de conexión. Si hacemos peticiones inmediatamente después de cada fallo, podríamos empeorar la situación. Aumentar progresivamente el tiempo de espera le da al servidor la oportunidad de recuperarse.

Tiene sentido reintentar errores temporales, como los errores 429, 500, 502, 503 o 504. No vale la pena repetir errores relacionados con consultas incorrectas, credenciales inválidas o falta de permisos, como los 400, 401 y 403, porque requieren corregir su causa.

*¿Qué significa que correr dos veces el mismo día dé lo mismo, y cómo se comprueba?*

Significa que el proceso es idempotente: podemos ejecutarlo varias veces sin generar duplicados, acumular información innecesaria o afectar la integridad de los datos. Si la información de origen no ha cambiado, ambas ejecuciones deberían producir resultados equivalentes.

Esto se puede comprobar comparando la cantidad de registros, los identificadores, el contenido y las huellas digitales o hashes de los datos obtenidos en ambas ejecuciones.

*¿Por qué guardar en Parquet y no en CSV?*

Porque Parquet es un formato más eficiente para almacenar y analizar grandes volúmenes de información. Permite comprimir los datos, conservar sus tipos originales y consultar únicamente las columnas que necesitamos, sin tener que leer todo el archivo.

CSV es más sencillo y universal, pero para un proyecto que busca escalar y realizar análisis de datos de manera recurrente, Parquet ofrece mejores condiciones de almacenamiento y rendimiento.

*¿Por qué bajar la foto completa cada semana y no solo lo nuevo? ¿Cuándo cambiaría?*

Porque en SECOP no solamente aparecen nuevos contratos, sino que los contratos existentes también pueden sufrir modificaciones en sus valores, estados, fechas y demás características. Descargar una fotografía completa nos permite tener una visión actualizada de la información y detectar cambios que podrían pasar desapercibidos si solamente descargáramos los registros nuevos.

Cambiaría a una extracción incremental cuando el volumen de datos, los tiempos de ejecución o los costos de procesamiento hagan poco eficiente la descarga completa, siempre que exista una forma confiable de identificar registros nuevos, modificados y eliminados. También mantendría comprobaciones completas periódicas para garantizar la consistencia de la información.

*De entrevista: ¿qué pasa si la API se cae a mitad de la descarga?*

El sistema debería realizar automáticamente los reintentos establecidos, aumentando progresivamente el tiempo de espera. Si después de agotar los intentos la API sigue sin responder, la ejecución debe detenerse de manera controlada, registrar el error y evitar publicar una fotografía incompleta.

La información descargada durante esa ejecución debe mantenerse separada de la última versión válida, de manera que una falla no afecte los datos que ya tenemos disponibles. Así garantizamos que los análisis posteriores se realicen sobre información completa y consistente, aunque temporalmente no sea la más reciente.

## 2026-12-21 · F2 Corte vertical

**Qué hice:**
- Un extractor mínimo (`make extract`): los 31.793 contratos del Atlántico firmados en 2025, conciliados con el `count(*)` de la API, a un Parquet de solo texto en `data/raw/contratos/fecha_extraccion=2026-12-21/`. Sin token tomó 2 peticiones y 4 s. La carga con conciliación salió de la muestra de la F1 a `radar.extract.carga`, que ahora comparten.
- El proyecto dbt en `transform/` (`make build`):
  - una *source* externa sobre el Parquet;
  - `stg_secop__contratos`, una vista con solo la extracción más reciente y sus tipos;
  - `mart_contratos_mensual`, una tabla por mes de firma × departamento × modalidad.

  Son 2 modelos y 15 pruebas, entre ellas el grano único y la conciliación del mart con el staging.
- El exportador (`make export`): el mart pasa a `data/export/mart_contratos_mensual.parquet` solo si trae exactamente las columnas y los tipos de su contrato. Va con Snappy y con la fuente y la licencia en los metadatos: 119 filas, 3,4 KB.
- `make pipeline`, que une los tres pasos. Un clon limpio lo corrió sin `make setup` en 32 s y dio un Parquet idéntico byte a byte.
- La guía de Power BI ([`powerbi/README.md`](../powerbi/README.md)) y el [ADR-004](decisiones/ADR-004-parquet-en-releases-para-power-bi.md), como propuesta.
- La revisión de Codex: 0 hallazgos críticos, 6 importantes y 9 menores. Se corrigieron dos; el resto quedó con su motivo en el PR.
- El pre-release `v0.1.0-rc.1`, con el Parquet, para probar Power BI. Lo generé en un clon limpio de GitHub y salió idéntico al local.
- La prueba en Power BI Desktop, después de fusionar. El Parquet cargó desde el archivo local y desde el pre-release, con 119 filas y 6 columnas en los dos casos. Con él armé un gráfico de contratos por mes, con una barra para cada mes de 2025. Con eso, el ADR-004 pasó a *Aceptada*.

**Qué aprendí:**
- En DuckDB, `sum` de un `decimal(18, 2)` da `decimal(38, 2)`, y `date_trunc` da `timestamp`. Sin un `cast` explícito, el mart no cumple su contrato de exportación.
- dbt-duckdb pasa `external_location` por el `str.format` de Python, así que unas llaves dentro, como `hive_types = {...}`, rompen la *source*. El tipo de `fecha_extraccion` se fija en el staging.
- dbt-duckdb deja la base abierta mientras vive el proceso. En las pruebas hay que soltarla antes de abrirla en solo lectura.
- Con un contrato por grupo, un `count(distinct …)` o un `max(…)` en el mart pasaban por buenos. Probar una agregación exige dos filas en el mismo grupo.
- Power BI no lee Parquet de cualquier URL: el conector solo admite archivos locales y de Azure. Desde GitHub hay que cargarlo antes en memoria con `Binary.Buffer`. Es justo lo que un corte vertical saca a la luz en la semana 2 y no en la 8.
- Con los mismos datos y la misma fecha de extracción, el Parquet sale idéntico byte a byte: se puede comprobar con un SHA-256.
- El Parquet declara el tipo de cada columna, y Power BI los respetó: `mes` como fecha, `contratos` como número entero y `valor_contratos` como número decimal. Un CSV no los trae: Power Query los deduce de las primeras 200 filas.
- Un Parquet vacío no aporta filas al `max(fecha_extraccion)` del staging. dbt volvía a la extracción anterior y la exportaba sin ningún error. Lo encontró la revisión de Codex. Ahora, si el año no tiene contratos, la extracción falla y no escribe nada.

**Qué decidí y por qué:**
- dbt Core 1.12 y no dbt v2: el ADR-002 fijó la 1.12, y la v1.x sigue con soporte completo.
- La exportación va en Python, después de `dbt build`, y no con la materialización `external` de dbt-duckdb. Así, si una prueba falla, no se publica nada.
- Un contrato de exportación: solo sale lo declarado. Una columna de más, como un documento, hace fallar la exportación.
- El raw se particiona por fecha de extracción, en hora de Colombia, y el staging lee solo la más reciente: repetir el mismo día no duplica nada.
- Power BI corre en un PC con Windows. El Parquet le llega desde un pre-release de prueba y, al cerrar la fase, desde la v0.1.0.
- Fusioné la F2 antes de la prueba en Power BI, porque no tenía acceso al PC. El pre-release quedó publicado para hacerla después, y la v0.1.0 sale con la prueba ya hecha.
- La v0.1.0 sale sin captura del visual, solo con el Parquet. La prueba salió bien, pero no alcancé a tomar la captura y por ahora no tengo acceso al PC con Windows. Tampoco anoté la versión de Power BI ni el total de la tarjeta. Las capturas del tablero llegan en la F9.

**El flujo, con mis palabras:**

Entiendo que primero extraemos los datos de SECOP II mediante su API y los almacenamos en archivos Parquet. Luego, mediante DuckDB y dbt, consultamos, transformamos y organizamos esos datos para generar una tabla de análisis mensual, que finalmente exportamos a Parquet para visualizarla en Power BI. Todo este proceso se puede ejecutar con `make pipeline`.

La idea de hacer primero un corte vertical es comprobar que todas las herramientas funcionan correctamente entre sí, utilizando un alcance reducido, antes de desarrollar cada capa en su totalidad. Así podemos detectar problemas de integración desde temprano, evitar reprocesos y tener una primera versión funcional sobre la cual seguir construyendo.

## 2026-12-21 · F1 Conocer la fuente

**Qué hice:**
- Un cliente mínimo de la API de Socrata (`radar.extract`), con SoQL, paginación por `:id` y lotes de 300 IDs. El token viaja solo en el encabezado.
- La muestra de la F1 en DuckDB (`make muestra`): los 31.793 contratos del Atlántico firmados en 2025, con sus procesos, adiciones, modificaciones y proveedores. Toda petición lleva `$select` con la lista blanca, y la descarga se concilia con el `count(*)` de la API: los contratos en total y por ID, y cada lote con su propio conteo.
- Once archivos de consultas en `sql/exploracion/` (`make perfil`): tipos, volumen, nulos, claves, dominios, rangos, cruces, preguntas, contratación directa, calidad y la hoja de validación manual.
- La validación de 10 contratos contra SECOP II ([perfilamiento](perfilamiento.md) §5). SECOP II pide un reCAPTCHA, así que se hizo a mano: la página de cada proceso y, en tres contratos, la del contrato, guardadas en PDF, y de ahí solo cifras, fechas y horas.
- El [diccionario de datos](diccionario_datos.md) de las 94 columnas que se quedan. Salieron 20 de la lista blanca.
- La medición de cómo bajar adiciones y modificaciones, que terminó en el ADR-003.
- Una revisión independiente de toda la rama (Codex). Sus hallazgos se corrigieron con pruebas que fallaban antes de la corrección.

**Qué aprendí:**
- `valor_del_contrato` ya incluye las adiciones, y `valor_modificacion` es el total del contrato en cada versión. Sumarlo no tiene sentido.
- Contratos y procesos vienen en hora de Colombia, pero adiciones y modificaciones vienen en UTC. La zona horaria se decide por columna: `fecha_de_carga` no se verificó y no se convierte.
- La página del proceso en SECOP II no es la del contrato: trae el valor con que se adjudicó y un cronograma planeado, pero no el valor actual, la firma real ni las modificaciones. La del contrato se abre encima, con «Ver contrato», y al imprimirla solo sale su primera pestaña, que tampoco trae la firma. Aun así, las dos sirvieron de patrón porque declaran su zona horaria: confirmaron (a), (b) y (d), y la zona horaria de las tablas. La hora real de firma quedó sin ver.
- `adiciones.tipo` no dice si cambió el valor: en dos de los 10 contratos el valor subió dentro de una «Modificacion General». Una regla tiene que mirar los valores, no la etiqueta.
- Un hallazgo puede ser un artefacto. Parecía que las modificaciones se aprobaban después de la última actualización del contrato, pero la diferencia era de décimas de segundo. Con un minuto de holgura, `ultima_actualizacion` sí sigue a las modificaciones, aunque no a los pagos.
- El contrato cruza con los procesos de su portafolio (100 %), no por `id_contrato` (5 %). Si el portafolio tiene varios, el aviso de la URL escoge el suyo: escoger el adjudicado dejaba 24 contratos ambiguos.
- Un conteo total no basta para conciliar: un contrato repetido puede tapar a uno perdido, y un lote cortado pasa si nadie lo cuenta.
- Una variación neta esconde movimientos: un contrato que sube y después baja parece no haber cambiado. R01 mide el aumento acumulado.
- Un NIT no prueba que el proveedor sea una persona jurídica: 24 contratos con NIT son de personas naturales según el registro.
- El 84 % de contratación directa es casi todo prestación de servicios. La conversación está en los 584 contratos directos que no lo son: son el 2,3 % y suman casi la mitad del valor directo.
- Una descarga larga puede colgarse sin dar error, por ejemplo si el computador entra en reposo. Hay que cortarla cuando se estanca.

**Qué decidí y por qué:**
- La exploración se hace en SQL plano (`sql/exploracion/`) y no en un notebook: los diffs se leen bien y no se guardan salidas con datos.
- Foto completa semanal, y lo que cuelga del contrato se baja por lotes de IDs ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)).
- Los procesos se bajan por portafolio y los proveedores por código, no por año ni por documento. Así cruzan casi todos: cada contrato encuentra su proceso, y el 97,6 % su proveedor (756 no lo encuentran).
- Salen de la lista blanca las columnas constantes, vacías, repetidas o de texto libre sin uso ([perfilamiento](perfilamiento.md) §8).
- La validación manual no anota nombres. Si un proceso tiene varios contratos, cada línea solo se reconoce por el proveedor, así que se compara el rango de valores. El reCAPTCHA de SECOP II no se resuelve ni se esquiva con ningún medio automático: las páginas las guarda una persona.

## 2026-12-21 · F0 Cimientos

**Qué hice:**
- Repositorio git con `main` protegida por convención: todo entra por rama y PR (`chore/f0-cimientos`).
- Entorno Python 3.13 reproducible con uv: `pyproject.toml` declara, `uv.lock` fija las versiones exactas.
- Primera pieza con pruebas: `config/alcance.yml` y su validador `radar.alcance.cargar_alcance()` (39 casos de prueba).
- Hooks de calidad (ruff, detector de secretos) y `make check`, que corre lo mismo que el CI de GitHub Actions.
- Guardas propias en pre-commit (79 casos de prueba): `.env.example` siempre vacío, y ni los secretos del proyecto ni los archivos de datos pueden entrar a Git.
- Revisión independiente de la rama con Codex: 5 hallazgos importantes y 9 menores, todos corregidos con pruebas antes de publicar.
- Plantillas de PR e issues, y este registro de decisiones y bitácora.

**Qué aprendí:**
- La API de datos.gov.co compara texto exacto: `Atlantico` sin tilde devuelve 0 filas sin dar error. Por eso el alcance se valida antes de descargar nada.
- Una misma letra con tilde puede escribirse de dos formas en Unicode (NFC y NFD); se normaliza a NFC para comparar.
- TDD: primero la prueba, verla fallar por la razón correcta, luego el código mínimo que la hace pasar.
- Un secreto que llega a Git queda en el historial aunque se borre después. `detect-secrets` bloquea lo que reconoce como un secreto genérico. Los hooks propios bloquean los valores literales del token de Socrata y de la sal de seudónimos, así como los archivos de datos.
- `detect-secrets` no detectó un token de prueba pegado en `.env.example`. Por eso existe una guarda propia que exige dejar vacías todas sus variables.
- Las acciones de GitHub se fijan por SHA: `setup-uv@v10` no existía como etiqueta y el CI habría fallado en su primera corrida. Dependabot mantiene esos SHA al día.

**Qué decidí y por qué:**
- DuckDB como base analítica ([ADR-001](decisiones/ADR-001-duckdb.md)) y dbt para la transformación ([ADR-002](decisiones/ADR-002-dbt.md)).
- Identidad de git con el correo *noreply* de GitHub, para no exponer el correo personal en un repositorio público.
