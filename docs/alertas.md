# Las alertas para revisión

> **Estado:** F8 · 23-dic-2026. Antes de publicarlas se compara una muestra con SECOP II, a mano ([validación](validacion_alertas.md)).
> **Cifras:** la foto del 22-dic-2026, con los 191.548 contratos firmados del Atlántico, de todos los años.
> **Normas:** se leyeron en su texto oficial. No las revisó un experto.
> **Aviso:** Las alertas son señales calculadas con reglas sobre datos públicos de SECOP II. No constituyen prueba ni indicio de irregularidad: pueden tener causas legítimas o deberse a errores de captura en la fuente. Verifique siempre el expediente en SECOP II antes de sacar conclusiones. Fuente: Colombia Compra Eficiente, datos.gov.co (CC BY-SA 4.0).

Una alerta dice que un contrato merece una segunda mirada, y por qué. Sirve para decidir por dónde empezar a revisar.

## Cómo funcionan

Cada regla mira una sola cosa de un contrato, y da uno de cuatro resultados:

| Resultado | Qué quiere decir |
|---|---|
| Activa | Pasó el umbral. Guarda lo que midió, el umbral y una frase que lo explica |
| Inactiva | Se pudo evaluar, y no lo pasó |
| No evaluable | Le falta un dato. No quiere decir que esté bien |
| No aplica | La regla no es para ese tipo de contrato |

- **Reglas, y no un modelo que aprende.** Un modelo necesita muchos contratos de los que ya se sepa qué pasó, y no los hay. Una regla dice qué midió y desde cuánto, y cualquiera la puede discutir. Las revisiones a mano irán dando esos ejemplos, para una segunda versión.
- **El umbral sale de la norma, si la norma da uno.** Si el tope es el 50 %, se revisa desde el 40 %, para llegar antes. Si no hay norma, es un criterio del proyecto, y la ficha lo dice.
- **Los umbrales no se mueven solos.** Si se recalcularan cada semana, un contrato viejo ganaría o perdería una alerta sin haber cambiado. Cambiar uno es otra versión de la regla: `R01-1` pasa a `R01-2`.
- **Siempre hay falsos positivos y falsos negativos.** Un falso positivo es una alerta con una explicación legítima: cuesta el tiempo de revisarla. Un falso negativo es un contrato que merecía una mirada y no salió, y ese no se ve. Bajar un umbral cambia unos por otros.

### El puntaje

Cada regla pesa, y las reglas van en familias. De cada familia suma solo la alerta que más pesa: alargar un contrato y subirle el valor suele ser un mismo hecho, y no dos.

| Prioridad | Puntaje | Qué quiere decir | Contratos | % |
|---|---|---|---:|---:|
| Alta | 4 o más | Señales de dos familias o más | 1.272 | 0,66 |
| Media | 3 | Una señal fuerte | 6.852 | 3,58 |
| Baja | 1 o 2 | Una señal moderada | 8.188 | 4,27 |
| Sin alerta | 0 | No se activó ninguna de las que se pudieron evaluar | 175.236 | 91,48 |

El corte de Alta pide dos señales distintas y cabe en lo que una persona alcanza a revisar: en 2025 fueron 18 al mes, y 38 en el mes más alto. En cuatro de cada cinco Altas hubo un solo oferente, y después el contrato creció en valor o en plazo.

### Lo que el puntaje no dice

- **No es una probabilidad.** Ordena una lista. No mide qué tan probable es que algo esté mal.
- **«Sin alerta» no quiere decir que esté bien.** Al 21 % de los contratos (39.466) les falta evaluar alguna regla. Por eso cada uno dice cuántas le aplican y cuántas se evaluaron.
- **Que haya más Altas en lo competitivo no quiere decir que la contratación directa esté mejor.** Quedan en Alta el 10,56 % de los contratos competitivos y el 0,13 % de los directos, en buena parte porque a los primeros los miran más reglas: de 6 a 8, frente a 4 a 7. Al régimen especial, solo 2 o 3.
- **No sirve para comparar entidades.** Una sola tiene 379 de las 1.272 Altas. Firma muchos contratos competitivos, y en la mitad se presentó uno solo.

### Con quién se firmó

