# Power BI · leer los Parquet del proyecto

Esta guía explica cómo leer en Power BI Desktop, en un PC con Windows, los Parquet que publica el proyecto: primero desde un archivo local y después desde la URL de un GitHub Release. La F2 probó las dos formas con el mart mensual ([ADR-004](../docs/decisiones/ADR-004-parquet-en-releases-para-power-bi.md)). La sección 5 explica cómo armar el modelo en estrella de la F5; la 6, cómo leer los indicadores de la F7, y la 7, cómo armar la lista de revisión con las alertas de la F8. La 9 explica las medidas del tablero, que trae todo eso ya hecho.

El archivo es `mart_contratos_mensual.parquet`: contratos y valor por mes de firma, departamento y modalidad. El de la v0.1.0 trae los contratos del Atlántico firmados en 2025: 119 filas, sin datos personales. Desde la F3, `make pipeline` produce ese archivo con todos los años. Las cifras están sin depurar: pesos corrientes, con valores cero y extremos incluidos.

> En Windows no se hace ningún commit. El archivo `.pbix` se guarda fuera del repositorio: Git lo ignora y no se publica.

## 1. Instalar Power BI Desktop

Instálalo desde Microsoft Store (busca «Power BI Desktop») o desde la página de descargas de Microsoft. Es gratis y no hace falta iniciar sesión: si al abrirlo pide una cuenta, cierra ese cuadro.

## 2. Leer el Parquet en local

1. Descarga el archivo del release con el navegador: <https://github.com/francode8/radar-contratacion/releases/download/v0.1.0/mart_contratos_mensual.parquet>.
2. En Power BI: **Obtener datos → Más… →** busca **Parquet → Conectar**.
3. En **URL**, pega la ruta completa del archivo descargado. Por ejemplo: `C:\Users\<tu usuario>\Downloads\mart_contratos_mensual.parquet`.
   Si el cuadro no acepta la ruta, usa **Obtener datos → Consulta en blanco → Editor avanzado** con `Parquet.Document(File.Contents("C:\Users\<tu usuario>\Downloads\mart_contratos_mensual.parquet"))`.
4. Elige **Transformar datos** para abrir Power Query y mira el tipo de cada columna (el ícono a la izquierda del nombre). Power BI reconoce `mes` como fecha, `contratos` como número entero y `valor_contratos` como número decimal, sin fijar nada a mano.
5. **Cerrar y aplicar.**

## 3. Leer el Parquet desde el release

1. En Power BI: **Obtener datos → Consulta en blanco**, y en Power Query, **Editor avanzado**.
2. Reemplaza todo con esta consulta:

   ```m
   let
       Etiqueta = "v0.1.0",  // "latest" lee el último release publicado
       Ruta =
           if Etiqueta = "latest"
           then "francode8/radar-contratacion/releases/latest/download/mart_contratos_mensual.parquet"
           else "francode8/radar-contratacion/releases/download/" & Etiqueta & "/mart_contratos_mensual.parquet",
       Origen = Parquet.Document(Binary.Buffer(Web.Contents("https://github.com", [RelativePath = Ruta])))
   in
       Origen
   ```

3. Si pregunta cómo conectarse a `https://github.com/`, elige **Anónimo**: el release es público.
4. Revisa los tipos como en el paso anterior. Si también cargaste el archivo local, cambia el nombre de esta consulta para distinguirlas. Luego **Cerrar y aplicar.**

**Qué trae cada release.** La v0.1.0 trae el Atlántico de 2025: 119 filas y 31.793 contratos. Desde la v0.2.0 el archivo trae todos los años, desde noviembre de 2016. Con `"latest"`, el informe pasa solo de la una a la otra. Entonces cambian el total de la tarjeta y el título del visual, que hablan de 2025. Desde la v0.3.0 hay siete archivos más, los de la estrella, y este conserva sus columnas y sus tipos.

**Los datos de cada semana.** Cada lunes sale un release `datos-AAAA-MM-DD`, con la fecha de la foto y todos los archivos. Las versiones `vX.Y.Z` son del código, y desde la v0.4.0 no traen archivos.

