# Power BI · prueba del corte vertical (F2)

Esta guía prueba lo más riesgoso de la cadena: que Power BI Desktop, en un PC con Windows, lea el Parquet que produce `make pipeline`, primero desde un archivo local y después desde la URL de un GitHub Release. El tablero completo, como proyecto PBIP, llega en la F9.

El archivo es `mart_contratos_mensual.parquet`, el del pre-release `v0.1.0-rc.1`: los contratos del Atlántico firmados en 2025, agregados por mes de firma, departamento y modalidad. Son unas 120 filas sin datos personales. Desde la F3, `make pipeline` produce ese mismo archivo con todos los años. Las cifras están sin depurar: pesos corrientes, con valores cero y extremos incluidos.

> En Windows no se hace ningún commit. Al Mac vuelven solo la captura y lo que observes.

## 1. Instalar Power BI Desktop

Instálalo desde Microsoft Store (busca «Power BI Desktop») o desde la página de descargas de Microsoft. Es gratis y no hace falta iniciar sesión: si al abrirlo pide una cuenta, cierra ese cuadro.

## 2. Leer el Parquet en local

1. Descarga el archivo del pre-release con el navegador: <https://github.com/francode8/radar-contratacion/releases/download/v0.1.0-rc.1/mart_contratos_mensual.parquet>.
2. En Power BI: **Obtener datos → Más… →** busca **Parquet → Conectar**.
3. En **URL**, pega la ruta completa del archivo descargado. Por ejemplo: `C:\Users\<tu usuario>\Downloads\mart_contratos_mensual.parquet`.
   Si el cuadro no acepta la ruta, usa **Obtener datos → Consulta en blanco → Editor avanzado** con `Parquet.Document(File.Contents("C:\Users\<tu usuario>\Downloads\mart_contratos_mensual.parquet"))`.
4. Elige **Transformar datos** para abrir Power Query y mira el tipo de cada columna (el ícono a la izquierda del nombre). Anota los de `mes`, `contratos` y `valor_contratos`.
5. **Cerrar y aplicar.**

## 3. Leer el Parquet desde el release

1. En el mismo archivo de Power BI: **Obtener datos → Consulta en blanco**, y en Power Query, **Editor avanzado**.
2. Reemplaza todo con esta consulta:

   ```m
   let
       Etiqueta = "v0.1.0-rc.1",  // "latest" lee el último release publicado
       Ruta =
           if Etiqueta = "latest"
           then "francode8/radar-contratacion/releases/latest/download/mart_contratos_mensual.parquet"
           else "francode8/radar-contratacion/releases/download/" & Etiqueta & "/mart_contratos_mensual.parquet",
       Origen = Parquet.Document(Binary.Buffer(Web.Contents("https://github.com", [RelativePath = Ruta])))
   in
       Origen
   ```

3. Si pregunta cómo conectarse a `https://github.com/`, elige **Anónimo**: el release es público.
4. Revisa los tipos como en el paso anterior y cambia el nombre de la consulta a `mart_contratos_mensual (release)`. Luego **Cerrar y aplicar.**

**Qué trae cada release.** La v0.1.0 trae el Atlántico de 2025: 119 filas y 31.793 contratos. Desde la v0.2.0 el archivo trae todos los años, de noviembre de 2016 a diciembre de 2026: 904 filas y 191.548 contratos. Con `"latest"`, el informe pasa solo de la una a la otra. Entonces cambian el total de la tarjeta y el título del visual, que hablan de 2025.

**Por qué lleva `Binary.Buffer`.** Según la [documentación del conector Parquet](https://learn.microsoft.com/en-us/power-query/connectors/parquet), `Parquet.Document` solo lee directamente archivos locales, de Azure Blob Storage y de ADLS Gen2. Un archivo pequeño de otra fuente, como GitHub, se lee si antes se carga completo en memoria con `Binary.Buffer`. Sin eso aparece el error *«Parquet.Document cannot be used with streamed binary values»*.

**Por qué `RelativePath`.** Con la URL partida en una base fija (`https://github.com`) y una ruta relativa, el servicio de Power BI puede validar el origen y programar el refresco en la nube. Este proyecto no lo usa todavía: el servicio pide una cuenta de trabajo o de estudio.

**`Etiqueta`.** `"v0.1.0-rc.1"` lee siempre el mismo archivo. `"latest"` lee el del último release publicado. GitHub no cuenta los pre-releases como «latest», así que `"latest"` solo funciona desde que exista la v0.1.0.

## 4. El visual

Usa la consulta del release:

1. Un **gráfico de columnas agrupadas** con `mes` en el eje X y `contratos` como valor (suma). Si Power BI convierte `mes` en una jerarquía (Año, Trimestre, Mes…), abre la flecha del campo en el eje y elige `mes` en lugar de **Jerarquía de fechas**: así queda una columna por mes.
2. Una **tarjeta** con la suma de `contratos`. Debe dar el total que dicen las notas del pre-release: las filas que concilió el extractor con la API.
3. Título: **Contratos firmados por mes · Atlántico 2025**.
4. Un cuadro de texto con la fuente: **Fuente: SECOP II (datos.gov.co), CC BY-SA 4.0**.

## 5. La captura

1. Toma solo el lienzo del informe con **Win + Shift + S**, en modo rectángulo. Que no salgan la barra de título, tu cuenta, rutas de archivos ni tu usuario de Windows.
2. Guárdala como `captura_visual_f2.png` y pásala al Mac.
3. El archivo `.pbix` puedes guardarlo donde quieras, pero fuera del repositorio. Git lo ignora y no se publica.

## 6. Qué contarme

- Si las dos cargas funcionaron y, si alguna falló, el error exacto.
- La versión de Power BI Desktop (**Ayuda → Acerca de**).
- El total de la tarjeta.
- Los tipos que Power BI asignó a `mes`, `contratos` y `valor_contratos`.
- Dónde dejaste la captura en el Mac.
- Con tus palabras: el flujo completo en un minuto, y por qué un corte vertical antes de profundizar.
