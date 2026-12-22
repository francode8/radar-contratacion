# data/

En `data/` solo se versiona este README. El hook `sin-archivos-de-datos` bloquea cualquier otro archivo de la carpeta, incluso si se añade con `git add -f`.

| Carpeta | Qué contiene | Quién la escribe |
|---|---|---|
| `raw/` | Descargas de la API en Parquet de solo texto, una partición por fecha de extracción (`raw/contratos/fecha_extraccion=AAAA-MM-DD/`). Repetir el mismo día reescribe solo ese archivo. Desde la F3, con su `_manifiesto.json` | Extractor de contratos (`make extract`, F2); la F3 lo amplía a las cinco fuentes |
| `warehouse/` | Base analítica `radar.duckdb` | dbt (`make build`, desde la F2) |
| `export/` | Parquet de los marts publicables para Power BI y, desde la F6, resultados de calidad | Exportador (`make export`, desde la F2) |
| `exploracion/` | La muestra de la F1 (`muestra.duckdb`) y los resultados del perfilamiento | `make muestra` y `make perfil` (F1) |

El contenido de `raw/` y `warehouse/` nunca se publica. En GitHub Releases se publican únicamente los marts y los resultados de calidad de `export/` que sean aptos para difusión.

Cada publicación conserva la licencia CC BY-SA 4.0 y atribuye los datos de SECOP II a la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co.
