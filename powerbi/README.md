# Power BI · leer los Parquet del proyecto

Esta guía explica cómo leer en Power BI Desktop, en un PC con Windows, los Parquet que publica el proyecto: primero desde un archivo local y después desde la URL de un GitHub Release. La F2 probó las dos formas con el mart mensual ([ADR-004](../docs/decisiones/ADR-004-parquet-en-releases-para-power-bi.md)). La sección 5 explica cómo armar el modelo en estrella de la F5, y la 6, cómo leer los indicadores de la F7. El tablero completo, como proyecto PBIP, llega en la F9.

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

`Base` son los contratos, o procesos, de las filas que sí entran: con menos de 30 queda en blanco, como en la tabla. También queda en blanco en I05 e I06, que no se pueden juntar, y en I01, que no es una división: para I01 basta con sumar `numerador`. En I10 no cuenta los años sin restricción ni el que no ha terminado: esas filas no traen totales.

### Comprobar que quedó bien

Con la foto del 22 de diciembre de 2026, `COUNTROWS(ind_entidad_anual)` da 41.861 y `COUNTROWS(ind_proceso)`, 9.563. Con la medida `pct_un_oferente` y el ámbito «Todos», `Indicador en conjunto` da 33,7 %.