Las alertas se listan una por una solo si el proveedor es una empresa cuyo nombre se publica ([ADR-007](decisiones/ADR-007-que-alertas-se-publican.md)). Las de personas, consorcios y proveedores sin clasificar se calculan igual, pero solo salen en las cifras de cada entidad. Son 173.101 contratos, con 263 de las 1.272 Altas.

Con el identificador de un contrato cualquiera llega en SECOP II al nombre de quien lo firmó, y una alerta al lado de ese nombre pesa más que el contrato solo. No señalar no es ocultar: el código y los datos son abiertos, y quien repita el cálculo llega a lo mismo. Lo que se decide es que este proyecto no lo publique.

### Dónde están

Salen cada semana, con los demás [datos](https://github.com/francode8/radar-contratacion/releases/latest):

| Archivo | Trae |
|---|---|
| `fct_alertas` | Cada alerta de un contrato con una empresa: qué midió, el umbral y la frase |
| `dim_regla` | Cada regla, con su versión, su familia, su peso y su norma |
| `fct_contratos` | De cada contrato, el puntaje, la prioridad y cuántas reglas le aplican y se evaluaron |
| `ind_entidad_anual` | De cada entidad, qué parte de sus contratos competitivos y directos está en Alta ([I12](indicadores.md#i12--exposición-a-alertas)) |

En `fct_contratos`, la prioridad puede decir dos cosas más, y ninguna es una alerta:

- **«Solo en cifras»:** es con una persona, un consorcio o un proveedor sin clasificar. Lo dicen todos, tengan alertas o no. Si no, el vacío señalaría a los que tienen.
- **«Sin firma»:** todavía no se ha firmado, y no se evalúa.

Para revisar conviene empezar por los que siguen en plazo, después por puntaje y después por valor. Cómo armar esa lista está en la [guía de Power BI](../powerbi/README.md#la-lista-de-revisión).

## Las reglas

| Regla | Familia | Peso | Umbral | Además | Versión | Contratos | Se listan |
|---|---|---:|---|---|---:|---:|---:|
| R01 · Adición cercana al tope | Cambios | 3 | 40 % o más | | 1 | 6.744 | 1.853 |
| R02 · Plazo muy extendido | Cambios | 2 | 50 % o más | 30 días o más | 1 | 9.959 | 2.018 |
| R03 · Un solo oferente | Competencia | 2 | 1 oferente | | 1 | 3.137 | 2.474 |
| R04 · Ventana de ofertas corta | Competencia | 3 | Menos del mínimo de su modalidad | | 1 | 31 | 23 |
| R05 · Contratación directa de alto valor | Competencia | 3 | Más de 1.000 salarios mínimos | | 1 | 1.093 | 915 |
| R06 · Procesos seguidos con el mismo proveedor | Competencia | 3 | 3 procesos o más | 30 días seguidos | 1 | 68 | 59 |
| R07 · Proveedor recién registrado | Proveedor | 2 | Menos de 30 días | Más de 1.000 salarios mínimos | 1 | 79 | 79 |
| R08 · Valor atípico | Valor | 2 | Más de 3,5 | 30 contratos parecidos o más | 1 | 130 | 45 |
| R09 · Pago adelantado alto | Pago | 2 | 40 % o más | | 1 | 18 | 10 |
| R10 · Firma en día no hábil | Calendario | 0 | No tiene | | 1 | 11.409 | 0 |

«Contratos» son los que tienen la regla activa. «Se listan», los que firmó una empresa.

## Las fichas

Las [consultas del final](#repetirlas-desde-el-parquet-crudo) repiten cada regla en un contrato.

### R01 · Adición cercana al tope

**Qué mira.** Cuánto subió el valor del contrato desde la firma. Suma solo los aumentos: que después baje no los borra.

**Por qué.** Las adiciones no pueden pasar del 50 % del valor inicial, medido en salarios mínimos ([Ley 80 de 1993, art. 40, parágrafo](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=304)). Cada aumento se mide con el salario mínimo del año en que se aprobó.

**A quién le aplica.** A los contratos competitivos y directos. El régimen especial sigue sus propias reglas, y la interventoría no tiene ese tope ([Ley 1474 de 2011, art. 85](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=43292)).

**Cuándo no se evalúa.** Si no se sabe cuánto valía al firmarse (25.468 contratos) o si hoy vale más de lo que explican sus modificaciones publicadas (1.422), porque la fuente publica ese detalle con retraso.

**Explicaciones legítimas.** Cantidades de obra que solo se conocen al ejecutar, un servicio que hace falta por más tiempo, o la excepción para los contratos que atendieron la pandemia, que está en el mismo parágrafo.

**En la foto.** 6.744 contratos. El 85 % son de prestación de servicios. En la mitad, el aumento es justo del 50 %, y en 316 lo pasa.

### R02 · Plazo muy extendido

**Qué mira.** Cuántos días se corrió el fin del contrato, frente a lo que duraba al firmarse.

**Por qué.** Si termina durando mucho más de lo pactado, conviene saber qué cambió. Ninguna norma fija un límite: el umbral es un criterio del proyecto. Pide las dos cosas, 50 % y 30 días, porque diez días más en un contrato de quince no dicen nada.

**A quién le aplica.** A todos los contratos firmados.

**Cuándo no se evalúa.** Si no se conoce el plazo que tenía (5.684).

**Explicaciones legítimas.** Suspensiones por lluvias o permisos, prórrogas mientras se firma el contrato siguiente, servicios que se alargan hasta el cierre del año.

**En la foto.** 9.959 contratos; 7.416 son de prestación de servicios. La mitad se alargó más de 90 días. 3.601 tienen también la alerta R01, y por eso están en la misma familia.

### R03 · Un solo oferente

**Qué mira.** Cuántos proveedores se presentaron al proceso.

**Por qué.** Con una sola oferta, la entidad no tuvo con qué comparar. Es una señal moderada, porque pasa mucho y la norma permite adjudicar así si la oferta cumple ([Decreto 1082 de 2015, art. 2.2.1.1.2.2.6](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=77653)).

**A quién le aplica.** A los contratos de las siete modalidades competitivas.

**Cuándo no se evalúa.** Si la fuente dice que no se presentó nadie: hubo contrato, así que el dato está errado (242, regla N19).

**Explicaciones legítimas.** Mercados pequeños o muy especializados, municipios apartados, compras de poco valor.

**En la foto.** 3.137 de los 9.702 que se pudieron evaluar: el 32,3 %. Va del 13,8 % en la licitación de obra al 38,4 % en la menor cuantía.

### R04 · Ventana de ofertas corta

**Qué mira.** Cuántos días hábiles hubo entre la primera publicación del proceso y el cierre de ofertas. No cuenta el día de la publicación, y sí el del cierre.

**Por qué.** Con poco tiempo se enteran menos proveedores. Se activa por debajo del mínimo general de la modalidad, el que valía el día de la publicación:

| Modalidad | Días hábiles | Norma |
|---|---:|---|
| Licitación pública, también la de obra | 10 | [Decreto 1082 de 2015, art. 2.2.1.1.2.1.4](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=77653) |
| Menor cuantía, subasta inversa y concurso de méritos | 5 | El mismo |
| Mínima cuantía, hasta el 23 de marzo de 2022 | 1 | [Ley 1474 de 2011, art. 94](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=43292) |
| Mínima cuantía, desde el 24 de marzo de 2022 | 2 | [Decreto 1860 de 2021, art. 2](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=175187) |

**A quién le aplica.** A los contratos competitivos.

**Cuándo no se evalúa.** Si el proceso no dice cuándo cerró, o si cerró antes de publicarse (3).

**Explicaciones legítimas.** Comprar bienes en grandes almacenes pide un solo día hábil (Decreto 1082 de 2015, art. 2.2.1.2.1.5.3), y la fuente no dice cuáles son. También puede ser una fecha mal escrita, o un proceso que se volvió a abrir.

**En la foto.** 31 contratos; 30 son de mínima cuantía, con un día. De esos, 18 son de servicios, seguros, obra o consultoría, que no se compran en un gran almacén.

### R05 · Contratación directa de alto valor

**Qué mira.** Por cuántos salarios mínimos se firmó un contrato directo.

**Por qué.** En la contratación directa la entidad escoge sin una convocatoria abierta, por una causal que trae la ley. Si vale mucho, conviene leer cómo se justificó. La ley no le pone un tope: 1.000 salarios mínimos es la menor cuantía más alta que permite ([Ley 1150 de 2007, art. 2, num. 2, lit. b](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=184686)), y aquí sirve de referencia. Se mira el valor al firmarse, porque de las adiciones se ocupa R01.

**A quién le aplica.** A los contratos directos, menos los 3.348 de causales en las que no hay con quién competir: convenios con otra entidad, compra o arriendo de un inmueble, préstamos de uso y crédito público.

**Cuándo no se evalúa.** Si el contrato vale cero (34).

**Explicaciones legítimas.** Un servicio muy especializado o que solo ofrece un proveedor, o una urgencia manifiesta.

**En la foto.** 1.093 contratos; 1.057 son de prestación de servicios. Una sola entidad tiene 734.

### R06 · Procesos seguidos con el mismo proveedor

**Qué mira.** En cuántos procesos distintos firmó la entidad con el mismo proveedor y la misma familia de productos, en 30 días seguidos.

**Por qué.** Varias compras seguidas de lo mismo quizá cabían en una sola, con más competencia. Ninguna norma dice cuántas son muchas: es un criterio del proyecto. Se cuentan procesos, y no contratos, porque uno solo puede dar varios.

**A quién le aplica.** A los contratos competitivos y directos, menos las causales que R05 deja por fuera y los servicios contratados de forma directa, que se firman persona por persona.

**Cuándo no se evalúa.** Si no dice qué se compró (4), o con quién.

**Explicaciones legítimas.** Compras distintas que caen en la misma familia, sedes que compran por su cuenta, pedidos que se repiten.

**En la foto.** 68 contratos, de 18 grupos. El más grande tiene 5 procesos.

### R07 · Proveedor recién registrado

**Qué mira.** Cuántos días llevaba la empresa registrada en SECOP II cuando firmó, si el contrato pasa de 1.000 salarios mínimos.

**Por qué.** De una empresa que acaba de llegar no hay contratos anteriores para mirar. Si el contrato es grande, conviene confirmar su experiencia. Los dos umbrales son un criterio del proyecto.

**A quién le aplica.** A los 18.447 contratos con empresas cuyo nombre se publica. Una persona se registra cuando la van a contratar, y eso no dice nada.

**Cuándo no se evalúa.** Si firmó antes de registrarse (5, regla N21) o si el contrato vale cero (257).

**Explicaciones legítimas.** Para firmar por SECOP II hay que registrarse, y una empresa con años de experiencia puede hacerlo por primera vez.

**En la foto.** 79 contratos: 55 directos y 24 de régimen especial. 32 se firmaron en la primera semana.

### R08 · Valor atípico

**Qué mira.** Qué tan por encima está el valor del contrato del de los parecidos: la misma clase de producto, el mismo tipo de contrato y el mismo tipo de proveedor, persona o no.

**Por qué.** Puede ser un contrato distinto de los demás, o un cero de más.

**Cómo se mide.** Con un z robusto. El z común usa el promedio y la desviación estándar, y un solo valor enorme infla los dos y se esconde a sí mismo. El robusto usa la mediana y la MAD, que es la mediana de las distancias a la mediana: un valor enorme casi no las mueve. Se calcula sobre el logaritmo, porque los contratos se comparan por veces y no por restas: de 1 a 10 millones hay lo mismo que de 10 a 100.

> z = 0,6745 × (logaritmo del valor − mediana) ÷ MAD

Más de 3,5 es un posible valor atípico, según Iglewicz y Hoaglin, en el [manual de estadística del NIST](https://www.itl.nist.gov/div898/handbook/eda/section3/eda35h.htm). La mediana y la MAD de 170 grupos están fijas en `umbrales_valor`, y se revisan una vez al año.

**A quién le aplica.** A todos los contratos firmados.

**Cuándo no se evalúa.** Si su grupo tiene menos de 30 contratos o casi todos valen lo mismo, o si vale cero (10.105).

**Explicaciones legítimas.** Un contrato de varios años o de muchas sedes, o una clase de producto tan amplia que junta cosas distintas.

**En la foto.** 130 contratos; 13 son valores extremos (regla Q05), y se revisan primero como un posible error. Los 419 que valen mucho menos que los parecidos no son una alerta: los cuenta la regla de calidad N22.

### R09 · Pago adelantado alto

**Qué mira.** Qué parte del valor se paga antes de recibir algo.

**Por qué.** Ni el anticipo ni el pago anticipado pueden pasar del 50 % del valor ([Ley 80 de 1993, art. 40, parágrafo](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=304)).

**No son lo mismo.** El anticipo sigue siendo dinero público, y pasa a ser del contratista a medida que cumple: eso es amortizarlo. El pago anticipado es parte del precio, y es suyo desde que lo recibe ([Colombia Compra Eficiente, concepto C-796 de 2022](https://relatoria.colombiacompra.gov.co/wp-content/uploads/2024/05/1677166345567-C-796.docx)). La fuente trae una sola columna para los dos: hay que leer el contrato para saber cuál es.

**A quién le aplica.** A los contratos competitivos y directos. El régimen especial no tiene ese tope.

**Cuándo no se evalúa.** Si el contrato vale cero (501).

**Explicaciones legítimas.** Equipos que se fabrican por encargo, u obras que empiezan con una compra grande de materiales.

**En la foto.** 18 contratos. Solo 31 dicen que tienen un pago adelantado, y ninguno pasa del 50 %. Que tan pocos lo digan sugiere que muchas entidades no llenan esa columna.

### R10 · Firma en día no hábil

**Qué mira.** Si se firmó un sábado, un domingo o un festivo ([Ley 51 de 1983](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=4954) y, desde 2026, [Ley 2578 de 2026, art. 6](http://www.secretariasenado.gov.co/senado/basedoc/ley_2578_2026.html)).

**Por qué pesa cero.** Firmar en línea un sábado es corriente. Los contratos firmados esos días no tienen más alertas de otro tipo que los demás, sino menos. Se mide, y no suma puntaje ni sale en la lista.

**En la foto.** 11.409 contratos: 8.646 en sábado, 2.380 en domingo y 383 en un festivo entre semana.

## Repetirlas desde el Parquet crudo

Las consultas leen los archivos como llegaron de la API, y de este proyecto solo usan los seeds: el salario mínimo, los festivos, el índice de precios y las medianas. Con esa foto en `data/raw/`:

1. Copia en `data/consulta.sql` (Git no lo sigue) el arranque y, debajo, la consulta de la regla.
2. En la primera línea, escribe el identificador del contrato.
3. Corre:

```bash
uv run --locked python -c "import duckdb; duckdb.sql(open('data/consulta.sql').read()).show(max_width=250)"
```

La última columna, `valor_observado`, es la que se compara con el umbral. Son cortas a propósito, y dejan por fuera los casos raros. En 17.419 casos de la foto dieron lo mismo que el proyecto en 17.391: si una no coincide, el modelo de la regla (`transform/models/marts/alertas/`) dice por qué.

**Arranque**

```sql
set variable contrato = 'CO1.PCCNTR.…';

create view contratos as from 'data/raw/contratos/fecha_extraccion=2026-12-22/contratos.parquet';
create view procesos as from 'data/raw/procesos/fecha_extraccion=2026-12-22/procesos.parquet';
create view modificaciones as
from 'data/raw/modificaciones/fecha_extraccion=2026-12-22/modificaciones.parquet';
create view adiciones as from 'data/raw/adiciones/fecha_extraccion=2026-12-22/adiciones.parquet';
create view proveedores as
from 'data/raw/proveedores/fecha_extraccion=2026-12-22/proveedores.parquet';
create view salarios as from 'transform/seeds/smmlv.csv';
create view festivos as from 'transform/seeds/festivos.csv';

create view contrato as
select *, cast(fecha_de_firma as date) as firma, cast(valor_del_contrato as double) as valor
from contratos
where id_contrato = getvariable('contrato');

-- El proceso del que salió es el que trae el mismo aviso en su enlace.
create view proceso as
select procesos.*
from procesos
inner join contrato
    on
        procesos.id_del_portafolio = contrato.proceso_de_compra
        and regexp_extract(procesos.urlproceso, 'noticeUID=([^&]+)', 1)
        = regexp_extract(contrato.urlproceso, 'noticeUID=([^&]+)', 1);

-- Sus cambios publicados, en orden. Las horas vienen en UTC: Colombia va cinco atrás.
create view cambios as
select
    row_number() over (
        order by fecha_de_aprobacion, fecha_version, cast(numero_version as integer)
    ) as orden,
    adiciones.tipo,
    cast(cast(fecha_de_aprobacion as timestamp) - interval 5 hour as date) as aprobado,
    cast(cast(fecha_inicio_contrato as timestamp) - interval 5 hour as date) as inicio,
    cast(cast(fecha_fin_contrato as timestamp) - interval 5 hour as date) as fin,
    cast(dias_extendidos as integer) as dias,
    cast(valor_modificacion as double) as valor
from modificaciones
left join adiciones
    on modificaciones.identificador_modificacion = adiciones.identificador
where
    modificaciones.id_contrato = getvariable('contrato')
    and estado_modificacion = 'Publicado';

-- Cuánto valía al firmarse. Si no ha cambiado, lo de hoy. Si cambió, lo adjudicado en su proceso o,
-- si no lo dice, su precio base; pero si el proceso dio varios contratos, ese no es el de uno.
create view al_firmarse as
select
    salarios.valor as salario,
    coalesce(
        case
            when primero.orden is null then contrato.valor
            -- Suspender o reactivar un contrato no cambia su valor.
            when primero.tipo in ('Suspensión', 'Reactivación', 'Conclusion') then primero.valor
            when (select count(*) from contratos where urlproceso = contrato.urlproceso) = 1
                then coalesce(
                    nullif(cast(proceso.valor_total_adjudicacion as double), 0),
                    cast(proceso.precio_base as double)
                )
        end,
        contrato.valor
    ) as valor
from contrato
inner join salarios on year(contrato.firma) = salarios.anio
left join proceso on true
left join cambios as primero on primero.orden = 1;
```

**R01 · Cuánto suman sus aumentos**

```sql
with aumentos as (
    select
        greatest(cambios.valor - lag(cambios.valor, 1, al_firmarse.valor) over (order by orden), 0)
            as pesos,
        pesos / salarios.valor as en_salarios
    from cambios
    cross join al_firmarse
    inner join salarios on year(cambios.aprobado) = salarios.anio
)
select
    al_firmarse.valor as al_firmarse,
    al_firmarse.valor / al_firmarse.salario as al_firmarse_en_salarios,
    sum(aumentos.pesos) as aumentos,
    coalesce(sum(aumentos.en_salarios), 0) as aumentos_en_salarios,
    round(aumentos_en_salarios / al_firmarse_en_salarios, 4) as valor_observado
from al_firmarse
left join aumentos on true
group by al_firmarse.valor, al_firmarse.salario
```

**R02 · Cuánto se alargó**

```sql
select
    coalesce(primero.inicio, cast(contrato.fecha_de_inicio_del_contrato as date)) as empieza,
    cast(contrato.fecha_de_fin_del_contrato as date) as termina_hoy,
    -- El fin de su primera versión ya trae los días de ese cambio: se le restan.
    coalesce(
        primero.fin - if(primero.tipo = 'Modificacion General', primero.dias, 0), termina_hoy
    ) as terminaba,
    terminaba - empieza as dias_al_firmarse,
    termina_hoy - terminaba as dias_de_mas,
    round(dias_de_mas / dias_al_firmarse, 4) as valor_observado
from contrato
left join cambios as primero on primero.orden = 1
```

**R03 · Cuántos se presentaron**

```sql
select
    modalidad_de_contratacion,
    -- Si no dice de cuántos proveedores son, se cuentan las respuestas.
    coalesce(
        nullif(cast(proveedores_unicos_con as integer), 0),
        cast(respuestas_al_procedimiento as integer)
    ) as valor_observado
from proceso
```

**R04 · Cuántos días hábiles hubo**

```sql
with fechas as (
    select
        -- Cada fase de un proceso es otra fila: vale la primera publicación.
        (
            select min(cast(fecha_de_publicacion_del as date))
            from procesos
            where id_del_portafolio = proceso.id_del_portafolio
        ) as publicado,
        cast(proceso.fecha_de_recepcion_de as date) as cierre
    from proceso
)
select
    publicado,
    cierre,
    count(*) filter (
        isodow(dia) < 6 and cast(dia as date) not in (select fecha from festivos)
    ) as valor_observado
from fechas
cross join range(publicado + 1, cierre + 1, interval 1 day) as dias (dia)
group by publicado, cierre
```

**R05 · Por cuántos salarios mínimos se firmó**

```sql
select
    contrato.justificacion_modalidad_de as causal,
    al_firmarse.valor as al_firmarse,
    round(al_firmarse.valor / al_firmarse.salario, 4) as valor_observado
from contrato
cross join al_firmarse
```

**R06 · Cuántos procesos seguidos**

```sql
with compras as (
    -- Lo que esa entidad le compró a ese proveedor en esa familia de productos. No cuentan el
    -- régimen especial, los servicios directos ni las causales en las que no hay con quién competir.
    select
        contratos.proceso_de_compra as proceso,
        cast(contratos.fecha_de_firma as date) as firma
    from contratos
    inner join contrato
        on
            contratos.codigo_entidad = contrato.codigo_entidad
            and contratos.documento_proveedor = contrato.documento_proveedor
            and left(contratos.codigo_de_categoria_principal, 7)
            = left(contrato.codigo_de_categoria_principal, 7)
    inner join 'transform/seeds/mapa_modalidades.csv' as modalidades
        on contratos.modalidad_de_contratacion = modalidades.modalidad
    where
        grupo_modalidad in ('Competitiva', 'Directa')
        and (
            grupo_modalidad = 'Competitiva'
            or contratos.tipo_de_contrato <> 'Prestación de servicios'
        )
        and coalesce(contratos.justificacion_modalidad_de, '') not in (
            select causal from 'transform/seeds/mapa_causales.csv' where sin_mercado
        )
)
-- Los 30 días que terminan en cada firma, si dentro queda la de este contrato.
select
    ultimas.firma - 29 as desde,
    ultimas.firma as hasta,
    count(distinct anteriores.proceso) as valor_observado
from (select distinct firma from compras) as ultimas
cross join contrato
inner join compras as anteriores
    on ultimas.firma - anteriores.firma between 0 and 29
where ultimas.firma - contrato.firma between 0 and 29
group by ultimas.firma
order by valor_observado desc
limit 1
```

**R07 · Cuántos días llevaba registrada**

```sql
with registro as (
    select min(cast(cast(fecha_creacion as timestamp) - interval 5 hour as date)) as dia
    from proveedores
    inner join contrato on proveedores.codigo = contrato.codigo_proveedor
)
select
    registro.dia as se_registro,
    contrato.firma,
    round(al_firmarse.valor / al_firmarse.salario) as salarios,
    contrato.firma - registro.dia as valor_observado
from contrato
cross join registro
cross join al_firmarse
```

**R08 · Qué tan lejos está de los parecidos**

```sql
with persona as (
    -- Por su documento o por su tipo en el registro de proveedores.
    select
        coalesce(
            bool_or(
                contrato.tipodocproveedor ilike 'cédula%'
                or proveedores.tipo_empresa ilike 'persona natural%'
            ),
            false
        ) as es_persona
    from contrato
    left join proveedores on contrato.codigo_proveedor = proveedores.codigo
)
select
    -- En pesos de diciembre de 2025, como los del grupo.
    contrato.valor * 152.27 / ipc.indice as valor_constante,
    exp(grupos.mediana_log) as mediana,
    valor_constante / mediana as veces,
    round(0.6745 * (ln(valor_constante) - grupos.mediana_log) / grupos.mad_log, 4)
        as valor_observado
from contrato
cross join persona
inner join 'transform/seeds/ipc.csv' as ipc
    on date_trunc('month', contrato.firma) = ipc.mes
inner join 'transform/seeds/umbrales_valor.csv' as grupos
    on
        substr(contrato.codigo_de_categoria_principal, 4, 6) = cast(grupos.clase as varchar)
        and contrato.tipo_de_contrato = grupos.tipo_de_contrato
        and persona.es_persona = grupos.es_persona
```

**R09 · Qué parte se paga por adelantado**

```sql
select
    valor,
    cast(valor_de_pago_adelantado as double) as pago_adelantado,
    round(pago_adelantado / valor, 4) as valor_observado
from contrato
```

**R10 · Si el día era hábil**

```sql
select
    contrato.firma,
    dayname(contrato.firma) as dia,
    festivos.nombre as festivo,
    cast(isodow(contrato.firma) > 5 or festivo is not null as integer) as valor_observado
from contrato
left join festivos on contrato.firma = festivos.fecha
```
