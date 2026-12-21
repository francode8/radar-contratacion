# data/

Esta carpeta está fuera de Git (ver `.gitignore`). Los datos se regeneran con el pipeline y se publican en GitHub Releases.

| Carpeta | Qué contiene | Quién la escribe |
|---|---|---|
| `raw/` | Descargas de la API en Parquet, inmutables, particionadas por fecha de extracción, con su `_manifiesto.json` | Extractor (F3) |
| `warehouse/` | Base analítica `radar.duckdb` | dbt (F4–F8) |
| `export/` | Parquet de los marts para Power BI y resultados de calidad | Exportador (F6) |

Fuente: Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co. Licencia CC BY-SA 4.0.