**Por qué lleva `Binary.Buffer`.** Según la [documentación del conector Parquet](https://learn.microsoft.com/en-us/power-query/connectors/parquet), `Parquet.Document` solo lee directamente archivos locales, de Azure Blob Storage y de ADLS Gen2. Un archivo pequeño de otra fuente, como GitHub, se lee si antes se carga completo en memoria con `Binary.Buffer`. Sin eso aparece el error *«Parquet.Document cannot be used with streamed binary values»*.

**Por qué `RelativePath`.** Con la URL partida en una base fija (`https://github.com`) y una ruta relativa, el servicio de Power BI puede validar el origen y programar el refresco en la nube. Este proyecto no lo usa todavía: el servicio pide una cuenta de trabajo o de estudio.

**`Etiqueta`.** `"v0.1.0"` o `"datos-AAAA-MM-DD"` leen siempre el mismo archivo. `"latest"` lee el de la última semana publicada: basta con actualizar el informe. Ninguna versión de código queda como «latest».

## 4. El visual de la F2

La F2 probó la cadena con un gráfico de contratos por mes. Así se arma, con una tarjeta para comprobar el total:

1. Un **gráfico de columnas agrupadas** con `mes` en el eje X y `contratos` como valor (suma). Si Power BI convierte `mes` en una jerarquía (Año, Trimestre, Mes…), abre la flecha del campo en el eje y elige `mes` en lugar de **Jerarquía de fechas**: así queda una columna por mes.
2. Una **tarjeta** con la suma de `contratos`. En la v0.1.0 debe dar 31.793, las filas que concilió el extractor con la API.
3. Título: **Contratos firmados por mes · Atlántico 2025**.
4. Un cuadro de texto con la fuente: **Fuente: SECOP II (datos.gov.co), CC BY-SA 4.0**.

## 5. El modelo en estrella

> **Sin probar todavía en Power BI.** Esta sección sale de la documentación de Microsoft y se comprueba en la F9.

Desde la v0.3.0, cada release de datos trae también las siete tablas de la estrella. En el centro están los hechos, que se cuentan y se suman; alrededor, las dimensiones, por las que se filtra.

| Archivo | Una fila por |
|---|---|
| `fct_contratos` | contrato |
| `fct_modificaciones` | modificación publicada de un contrato |
| `dim_entidad` | entidad que compra |
| `dim_proveedor` | proveedor; las personas salen con un seudónimo ([ADR-005](../docs/decisiones/ADR-005-seudonimos-para-las-personas.md)) |
| `dim_modalidad` | modalidad de contratación |
| `dim_categoria` | clase UNSPSC: qué se compra |
| `dim_fecha` | día, de 2015 a 2027 |

### Cargar las tablas

1. Crea una **consulta en blanco**, llámala `LeerTabla` y pega esto en el **Editor avanzado**:

   ```m
   (tabla as text) as table =>
       let
           Ruta = "francode8/radar-contratacion/releases/latest/download/" & tabla & ".parquet"
       in
           Parquet.Document(Binary.Buffer(Web.Contents("https://github.com", [RelativePath = Ruta])))
   ```

2. Por cada archivo, crea otra consulta en blanco con su nombre y esta línea: `= LeerTabla("fct_contratos")`.
3. En `dim_fecha`, agrega un paso que deje solo las filas con `fecha_key` mayor que 0. Las otras dos, -1 y -2, no son un día: son «Sin información» y «Fuera del calendario».
4. **Cerrar y aplicar.** Luego marca `dim_fecha` como **tabla de fechas**, con la columna `fecha`. Power BI [pide](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-date-tables) que esa columna no tenga nulos ni días faltantes; por eso se quitan antes las dos filas sin día.

Un contrato sin fecha no se pierde: en los visuales por fecha sale como «(En blanco)».

> **No actualices el tablero mientras sale un release.** Sale los lunes, sin hora fija. Cada consulta pregunta por su cuenta cuál es el último, y unas tablas quedarían de una semana y otras de la siguiente: por ejemplo, contratos sin su proveedor. Si pasa, actualiza otra vez. En la F9 se busca que todas lean el mismo release.

### Relacionar las tablas

Todas las relaciones son de varios a uno, con filtro en una sola dirección: de la dimensión hacia los hechos.

| Desde | Hacia | Activa |
|---|---|---|
| `fct_contratos[entidad_key]` | `dim_entidad[entidad_key]` | Sí |
| `fct_contratos[proveedor_key]` | `dim_proveedor[proveedor_key]` | Sí |
| `fct_contratos[modalidad_key]` | `dim_modalidad[modalidad_key]` | Sí |
| `fct_contratos[categoria_key]` | `dim_categoria[categoria_key]` | Sí |
| `fct_contratos[fecha_firma_key]` | `dim_fecha[fecha_key]` | Sí |
| `fct_contratos[fecha_inicio_key]` | `dim_fecha[fecha_key]` | No |
| `fct_contratos[fecha_fin_key]` | `dim_fecha[fecha_key]` | No |
| `fct_modificaciones[id_contrato]` | `fct_contratos[id_contrato]` | Sí |
| `fct_modificaciones[fecha_aprobacion_key]` | `dim_fecha[fecha_key]` | No |

Entre dos tablas [solo puede haber un camino activo](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-relationships-understand). Por eso `dim_fecha` filtra por la fecha de firma, y las otras fechas se usan dentro de una medida:

```dax
Contratos que terminan =
CALCULATE (
    COUNTROWS ( fct_contratos ),
    USERELATIONSHIP ( fct_contratos[fecha_fin_key], dim_fecha[fecha_key] )
)
```

### Comprobar que quedó bien

Con la foto del 22 de diciembre de 2026, `COUNTROWS(fct_contratos)` da 193.681. Con un filtro en `dim_fecha` que quite «(En blanco)» da 191.548, los contratos firmados: lo mismo que suma `contratos` en el mart mensual.

## 6. Los indicadores

> **Sin probar todavía en Power BI.** Se comprueba en la F9, con la sección 5.

Desde la F7, cada release de datos trae dos tablas más. Se cargan igual, con `LeerTabla`. Qué mide cada indicador, y sus límites, está en [`docs/indicadores.md`](../docs/indicadores.md).

| Archivo | Una fila por |
|---|---|
| `ind_entidad_anual` | medida de una entidad, en un año y un ámbito |
| `ind_proceso` | proceso competitivo que terminó en contrato |

Las relaciones son como las demás, de varios a uno y con filtro en una sola dirección. Todas van activas:

| Desde | Hacia |
|---|---|
| `ind_entidad_anual[entidad_key]` | `dim_entidad[entidad_key]` |
| `ind_entidad_anual[fecha_anio_key]` | `dim_fecha[fecha_key]` |
| `ind_proceso[entidad_key]` | `dim_entidad[entidad_key]` |
| `ind_proceso[modalidad_key]` | `dim_modalidad[modalidad_key]` |
| `ind_proceso[fecha_publicacion_key]` | `dim_fecha[fecha_key]` |

`fecha_anio_key` es el 1 de enero de cada año. Por eso `ind_entidad_anual` se filtra por año, nunca por mes: con un filtro en julio saldría vacía.

### Leer una medida

La columna `valor` mezcla pesos, porcentajes y puntos, así que nunca se suma. En **Herramientas de columnas → Resumen**, ponla en **No resumir**. Haz lo mismo con `n_base` y `n_total`.

Para un visual de una entidad, un año, un ámbito y una medida:

```dax
Valor del indicador =
IF ( COUNTROWS ( ind_entidad_anual ) = 1, MAX ( ind_entidad_anual[valor] ) )
```

Si hay más de una fila, queda en blanco en vez de mostrar una suma que no existe. Si el valor está vacío, la columna `nota` dice por qué: conviene ponerla en la información sobre herramientas del visual.

Para juntar entidades o años se suman los totales, y después se divide:

```dax
Indicador en conjunto =
VAR Base =
    CALCULATE (
        SUM ( ind_entidad_anual[n_base] ),
        NOT ISBLANK ( ind_entidad_anual[numerador] )
    )
RETURN
    IF (
        HASONEVALUE ( ind_entidad_anual[medida] )
            && HASONEVALUE ( ind_entidad_anual[ambito] )
            && Base >= 30,
        DIVIDE ( SUM ( ind_entidad_anual[numerador] ), SUM ( ind_entidad_anual[denominador] ) )
    )
```

`Base` son los contratos, o procesos, de las filas que sí entran: con menos de 30 queda en blanco, como en la tabla. También queda en blanco en I05 e I06, que no se pueden juntar, y en I01, que no es una división: para I01 basta con sumar `numerador`. No cuenta los años de I10 sin restricción, ni el que no ha terminado, ni las casillas de I12 que dicen «Por privacidad»: esas filas no traen totales.

### Comprobar que quedó bien

Con la foto del 22 de diciembre de 2026, `COUNTROWS(ind_entidad_anual)` da 42.985 y `COUNTROWS(ind_proceso)`, 9.563. Con la medida `pct_un_oferente` y el ámbito «Todos», `Indicador en conjunto` da 33,7 %.

## 7. Las alertas

> **Sin probar todavía en Power BI.** Se comprueba en la F9, con las secciones 5 y 6.

Desde la v0.5.0, cada release de datos trae dos tablas más, que se cargan con `LeerTabla`. Qué mira cada regla está en [`docs/alertas.md`](../docs/alertas.md).

| Archivo | Una fila por |
|---|---|
| `fct_alertas` | alerta de un contrato con una empresa: qué midió, desde cuánto se revisa y una frase que lo explica |
| `dim_regla` | regla de alerta, con su versión, su familia, su peso y su norma |

Las relaciones son de varios a uno, con filtro en una sola dirección, y las dos van activas:

| Desde | Hacia |
|---|---|
| `fct_alertas[id_contrato]` | `fct_contratos[id_contrato]` |
| `fct_alertas[regla_key]` | `dim_regla[regla_key]` |

Así, un filtro de entidad, año o modalidad llega hasta las alertas. Al revés no: para ver los contratos de una regla, el visual parte de `fct_alertas`.

`valor_observado` y `umbral` van en la unidad de su regla: razones, días, procesos o salarios mínimos. Ponlas en **No resumir**, y también `puntaje_alerta`, `reglas_aplicables` y `reglas_evaluadas`.

### Qué dice `prioridad`

| Valor | Qué quiere decir |
|---|---|
| «Alta», «Media», «Baja» | Por dónde empezar a revisar |
| «Sin alerta» | No se activó ninguna de las reglas que se pudieron evaluar. No quiere decir que esté bien |
| «Solo en cifras» | Es con una persona, un consorcio o un proveedor sin clasificar. No dice si tiene alertas: solo cuenta en el indicador I12 de su entidad ([ADR-007](../docs/decisiones/ADR-007-que-alertas-se-publican.md)) |
| «Sin firma» | Todavía no se ha firmado, y no se evalúa |

Una tarjeta con los contratos en Alta cuenta solo los que se listan. Para una entidad y un año, el porcentaje con todos sus proveedores es I12.

### La lista de revisión

Es una tabla con los contratos en prioridad Alta, Media y Baja: entidad, proveedor, valor, puntaje, por qué salió y `url_proceso`, para abrir el expediente. Va ordenada así:

1. **Primero, los que siguen en plazo:** ahí una revisión todavía puede servir a tiempo.
2. Después, por puntaje.
3. Después, por valor.

Power BI ordena por varias columnas con Mayús + clic en cada encabezado. Para saber cuáles siguen en plazo se agrega una columna calculada, y para ver por qué salió cada uno, una medida:

```dax
Sigue en plazo =
IF ( fct_contratos[fecha_fin] >= fct_contratos[fecha_extraccion], "Sí", "No" )
```

```dax
Por qué =
CONCATENATEX ( fct_alertas, fct_alertas[explicacion], UNICHAR ( 10 ), fct_alertas[regla_key] )
```

El estado del contrato no sirve para eso: «Modificado» incluye contratos que ya terminaron.

**La página lleva el aviso completo** ([diseño técnico, §11](../docs/diseno_tecnico.md#11-privacidad-y-lenguaje)), y ninguna lista ordena entidades ni proveedores por cuántas alertas tienen.

### Comprobar que quedó bien

Con la foto del 22 de diciembre de 2026, `COUNTROWS(fct_alertas)` da 7.476. En `fct_contratos` hay 1.009 contratos en prioridad Alta, 1.948 en Media y 2.782 en Baja, y 34 de los que están en Alta siguen en plazo. Con la medida `pct_competitivos_alta` y el ámbito «Todos», `Indicador en conjunto` da 11,4 %.

## 8. La calidad de los datos

> **Sin probar todavía en Power BI.** Se comprueba en la F9, con las secciones 5 a 7.

Desde la v0.6.0, cada release de datos trae también `dq_resultados`: una fila por revisión, con cuántos registros tienen ese problema, de cuántos, y qué se hizo con ellos. Solo trae conteos, y las revisiones están explicadas en [`docs/calidad_datos.md`](../docs/calidad_datos.md).

No se relaciona con ninguna otra tabla, así que los filtros del tablero no la cambian: siempre habla de todos los datos. `registros`, `total`, `porcentaje` y `tope_porcentaje` van en **No resumir**, porque un contrato puede tener varios problemas. `porcentaje` ya viene de 0 a 100.

## 9. Las medidas del tablero

El tablero está en `powerbi/Radar.pbip`, como proyecto PBIP: son archivos de texto, y Git ve cada cambio. El modelo ya trae las tablas, las relaciones y los formatos de las secciones 5 a 8.

Las medidas están en la tabla `Medidas`, en carpetas. Cada una dice qué cuenta: se lee al dejar el cursor encima del nombre.

| Carpeta | Qué tiene |
|---|---|
| Base | Los contratos firmados, su valor y la fecha de los datos |
| Por periodo | Las de los gráficos por mes y por año. Usan la tabla `Periodo`: si usaran `dim_fecha`, al escoger un año solo quedaría ese |
| Modalidad, Competencia, Cambios y Alertas | Las de las páginas 2 a 5 |
| Fichas | Una entidad frente a sus pares, y de quién depende un proveedor |
| Frases | La frase con la que responde cada página, y los textos chicos |
| Para aprender | Las diez del [diseño técnico, §13](../docs/diseno_tecnico.md#medidas-dax-que-vas-a-dominar), tal como están allá. Ninguna página las usa |
| De apoyo | Las que usan las demás. Están ocultas |

**En qué se distinguen de las de aprender**

- **Solo cuentan los contratos firmados,** y siguen el filtro de prestación de servicios.
- **`Valor` va en pesos de diciembre de 2025 y no suma los valores extremos.** Unos pocos son tan grandes que serían la mayor parte del total. Cuántos quedan por fuera se dice al lado.
- **Un porcentaje de menos de 30 contratos o procesos queda vacío,** y la frase dice cuántos son. La única excepción es `% del valor del proveedor`, que reparte el total de uno solo.
- **Los números dentro de un texto usan `[Cultura]`,** la de quien mira: así la frase y la tarjeta los escriben igual.

### Comprobar que dan lo mismo por otro camino

`radar.tablero` calcula cada cifra y cada frase aparte, en SQL y Python (`make cifras-tablero`). La consulta `cifras` le pide las mismas a Power BI: está en la **Vista de consultas DAX**, y se corre con F5.

En las ramas de la F9, GitHub lo hace solo: abre el tablero con los datos inventados, corre esa consulta y compara los dos resultados ([`power_bi.yml`](../.github/workflows/power_bi.yml)). Si no dan lo mismo, dice qué medida y en cuántas filas. El 2-ene-2027 coincidieron las 15.900 cifras y frases.
