# data/

En `data/` solo se versiona este README. El hook `sin-archivos-de-datos` bloquea cualquier otro archivo de la carpeta, incluso si se añade con `git add -f`.

| Carpeta | Qué contiene | Quién la escribe |
|---|---|---|
| `raw/` | La foto de las cinco fuentes, en Parquet de solo texto: una carpeta por tabla y fecha de extracción (`raw/contratos/fecha_extraccion=AAAA-MM-DD/`), con `<tabla>.parquet` y su `_manifiesto.json` | `make extract` |
| `warehouse/` | Base analítica `radar.duckdb`: tablas limpias, estrella, marts y `dq_resultados`. Trae nombres y documentos | dbt (`make build`) |
| `export/` | Los Parquet que se publican para Power BI: el mart mensual, las tablas de la estrella, las de indicadores, las de alertas y la de calidad, que solo trae conteos | `make export` |
| `validacion/` | La hoja para comprobar alertas a mano en SECOP II, y su clave. Trae contratos de personas, así que tampoco se publica: de ahí solo salen conteos | `make validacion` |
| `tablero/` | Lo que el tablero tiene que mostrar, calculado aparte para compararlo con Power BI. Nombra entidades y empresas, así que no se publica | `make cifras-tablero` |
| `docs/` | La documentación de dbt en una sola página: qué trae cada modelo, su SQL y de dónde sale. No trae datos | `make docs` |
| `prueba/` | Lo mismo que `raw/`, `warehouse/` y `export/`, para las corridas de un solo año | `make pipeline ANIO=2025` |
| `ci/` | Una muestra inventada, su base y la página de dbt que sale de ella: es la que se publica en GitHub Pages. En `ci/tablero/` está la del tablero, que es más grande | `make build-sintetico`, `make docs-sintetico` y `make datos-tablero` |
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

El contenido de `raw/`, `warehouse/` y `prueba/` nunca se publica: los tres traen el nombre y el documento de los proveedores, y muchos son personas. En GitHub Releases se publica únicamente lo que deja `make export` en `export/`, cada lunes ([guía de operación](../docs/operacion.md)): allí las personas llevan un seudónimo ([ADR-005](../docs/decisiones/ADR-005-seudonimos-para-las-personas.md)), y una guarda busca sus nombres y documentos en cada celda antes de escribir el archivo final.

Cada publicación conserva la licencia CC BY-SA 4.0 y atribuye los datos de SECOP II a la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co.
