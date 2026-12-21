# data/

En `data/` solo se versiona este README. El hook `sin-archivos-de-datos` bloquea cualquier otro archivo de la carpeta, incluso si se añade con `git add -f`.

| Carpeta | Qué contiene | Quién la escribe |
|---|---|---|
| `raw/` | Descargas de la API en Parquet, inmutables, particionadas por fecha de extracción, con su `_manifiesto.json` | Extractor (F3) |
| `warehouse/` | Base analítica `radar.duckdb` | dbt (F4–F8) |
| `export/` | Parquet de los marts para Power BI y resultados de calidad | Exportador (F6) |

El contenido de `raw/` y `warehouse/` nunca se publica. En GitHub Releases se publican únicamente los marts y los resultados de calidad de `export/` que sean aptos para difusión.

Cada publicación conserva la licencia CC BY-SA 4.0 y atribuye los datos de SECOP II a la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co.
