# data/

En `data/` solo se versiona este README. El hook `sin-archivos-de-datos` bloquea cualquier otro archivo de la carpeta, incluso si se añade con `git add -f`.

| Carpeta | Qué contiene | Quién la escribe |
|---|---|---|
| `raw/` | La foto de las cinco fuentes, en Parquet de solo texto: una carpeta por tabla y fecha de extracción (`raw/contratos/fecha_extraccion=AAAA-MM-DD/`), con `<tabla>.parquet` y su `_manifiesto.json` | `make extract` |
| `warehouse/` | Base analítica `radar.duckdb`: tablas limpias, marts y `dq_resultados` | dbt (`make build`) |
| `export/` | Parquet de los marts publicables para Power BI y, desde la F6, resultados de calidad | `make export` |
| `docs/` | La documentación de dbt en una sola página: qué trae cada modelo, su SQL y de dónde sale. No trae datos | `make docs` |
| `prueba/` | Lo mismo que `raw/`, `warehouse/` y `export/`, para las corridas de un solo año | `make pipeline ANIO=2025` |
| `ci/` | Una muestra inventada y su base, para correr dbt sin la foto real, como en el CI | `make build-sintetico` |
| `exploracion/` | La muestra de la F1 (`muestra.duckdb`) y los resultados del perfilamiento | `make muestra` y `make perfil` |

## La foto y su manifiesto

- **Una foto por día.** Repetir `make extract` el mismo día reemplaza la de ese día, y cada día nuevo deja la suya. dbt lee la más reciente.
- **El manifiesto** tiene tres bloques que conviene mirar:
  - `resultado`: filas, columnas, tamaño y SHA-256 del Parquet. Con los mismos datos en la fuente, sale igual en cada corrida;
  - `fuente`: la fecha de los datos que respondió la API;
  - `corrida`: segundos, consultas, reintentos y versión del código.
- **Cuánto pesa.** Cada foto completa del Atlántico ocupa unos 42 MB. Ninguna se borra sola. Para quitar una fecha: `rm -r data/raw/*/fecha_extraccion=AAAA-MM-DD`.
- **Si queda una carpeta `raw/.temporal-…`**, es de una extracción que se cortó a la fuerza, por ejemplo con un apagón. Se puede borrar si no hay otra corriendo.
- **Si queda una `raw/.anterior-…`**, falló una publicación y no se pudo devolver del todo la foto de ese día. Vuelve a correr `make extract` y después bórrala.

## Qué se publica

El contenido de `raw/`, `warehouse/` y `prueba/` nunca se publica: `raw/` trae el nombre y el documento de los proveedores, y muchos son personas. En GitHub Releases se publican únicamente los marts y los resultados de calidad de `export/` que sean aptos para difusión.

Cada publicación conserva la licencia CC BY-SA 4.0 y atribuye los datos de SECOP II a la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co.
