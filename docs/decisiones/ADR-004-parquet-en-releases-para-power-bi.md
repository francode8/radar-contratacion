# ADR-004: Parquet en GitHub Releases como fuente de Power BI

- **Estado:** Aceptada
- **Fecha:** 2026-12-21
- **Fase:** F2

## Contexto

- **Dónde corre cada parte.** Power BI Desktop solo existe para Windows y corre en un PC con Windows aparte. Los datos se generan en el Mac con `make pipeline` y, desde la F6, en GitHub Actions cada semana.
- **Refresco.** El tablero debe poder refrescarse sin un gateway ni un equipo encendido.
- **Qué se puede publicar.** Solo los marts aptos para difusión, sin datos personales. `raw/` y `warehouse/` nunca salen del equipo ([`data/README.md`](../../data/README.md)).
- **Tamaño.** El primer mart, `mart_contratos_mensual`, pesa 3,4 KB: 119 filas con los 31.793 contratos del Atlántico de 2025. Los marts de las fases siguientes serán más grandes, pero agregados o podados.
- **El conector.** Según la [documentación del conector Parquet de Microsoft](https://learn.microsoft.com/en-us/power-query/connectors/parquet), consultada el 21-dic-2026:
  - Power Query solo lee Parquet directamente de archivos locales, de Azure Blob Storage y de ADLS Gen2;
  - un archivo pequeño de otra fuente se lee si antes se carga en memoria con `Binary.Buffer`;
  - sin eso aparece el error «Parquet.Document cannot be used with streamed binary values».

## Opciones consideradas

1. **A. Parquet de los marts en GitHub Releases.**
   - A favor: la URL es pública y estable, y no necesita gateway. El Parquet trae tipos y va comprimido. Cada release fija una versión de los datos junto a la del código.
   - En contra: hace falta `Binary.Buffer`, que carga el archivo entero en memoria. Lo publicado es público, así que solo puede salir lo que pase el contrato de exportación.
2. **B. ODBC al archivo DuckDB.**
   - A favor: sin pasos intermedios.
   - En contra: exige el driver ODBC de DuckDB en Windows y una copia de la base, que trae también el staging. Fuera de lo local, el refresco necesita un gateway.
3. **C. MotherDuck (DuckDB en la nube).**
   - A favor: consultas en vivo.
   - En contra: otra cuenta, otro servicio y otras credenciales en Power BI.
4. **D. CSV en GitHub Releases.**
   - A favor: Power Query lo lee de la web sin `Binary.Buffer`.
   - En contra: pierde los tipos. Fechas y decimales se vuelven a tipar en Power Query, con riesgo de confundir el separador decimal según la configuración regional. Además pesa más.
5. **E. El Parquet dentro del repositorio.**
   - En contra: lo prohíbe `data/README.md` y lo bloquea el hook `sin-archivos-de-datos`. Mezcla datos con la historia del código y la infla con cada actualización.

## Decisión

**A.** Los marts publicables se exportan a Parquet con `make export` y se suben como archivos de un GitHub Release. Power Query los lee con:

```m
Parquet.Document(Binary.Buffer(Web.Contents("https://github.com", [RelativePath = Ruta])))
```

La guía paso a paso está en [`powerbi/README.md`](../../powerbi/README.md).

## Consecuencias

- **Dos URL.**
  - `releases/download/<etiqueta>/<archivo>` lee siempre la misma versión de los datos.
  - `releases/latest/download/<archivo>` sigue al último release publicado. Según la API de GitHub, *latest* es el release más reciente que no es pre-release ni borrador, así que un pre-release de prueba no cambia lo que lee el tablero.
- **Memoria.** `Binary.Buffer` carga el archivo completo. A esta escala, de KB a pocos MB, no pesa.
- **Tipos.** El Parquet declara el tipo de cada columna. Power BI leyó `DATE` como fecha, `BIGINT` como número entero y `DECIMAL(18,2)` como número decimal.
- **Límites de GitHub.** Según su documentación, consultada el 21-dic-2026:
  - cada archivo de un release debe pesar menos de 2 GiB;
  - no hay límite de tamaño total ni de ancho de banda;
  - un release admite hasta 1000 archivos.
- **Qué sale.** Solo lo que pasa el contrato de exportación (`radar.export.parquet`): las columnas y los tipos declarados, ni una más. Cada archivo lleva en sus metadatos la fuente, la licencia CC BY-SA 4.0 y la atribución, que se repiten en las notas del release.
- **Deuda.** El refresco programado en el servicio de Power BI no se prueba: pide una cuenta de trabajo o de estudio. La URL ya se arma con `RelativePath` para cuando exista.

## Cuándo se reconsideraría

- Si un mart pasara de unas decenas de MB, por `Binary.Buffer`.
- Si el tablero necesitara datos que no pueden ser públicos.
- Si Power Query llegara a leer Parquet de la web sin `Binary.Buffer`, la decisión se mantiene y solo se simplifica la consulta.

## Evidencia

Prueba en Power BI Desktop, en un PC con Windows, con el Parquet del pre-release `v0.1.0-rc.1`. La v0.1.0 publica ese mismo archivo (SHA-256 `70a8d32b20adf1c20f31a1210f38743ceb3153ec839d29c0454662b4ca1bc915`).

- **Cargas:** funcionaron las dos, la del archivo local y la directa desde GitHub. Cada una trajo 119 filas y 6 columnas.
- **Tipos:** `mes` como fecha, `contratos` como número entero y `valor_contratos` como número decimal.
- **Visual:** un gráfico de contratos por mes, con una barra para cada mes de 2025.
- **Lo que no quedó registrado:** no hay captura del visual, y no se anotaron la versión de Power BI Desktop ni el total de la tarjeta.
