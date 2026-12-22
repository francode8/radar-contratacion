# F2 · Corte vertical — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** demostrar que toda la cadena funciona con lo mínimo, antes de invertir en cada capa. Los contratos del Atlántico de 2025 pasan a un Parquet crudo; dbt los lleva a `mart_contratos_mensual`; el mart se exporta a Parquet, viaja en un GitHub Release y Power BI lo lee. Todo corre con `make pipeline` y la fase cierra con el release v0.1.0.

**Arquitectura:** `make pipeline` corre tres pasos en orden y se detiene en el primero que falle.
1. `radar.extract.contratos` baja los contratos con la lista blanca, los concilia con el `count(*)` de la API y los guarda como Parquet de solo texto en `data/raw/contratos/fecha_extraccion=AAAA-MM-DD/contratos_AAAA.parquet`.
2. `dbt build` (proyecto en `transform/`) lee la partición más reciente como *source*, asigna los tipos en `stg_secop__contratos`, agrega en `mart_contratos_mensual` y corre las pruebas.
3. `radar.export.parquet` exporta el mart a `data/export/`, solo si cumple el contrato de exportación (columnas y tipos exactos), con la licencia en los metadatos.

Power BI, en un PC con Windows, lee ese Parquet en local y desde la URL del release.

**Stack:** Python 3.13 · duckdb 2.0.1 · httpx 0.29 · dbt-core 1.12.8 · dbt-duckdb 1.12.0 · sqlfluff 4.6.1 (pre-commit) · pytest con `httpx.MockTransport` y `dbtRunner` (sin internet) · GitHub CLI · Power BI Desktop en Windows.

**Spec:** [plan de trabajo §5 F2](../plan_de_trabajo.md#f2--corte-vertical-semana-2--v010) y [diseño técnico](../diseno_tecnico.md) (§4.3 y §4.4 Power BI, §5 arquitectura y estructura, §6 reglas del extractor, §7 capas y grano, §10 calidad, §11 privacidad, §13 Power Query), con el [ADR-002](../decisiones/ADR-002-dbt.md).

## Hechos medidos al planear (21-dic-2026)

- **dbt.** dbt-core 1.12.8 y dbt-duckdb 1.12.0 resuelven con duckdb 2.0.1 y Python 3.13 (`uv add` en una copia del repo: 54 paquetes nuevos, `uv.lock` de 244 KB). dbt avisa que hay una v2. Según su guía, es un motor reescrito en Rust, se instala con el paquete `dbt` y soporta DuckDB «CLI only»; la v1.x sigue «fully supported», sin fecha de fin.
- **Source externa.** Con dbt-duckdb, `meta.external_location` acepta `env_var()` y `read_parquet(..., hive_partitioning = true)`. Llamado desde la raíz con `--project-dir transform`, dbt deja `target/` y `logs/` dentro de `transform/`, que ya están ignorados. Un `dbt build` de dos modelos tarda unos 3,5 s, y `dbtRunner` corre dos veces seguidas en el mismo proceso.
- **Lo que dbt no hace solo.** dbt-duckdb no crea la carpeta de la base: sin `data/warehouse/` falla con «Cannot open file … No such file or directory». Sin archivos en raw falla con «No files found that match the pattern».
- **Parquet de DuckDB 2.0.1.** Escribe formato 1 con Snappy. `DATE` sale como INT32 con tipo lógico DATE; el texto, como UTF8; `BIGINT`, como INT64; `DECIMAL(18,2)`, como INT64 con tipo lógico decimal. `KV_METADATA` guarda pares clave–valor que se leen con `parquet_kv_metadata()`.
- **Power BI.** Según la documentación del conector Parquet (Microsoft, actualizada el 2-dic-2026):
  - solo lee archivos locales, de Azure Blob Storage y de ADLS Gen2;
  - un archivo pequeño de otra fuente se puede leer con `Binary.Buffer`;
  - sin eso aparece «Parquet.Document cannot be used with streamed binary values».

  La M del diseño técnico §13 no usa `Binary.Buffer`: es justo el riesgo que esta fase prueba.
- **Descarga.** En la F1, los contratos del Atlántico de 2025 costaron 2 peticiones, 31.793 filas y 17 s, sin token. No hay `.env`, así que se trabaja sin token.
- **sqlfluff 4.6.1** lee los modelos de dbt con el dialecto `duckdb` y plantillas `jinja` con `apply_dbt_builtins`.
- **GitHub.** El repo es público y no tiene releases ni etiquetas. Ya existe el milestone «F2 · Corte vertical».

## Decisiones de este plan (para tu revisión)

1. **Power BI corre en tu PC con Windows.** El Parquet le llega desde el pre-release. Desde Windows no se hace ningún commit, para no mezclar otra identidad de git; al Mac vuelven la captura y lo que observes.
2. **dbt Core 1.12, no dbt v2.** El ADR-002 eligió dbt-core y dbt-duckdb 1.12, y la v1.x sigue con soporte completo. Pasar a v2 sería un ADR nuevo.
3. **Un año, 2025, con el alcance de `alcance.yml` (Atlántico).** Es la población de la muestra de la F1, así que el total se puede cotejar (31.793 en la F1). `make pipeline ANIO=2024` cambia el año.
4. **Raw de solo texto, con la lista blanca completa.**
   - Va particionado por fecha de extracción, en hora de Colombia: `data/raw/contratos/fecha_extraccion=AAAA-MM-DD/contratos_AAAA.parquet`.
   - Los tipos se asignan en dbt, como en la F1 se asignaban en SQL.
   - Repetir el mismo día reescribe solo ese archivo, y el staging lee solo la partición más reciente.
5. **El mart: una fila por mes de firma × departamento × modalidad.** Trae `contratos`, `valor_contratos` (pesos corrientes, sin depurar) y `fecha_extraccion`. No trae entidades ni proveedores: no tiene datos personales y basta para probar la cadena. Los valores ≤ 0 y los extremos se tratan en la F4.
6. **La exportación va en Python, después de `dbt build`.**
   - No se usa la materialización `external` de dbt-duckdb, porque escribe el archivo antes de correr las pruebas. Así, si una prueba falla, no se exporta nada: la puerta de calidad de la F6 existe desde ya.
   - El exportador tiene un **contrato de exportación**: la tabla, sus columnas y sus tipos exactos. Una columna de más, como un documento, hace fallar la exportación.
7. **Pruebas de dbt que detienen el pipeline:** `unique` y `not_null` en el staging, `not_null` en el mart y dos pruebas singulares: el grano único y la conciliación del mart con el staging (contratos y valor).
8. **sqlfluff para `transform/`**, como anunció el plan de la F1. Los modelos van en minúsculas, la convención de dbt.
9. **Un refactor previo.** La carga de CSV a DuckDB con conciliación sale de `radar.exploracion.muestra` a `radar.extract.carga`, y la comparten la muestra y el extractor. No cambia ningún comportamiento.
10. **El release va en dos pasos:** primero un pre-release temporal, `v0.1.0-rc.1`, para probar Power BI; con tu captura, el release `v0.1.0`. El paquete pasa a la versión 0.1.0.
11. **El ADR-004** entra como *Propuesta* y pasa a *Aceptada* con la evidencia de la prueba, en el mismo PR.
12. **Ejecución:** la hago yo en esta sesión, con TDD. Codex revisa toda la rama antes de publicar.

## Qué se publica y qué se descarga (lo autorizas al aprobar)

**Se publica:**

1. **La rama `feat/f2-corte-vertical` y su PR hacia `main`**, en el milestone F2, con la plantilla y la evidencia. Al final se fusiona con *squash* y con el correo noreply, y GitHub borra la rama.
2. **Un pre-release temporal, `v0.1.0-rc.1`**, público, con un solo archivo: `mart_contratos_mensual.parquet`.
   - Son unas 150 filas de agregados (mes × departamento × modalidad), sin datos personales; pesa unos pocos KB.
   - Se borra, con su etiqueta, al publicar la v0.1.0.
3. **El release `v0.1.0`**, marcado *latest*, sobre el commit de la fusión, con dos archivos:
   - `mart_contratos_mensual.parquet`: el mismo del pre-release, el que muestra tu captura;
   - `captura_visual_f2.png`: tu captura del visual, revisada antes de subirla. No debe mostrar tu nombre, tu correo, rutas de archivos ni tu usuario de Windows, y el PNG no debe traer metadatos de texto.

   Sus notas son las del bloque de la Task 10.

**No se publica:** `data/raw/`, `data/warehouse/`, el `.pbix`, `.env` ni la captura fuera del release.

**Se descarga:**

1. **De PyPI:** dbt-core 1.12.8, dbt-duckdb 1.12.0 y sus dependencias, fijadas en `uv.lock`. pre-commit baja sqlfluff 4.6.1 de GitHub.
2. **De la API de datos.gov.co, sin token:** los contratos del Atlántico firmados en 2025, con la lista blanca de 42 columnas.
   - Cada `make pipeline` hace un conteo y una o dos páginas: unas 31.800 filas en unos 20 s.
   - Corre unas cinco veces: en desarrollo, en dos clones limpios y en la verificación final.
   - Lo bajado queda en `data/raw/`, que no se versiona, y en los clones del scratchpad, que se borran al terminar.
3. **En tu PC:** Power BI Desktop (Microsoft, gratis) y el Parquet del pre-release.

## Restricciones globales

- Rama `feat/f2-corte-vertical`, que nace de `main`; nunca se commitea en `main`. Commits pequeños con Conventional Commits en español y el trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- `make check` en verde antes de cada commit. Las pruebas no tocan internet: usan `ApiFalsa` con `httpx.MockTransport`, DuckDB en `tmp_path` y dbt con `RADAR_RAW` y `RADAR_WAREHOUSE` en `tmp_path`, nunca sobre `data/`.
- Ningún dato se versiona: `data/` está ignorado y el hook `sin-archivos-de-datos` lo bloquea.
- Toda petición lleva `$select` con la lista blanca de `config/alcance.yml`. Las columnas sensibles del diseño técnico §11 nunca se piden.
- **Token:** se lee de `SOCRATA_APP_TOKEN` y viaja solo en el encabezado `X-App-Token`. Nunca aparece en una URL, un log, un error, un Parquet ni un archivo. Sin token todo funciona y lo avisa.
- Solo se publica lo que pasa el contrato de exportación: agregados sin datos personales. La licencia CC BY-SA 4.0 y la atribución a Colombia Compra Eficiente van en los metadatos del Parquet y en las notas del release.
- Lenguaje: «alertas para revisión», nunca corrupción. Las cifras del mart son agregados sin depurar y se presentan así.
- SQL de `transform/`: minúsculas, dialecto `duckdb` y sqlfluff en verde.
- Las funciones de Python que reciben rutas se prueban con una ruta con espacios y tildes, aunque la carpeta del proyecto no tenga espacios ni tildes.
- Fusión: `gh pr merge <n> --squash --author-email 354748412+francode8@users.noreply.github.com --match-head-commit <sha>`, y luego se verifica el autor.

## Foco de revisión

1. **Una extracción anterior se suma a la nueva.** En `data/raw/contratos/` quedan particiones de otros días, incluso con otras columnas. El mart debe usar solo la más reciente → Task 3 `test_el_mart_usa_solo_la_ultima_extraccion`.
2. **Una columna no declarada llega al Parquet publicado**, por ejemplo si alguien agrega `documento_proveedor` al mart. La exportación debe fallar sin escribir nada → Task 4 `test_columna_no_declarada_no_se_exporta`.
3. **Una descarga cortada o un conteo que no cuadra deja un Parquet que parece completo.** No debe quedar archivo, y el de antes debe seguir intacto → Task 2 `test_si_el_conteo_no_cuadra_no_queda_parquet`.
4. **Un año mal escrito** (`make pipeline ANIO=2205`) debe fallar antes de pedir nada → Task 2 `test_main_rechaza_un_anio_fuera_del_alcance`.
5. **Una firma del 31 de diciembre a las 23:59:59.900** no debe caer en enero ni perderse → Task 3 `test_el_mart_agrega_por_mes_de_firma`.

---

### Task 1: Carga compartida de CSV a DuckDB

Es un refactor sin cambios de comportamiento: lo protegen las 312 pruebas actuales.

**Archivos:**
- Crear: `src/radar/extract/carga.py`
- Modificar: `src/radar/exploracion/muestra.py`
- Prueba: `tests/test_muestra.py` (una prueba nueva)

**Interfaces:**
- Produce, en `radar.extract.carga`, código movido desde `muestra.py` con el mismo comportamiento y los mismos mensajes:
  - `class ErrorDeCarga(RuntimeError)`;
  - `@dataclass(frozen=True) class ResumenTabla: tabla: str; dataset_id: str; peticiones: int; filas: int; segundos: float`;
  - `@dataclass(frozen=True) class Lote: numero: int; columna: str; claves: frozenset[str]` (antes `_Lote`);
  - `crear_tabla(con: duckdb.DuckDBPyConnection, dataset: Dataset) -> None`: crea `<clave>_raw`, toda `VARCHAR`;
  - `cargar_paginas(con, dataset: Dataset, paginas: Iterable[str], temporal: Path, lote: Lote | None = None) -> int` (antes `_cargar`). `_cargar_pagina`, `_insertar` y `_validar_encabezado` siguen privadas;
  - `descargar_contratos(con, cliente: ClienteSocrata, alcance: Alcance, anio: int, temporal: Path) -> ResumenTabla` (antes `_contratos`): crea y llena `contratos_raw` y concilia las filas, los IDs distintos y no vacíos y el `count(*)`;
  - `segundos_desde(inicio: float) -> float` (antes `_desde`).
- En `muestra.py`, `ErrorDeMuestra = ErrorDeCarga`: es un alias, para que la muestra y la extracción compartan el error. `ResumenTabla` se importa de `carga`.

- [ ] **Paso 1: commitear el plan.** En la rama `feat/f2-corte-vertical`, commit `docs(f2): plan de implementación de la F2` (este archivo).
- [ ] **Paso 2: escribir la prueba que falla.** En `tests/test_muestra.py`, `test_la_muestra_y_la_extraccion_comparten_el_error`: `assert ErrorDeMuestra is ErrorDeCarga`.
- [ ] **Paso 3: verificar que falla.** `uv run pytest tests/test_muestra.py -v` → error de importación, porque `radar.extract.carga` no existe.
- [ ] **Paso 4: mover el código** a `carga.py` y hacer que `muestra.py` lo importe.
- [ ] **Paso 5: verificar.** `make check` → en verde, con las pruebas de antes y la nueva.
- [ ] **Paso 6:** commit `refactor(extract): carga de CSV a DuckDB compartida en radar.extract.carga`.

### Task 2: Extractor mínimo de contratos a Parquet

**Archivos:**
- Crear: `src/radar/extract/contratos.py`
- Prueba: `tests/test_extract_contratos.py`

**Interfaces:**
- Consume: `cargar_alcance`, `Alcance`, `ClienteSocrata`, `ErrorDeSocrata` y, de la Task 1, `descargar_contratos`, `ErrorDeCarga` y `ResumenTabla`.
- Produce:
  - `RUTA_RAW: Path` → `<repo>/data/raw`;
  - `COLUMNAS_NECESARIAS = ("id_contrato", "fecha_de_firma", "departamento", "modalidad_de_contratacion", "valor_del_contrato")`: las que usa el mart, además del filtro de departamento;
  - `hoy_en_colombia(ahora: datetime | None = None) -> date`: la fecha en UTC−5 fijo, porque Colombia no tiene horario de verano. Sin `ahora`, usa la hora actual en UTC;
  - `archivo_raw(raw: Path, fecha_extraccion: date, anio: int) -> Path` → `raw/contratos/fecha_extraccion=AAAA-MM-DD/contratos_AAAA.parquet`;
  - `@dataclass(frozen=True) class Extraccion: archivo: Path; resumen: ResumenTabla`;
  - `extraer_contratos(cliente: ClienteSocrata, alcance: Alcance, raw: Path, *, anio: int, fecha_extraccion: date) -> Extraccion`;
  - `main(argv: Sequence[str] | None = None) -> int`, con `--anio` (por defecto 2025) y `--raw` (por defecto `RUTA_RAW`).

**Cómo escribe y qué valida:**
- Antes de cualquier petición exige en la lista blanca `COLUMNAS_NECESARIAS` y el filtro de departamento.
- Carga con `descargar_contratos` en una DuckDB en memoria. Copia `contratos_raw` a `<archivo>.parcial` con `COPY … (FORMAT parquet)` y al final lo renombra.
- Los CSV temporales van en `raw/.temporal-*`, que se borra solo.
- Si algo falla, borra el `.parcial`, y el archivo anterior de esa partición queda intacto.
- `main`:
  - exige `alcance.anio_desde ≤ anio ≤` el año actual antes de crear el cliente;
  - avisa por `stderr` si no hay token;
  - si recibe `ErrorDeSocrata` o `ErrorDeCarga`, escribe `Error: …` y devuelve 1;
  - si termina bien, escribe las filas, las peticiones, los segundos y la ruta del Parquet.

- [ ] **Paso 1: escribir las pruebas que fallan**, con `crear_api` y `FILAS_SINTETICAS` de `tests/conftest.py`:
  - `test_escribe_el_parquet_en_su_particion`: el archivo es `raw/contratos/fecha_extraccion=2026-12-21/contratos_2025.parquet`; el `DESCRIBE` de su `read_parquet` da exactamente la lista blanca, en orden y toda `VARCHAR`; trae 3 filas;
  - `test_toda_peticion_lleva_select_de_la_lista_blanca`;
  - `test_filtra_por_departamento_y_anio`: el `$where` es `todas(en_lista("departamento", ["Atlántico"]), en_anio("fecha_de_firma", 2025))`;
  - `test_si_el_conteo_no_cuadra_no_queda_parquet`: con `conteos={"jbjy-vk9h": 99}` y un archivo previo en la partición, lanza `ErrorDeCarga`. El archivo previo conserva su contenido y no quedan `.parcial` ni `.temporal-*`;
  - `test_si_falla_la_api_no_queda_parquet`: con `fallar_en="jbjy-vk9h"` lanza `ErrorDeSocrata` y no deja archivos;
  - `test_repetir_el_mismo_dia_reescribe_solo_ese_archivo`: dos corridas dejan un solo archivo con 3 filas. Otro año, el mismo día, agrega `contratos_2024.parquet` sin tocar el de 2025;
  - `test_falla_sin_pedir_nada_si_falta_una_columna_que_usa_el_mart`, parametrizada con las cinco de `COLUMNAS_NECESARIAS`: lanza `ErrorDeCarga` y `api.peticiones == []`;
  - `test_main_rechaza_un_anio_fuera_del_alcance`, parametrizada con 2014 y el año actual + 1: devuelve un código distinto de 0, `stderr` dice el rango válido y no se crea ningún cliente (`ClienteSocrata.desde_entorno` parcheado para fallar si se llama);
  - `test_main_sin_token_avisa_y_resume`: con el cliente parcheado, `stderr` trae el aviso de la cuota y `stdout`, las filas y la ruta del Parquet;
  - `test_el_token_no_aparece_en_la_salida_ni_en_el_parquet`: con `"tok-secreto-xyz"`, el token no está ni en `stdout`, ni en `stderr`, ni en los bytes del Parquet;
  - `test_funciona_en_ruta_con_espacios_y_tildes`, con `tmp_path / "carpeta con tildes ó" / "raw"`, que todavía no existe;
  - `test_hoy_en_colombia_usa_utc_menos_5`: `hoy_en_colombia(datetime(2026, 12, 22, 3, 0, tzinfo=UTC)) == date(2026, 12, 21)`.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_extract_contratos.py -v` → error de importación.
- [ ] **Paso 3: implementar** `src/radar/extract/contratos.py`.
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(extract): contratos de un año a Parquet crudo, particionado por fecha de extracción`.

### Task 3: Proyecto dbt mínimo

**Archivos:**
- Dependencias: `uv add "dbt-core~=1.12.8" "dbt-duckdb~=1.12.0"`.
- Crear:
  - `transform/dbt_project.yml`: `name: radar`, `profile: radar`, `flags: {send_anonymous_usage_stats: false}`; el staging como `view` y los marts como `table`;
  - `transform/profiles.yml`: `type: duckdb`, `path: "{{ env_var('RADAR_WAREHOUSE', 'data/warehouse/radar.duckdb') }}"` y `threads: 1`. No guarda ningún dato privado;
  - `transform/models/staging/secop/_secop__sources.yml`: la *source* `secop`, con la tabla `contratos` y `meta.external_location` = `read_parquet('{{ env_var('RADAR_RAW', 'data/raw') }}/{name}/fecha_extraccion=*/*.parquet', hive_partitioning = true, hive_types = {'fecha_extraccion': date}, union_by_name = true)`;
  - `transform/models/staging/secop/_secop__models.yml` y `stg_secop__contratos.sql`;
  - `transform/models/marts/_marts__models.yml` y `mart_contratos_mensual.sql`;
  - `transform/tests/mart_contratos_mensual_grano_unico.sql` y `transform/tests/mart_contratos_mensual_concilia_con_staging.sql`;
  - `transform/.sqlfluff`;
  - `tests/test_transform.py`.
- Modificar:
  - `.pre-commit-config.yaml`: el hook `sqlfluff-lint` de `https://github.com/sqlfluff/sqlfluff`, `rev: 4.6.1`, con `files: ^transform/.*\.sql$`;
  - `tests/conftest.py`: la fixture `correr_dbt`;
  - `tests/test_guardas_del_repo.py`.

**Interfaces:**
- Consume: los Parquet crudos de la Task 2, o los que escriben las pruebas con las mismas columnas.
- Produce:
  - **`stg_secop__contratos`** (vista), solo de la partición más reciente (`where fecha_extraccion = (select max(fecha_extraccion) from …)`):
    - `id_contrato`, `departamento` y `modalidad_de_contratacion`, como texto recortado;
    - `fecha_de_firma` (`timestamp`) y `valor_del_contrato` (`decimal(18, 2)`), con `try_cast`;
    - `fecha_extraccion` (`date`).

    Pruebas: `unique` y `not_null` en `id_contrato`, y `not_null` en las otras cinco. Una conversión que falla da nulo, y eso detiene el pipeline.
  - **`mart_contratos_mensual`** (tabla). Su `.yml`, escrito antes del SQL, dice: «Grano: una fila por mes de firma × departamento × modalidad, tal como la escribe la fuente». Columnas, todas con `not_null`:
    - `mes` (`date`): el primer día del mes de la firma;
    - `departamento` y `modalidad_de_contratacion`;
    - `contratos` (`bigint`);
    - `valor_contratos` (`decimal(18, 2)`): pesos corrientes, sin depurar;
    - `fecha_extraccion` (`date`): la misma en todas las filas.
  - **Prueba singular de grano:** devuelve las combinaciones de `mes`, `departamento` y `modalidad_de_contratacion` que se repiten.
  - **Prueba singular de conciliación:** devuelve una fila si `sum(contratos)` o `sum(valor_contratos)` del mart difieren (`is distinct from`) del `count(*)` o de `sum(valor_del_contrato)` del staging.
  - **Fixture `correr_dbt(raw: Path, warehouse: Path) -> dbtRunnerResult`**, en `tests/conftest.py`. Fija `RADAR_RAW` y `RADAR_WAREHOUSE` con `monkeypatch`, crea la carpeta de la base y corre `dbtRunner().invoke(["build", "--project-dir", <raíz>/transform, "--profiles-dir", <raíz>/transform, "--target-path", <tmp>, "--log-path", <tmp>])`.

- [ ] **Paso 1: escribir las pruebas que fallan** en `tests/test_transform.py`. Cada prueba escribe Parquets de solo texto en `tmp_path / "carpeta con tildes ó" / "raw"`, con `extraer_contratos` y `ApiFalsa` o directo con DuckDB, y llama a `correr_dbt`:
  - `test_el_mart_agrega_por_mes_de_firma`: con los tres contratos de `FILAS_SINTETICAS`, el mart tiene tres filas:
    - 2025-03-01, Contratación directa, 1 contrato, $15.000.000,00;
    - 2025-06-01, Mínima cuantía, 1, $0,00;
    - 2025-12-01, Licitación pública Obra Publica, 1, $850.000.000,00. La firma del 31-dic a las 23:59:59.900 cae en diciembre;
  - `test_el_mart_usa_solo_la_ultima_extraccion`: hay una partición de 2026-01-01 con otro contrato y sin la columna `valor_del_contrato`, y otra de 2026-12-21. El mart solo suma la segunda, y su `fecha_extraccion` es 2026-12-21;
  - `test_un_contrato_repetido_detiene_el_build`: con un `id_contrato` repetido, `result.success` es `False` y entre los resultados en `fail` está la prueba `unique` de `id_contrato`;
  - `test_un_valor_que_no_convierte_detiene_el_build`: con `valor_del_contrato = "No Definido"`, `result.success` es `False`.

  Además, en `tests/test_guardas_del_repo.py` se amplía `test_gitignore`. Se ignoran `transform/target/manifest.json`, `transform/logs/dbt.log` y `data/warehouse/radar.duckdb`; no se ignoran `transform/profiles.yml` ni `transform/models/marts/mart_contratos_mensual.sql`.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_transform.py -v` → fallan, porque no hay proyecto dbt.
- [ ] **Paso 3: implementar** el proyecto dbt, el hook de sqlfluff y `transform/.sqlfluff`. La configuración usa el dialecto `duckdb`, plantillas `jinja` con `apply_dbt_builtins = True`, `max_line_length = 100` y minúsculas en palabras clave, funciones y literales. Si una regla choca con el estilo del proyecto, se excluye en `.sqlfluff` con un comentario que diga por qué.
- [ ] **Paso 4: verificar.** `make check` → en verde, con sqlfluff incluido.
- [ ] **Paso 5:** commit `feat(transform): proyecto dbt con source, staging y mart_contratos_mensual`.

### Task 4: Exportador con contrato de exportación

**Archivos:**
- Crear: `src/radar/export/__init__.py`, `src/radar/export/parquet.py`
- Prueba: `tests/test_exportacion.py`

**Interfaces:**
- Consume: la tabla `main.mart_contratos_mensual` de la Task 3, en `data/warehouse/radar.duckdb`.
- Produce:
  - `RUTA_WAREHOUSE: Path` → `<repo>/data/warehouse/radar.duckdb`, y `RUTA_EXPORT: Path` → `<repo>/data/export`;
  - `class ErrorDeExportacion(RuntimeError)`;
  - `@dataclass(frozen=True) class Exportable: tabla: str; columnas: tuple[tuple[str, str], ...]; orden: tuple[str, ...]; fuente: str`;
  - `EXPORTABLES: tuple[Exportable, ...]`, hoy con un solo elemento:
    - tabla `mart_contratos_mensual`;
    - columnas `(("mes", "DATE"), ("departamento", "VARCHAR"), ("modalidad_de_contratacion", "VARCHAR"), ("contratos", "BIGINT"), ("valor_contratos", "DECIMAL(18,2)"), ("fecha_extraccion", "DATE"))`;
    - orden por `mes, departamento, modalidad_de_contratacion`;
    - fuente `"SECOP II - Contratos Electrónicos (jbjy-vk9h), datos.gov.co"`;
  - `@dataclass(frozen=True) class ResumenExportacion: tabla: str; archivo: Path; filas: int`;
  - `exportar(base: Path, salida: Path) -> list[ResumenExportacion]`;
  - `main(argv: Sequence[str] | None = None) -> int`, con `--base` y `--salida`. Si la base no existe, escribe en `stderr` `Error: no existe <base>; corre make build` y devuelve 1.

**Cómo exporta `exportar`:**
1. Abre la base en solo lectura.
2. Compara las columnas y los tipos de la tabla (`DESCRIBE`) con el contrato. Si falta la tabla, sobra o falta una columna, o un tipo difiere, lanza `ErrorDeExportacion` con la columna y los tipos. Si la tabla está vacía, también: un mart vacío no se publica.
3. Copia con `COPY (select <columnas> from main.<tabla> order by <orden>) TO '<archivo>.parcial' (FORMAT parquet, COMPRESSION snappy, KV_METADATA {…})`.
4. Relee el `.parcial` y exige que su contenido sea idéntico al de la tabla: un `EXCEPT ALL` en cada sentido da 0 filas.
5. Lo renombra. Si algo falla, borra el `.parcial` y el archivo anterior queda intacto.

Los metadatos son:
- `fuente`;
- `licencia` = `"CC BY-SA 4.0"`;
- `atribucion` = `"Agencia Nacional de Contratación Pública – Colombia Compra Eficiente, vía datos.gov.co"`;
- `generado_por` = `f"radar-contratacion {__version__}"`;
- `fecha_extraccion`: la del mart, en ISO.

- [ ] **Paso 1: escribir las pruebas que fallan.** Cada prueba crea con DuckDB, en `tmp_path / "carpeta con tildes ó"`, una base con `main.mart_contratos_mensual` con los tipos del contrato y dos filas:
  - `test_exporta_el_mart_con_sus_columnas_y_tipos`: al releerlo, el Parquet trae las seis columnas en orden, con sus tipos, las filas ordenadas por mes y compresión `SNAPPY` (`parquet_metadata`);
  - `test_el_parquet_lleva_fuente_y_licencia`: `parquet_kv_metadata` da `licencia = CC BY-SA 4.0`, una `fuente` con `jbjy-vk9h`, la `atribucion`, un `generado_por` con la versión y `fecha_extraccion = 2026-12-21`;
  - `test_columna_no_declarada_no_se_exporta`: con una columna `documento_proveedor` de más, `ErrorDeExportacion` nombra la columna. Un Parquet exportado antes sigue igual y no queda `.parcial`;
  - `test_tipo_distinto_no_se_exporta`: con `valor_contratos` como `DOUBLE`, `ErrorDeExportacion` nombra la columna y los dos tipos;
  - `test_sin_el_mart_falla_con_mensaje`: con una base sin la tabla, `ErrorDeExportacion` menciona `make build`;
  - `test_mart_vacio_no_se_exporta`;
  - `test_main_sin_base_sale_con_1`: `stderr` menciona `make build`;
  - `test_reexportar_reemplaza_el_archivo`: dos exportaciones con datos distintos dejan el segundo contenido.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_exportacion.py -v` → error de importación.
- [ ] **Paso 3: implementar** `src/radar/export/parquet.py`.
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(export): mart a Parquet con contrato de exportación y licencia en los metadatos`.

### Task 5: `make pipeline`, versión 0.1.0 y clon limpio

**Archivos:**
- Modificar: `Makefile`, `pyproject.toml` (`version = "0.1.0"`) y `uv.lock` (con `uv lock`)
- Prueba: `tests/test_pipeline.py`

**Interfaces:**
- Consume: `extraer_contratos` (Task 2), la fixture `correr_dbt` (Task 3) y `exportar` (Task 4).
- Produce, en el `Makefile`, con `.PHONY` y la ayuda de `make help`:
  - `ANIO ?= 2025`;
  - `extract: ## Baja los contratos de un año (ANIO, por defecto 2025) a data/raw/` → `uv run --locked $(ENV_FILE) python -m radar.extract.contratos --anio $(ANIO)`;
  - `build: ## Corre dbt (modelos y pruebas) y deja la base en data/warehouse/` → `@mkdir -p data/warehouse` y `uv run --locked dbt build --project-dir transform --profiles-dir transform`;
  - `export: ## Exporta los marts publicables a data/export/ (Parquet)` → `uv run --locked python -m radar.export.parquet`;
  - `pipeline: ## Corte vertical completo: extract → build → export` → `$(MAKE) extract`, `$(MAKE) build` y `$(MAKE) export`, en líneas separadas: así el orden se respeta aunque se use `make -j`;
  - `clean` también borra `transform/target` y `transform/logs`.

- [ ] **Paso 1: escribir las pruebas** en `tests/test_pipeline.py`:
  - `test_corte_vertical_sin_internet`: `ApiFalsa` → `extraer_contratos` → `correr_dbt` → `exportar`, todo en `tmp_path`. El Parquet exportado tiene las tres filas de la Task 3 y sus metadatos;
  - `test_make_pipeline_corre_los_tres_pasos_en_orden`: la salida de `make -n pipeline` contiene `radar.extract.contratos --anio 2025`, `dbt build` y `radar.export.parquet`, en ese orden. Con `ANIO=2024` trae `--anio 2024`. Se salta si no hay `make`.
- [ ] **Paso 2: verificar.** `uv run pytest tests/test_pipeline.py -v` → falla la del `Makefile`, porque los objetivos no existen. La de la cadena ya pasa: une piezas probadas en las Tasks 2–4.
- [ ] **Paso 3: implementar** los objetivos del `Makefile`, subir la versión a 0.1.0 y correr `uv lock`.
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5: correr la cadena real.** `make pipeline`. Debe pasar esto:
  - el extractor informa las filas conciliadas (unas 31.800; la F1 contó 31.793), las peticiones y los segundos;
  - `dbt build` termina con `ERROR=0`;
  - existe `data/export/mart_contratos_mensual.parquet`, trae las seis columnas del contrato y, con DuckDB, su `sum(contratos)` es igual a las filas del extractor;
  - `git status` no muestra archivos nuevos.
- [ ] **Paso 6: clon limpio.** `git clone --branch feat/f2-corte-vertical <raíz-del-repo> <scratchpad>/clon-f2`. Ahí, sin `make setup`, `make pipeline` debe dar el mismo resultado que el paso 5. Se anotan los tiempos y se borra el clon, porque tiene datos crudos.
- [ ] **Paso 7:** commit `feat(make): make pipeline une extracción, dbt y exportación; versión 0.1.0`.

### Task 6: Guía de Power BI, ADR-004 y documentos

**Archivos:**
- Crear: `powerbi/README.md`, `docs/decisiones/ADR-004-parquet-en-releases-para-power-bi.md`
- Modificar: `docs/decisiones/README.md`, `README.md`, `docs/diseno_tecnico.md`, `data/README.md`, `docs/bitacora.md`

- [ ] **Paso 1: escribir `powerbi/README.md`**, la guía que sigues en la Task 9:
  - instalar Power BI Desktop desde Microsoft Store o la página de descargas de Microsoft; no hace falta iniciar sesión;
  - **en local:** Obtener datos → Parquet → la ruta del archivo que descargaste del pre-release;
  - **desde el release:** Obtener datos → Consulta en blanco → Editor avanzado, con esta M y una nota de por qué lleva `Binary.Buffer`:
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
  - **el visual:** un gráfico de columnas con `mes` en el eje y la suma de `contratos` como valor, y una tarjeta con la suma de `contratos`. Título: «Contratos firmados por mes · Atlántico 2025». Fuente: «SECOP II (datos.gov.co), CC BY-SA 4.0»;
  - **la captura:** solo el lienzo del informe (Win + Shift + S, en rectángulo), sin la barra de título, la cuenta ni rutas.
- [ ] **Paso 2: escribir el ADR-004** con la plantilla del índice, como *Propuesta*:
  - **contexto:** Power BI corre en un PC con Windows, y los datos se generan en el Mac y, desde la F6, en GitHub Actions. El tablero debe refrescarse sin gateway, y solo se publican marts sin datos personales;
  - **opciones:** A, Parquet en GitHub Releases; B, ODBC al archivo DuckDB; C, MotherDuck; D, CSV en Releases; E, el Parquet dentro del repo, que prohíbe `data/README.md`;
  - **decisión:** A;
  - **consecuencias:** la URL es pública y estable; una etiqueta fija frente a `latest`; `Binary.Buffer` y su límite de tamaño; los tipos que debe leer Power BI; el límite de tamaño por archivo de GitHub, verificado en su documentación al escribir el ADR;
  - **cuándo se reconsideraría.**

  En `docs/decisiones/README.md`, la fila del 004 pasa a *Propuesta*.
- [ ] **Paso 3: actualizar los documentos** con hechos comprobados:
  - `README.md`: la F2 queda «En curso» (pasa a «Hecha» en la Task 9); el párrafo «Hoy»; `make pipeline` en «Cómo empezar»; `transform/` y `powerbi/` en la estructura;
  - `docs/diseno_tecnico.md`: §4.4 con la decisión (un PC con Windows) y §13 con la M que usa `Binary.Buffer`, citando la documentación de Microsoft;
  - `data/README.md`: quién escribe cada carpeta desde la F2. `raw/`, el extractor de contratos (F2), que la F3 amplía; `warehouse/`, dbt; `export/`, el exportador;
  - `docs/bitacora.md`: el borrador de la entrada de la F2, que se completa en la Task 9.
- [ ] **Paso 4: verificar.** `make check` → en verde; los enlaces relativos apuntan a archivos que existen.
- [ ] **Paso 5:** commit `docs(f2): guía de Power BI, ADR-004 y documentos de la fase`.

### Task 7: Revisión independiente con Codex

- [ ] **Paso 1:** en segundo plano, `/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex exec -s read-only -C <raíz-del-repo> -o <scratchpad>/revision_f2.md "<prompt>" < /dev/null`. El prompt pide revisar `git diff main...HEAD` en busca de:
  - errores de lógica en el extractor, la conciliación, la partición, el SQL y las pruebas de dbt, y el exportador;
  - privacidad: columnas sensibles, el token y datos personales que puedan llegar al Parquet publicado o a los documentos;
  - fallas del `Makefile` y del clon limpio;
  - documentos que contradicen el código;
  - incumplimientos de las restricciones de este plan.
- [ ] **Paso 2:** clasificar cada hallazgo como «corregir» o «descartar con motivo».
- [ ] **Paso 3:** Codex corrige con `exec -s workspace-write`, con la prueba primero, en commits `fix(...)`. Si se queda sin cuota, te aviso y corrijo yo con el mismo método.
- [ ] **Paso 4: verificar cada corrección.** En un worktree temporal en el commit anterior a la corrección, la prueba nueva debe **fallar**; en la rama, debe **pasar**. `make check` en verde.

### Task 8: PR y pre-release de prueba

- [ ] **Paso 1:** `git push -u origin feat/f2-corte-vertical` y `gh pr create --milestone "F2 · Corte vertical"`, con la plantilla y la evidencia: filas conciliadas, salida de `dbt build`, pruebas y decisiones.
- [ ] **Paso 2:** vincular el PR y esperar el CI en verde («Hooks y pruebas»).
- [ ] **Paso 3: generar el Parquet del pre-release** en un clon limpio de la cabeza del PR, con `make pipeline` como en la Task 5. Se guarda su SHA-256.
- [ ] **Paso 4: publicar el pre-release.** `gh release create v0.1.0-rc.1 --prerelease --target <sha de la cabeza> --title "v0.1.0-rc.1 · prueba de Power BI (temporal)" --notes "<nota>" <ruta>/mart_contratos_mensual.parquet`. La nota dice que es un archivo temporal para probar que Power BI lee el Parquet, que se borra al publicar la v0.1.0, y la fuente y la licencia: SECOP II, Colombia Compra Eficiente, CC BY-SA 4.0.
- [ ] **Paso 5: verificar la descarga.** `https://github.com/francode8/radar-contratacion/releases/download/v0.1.0-rc.1/mart_contratos_mensual.parquet` se descarga sin sesión (`curl -L`) y su SHA-256 es el del paso 3.

### Task 9: Prueba en Power BI (la haces tú) y cierre de los documentos

- [ ] **Paso 1 (tú, en el PC):** seguir `powerbi/README.md`. Instalar Power BI Desktop, cargar el Parquet en local y desde el pre-release, armar el visual y guardar la captura `captura_visual_f2.png`.
- [ ] **Paso 2 (tú):** contarme:
  - si las dos cargas funcionaron y, si alguna falló, el error exacto;
  - la versión de Power BI Desktop;
  - el total de la tarjeta, que debe ser igual a las filas del extractor;
  - los tipos que Power BI asignó a `mes`, `contratos` y `valor_contratos`;
  - dónde dejaste la captura en el Mac;
  - con tus palabras, el flujo completo en un minuto y por qué un corte vertical antes de profundizar.
- [ ] **Paso 3 (Claude): revisar la captura** antes de usarla. No debe mostrar un nombre, un correo, rutas ni el usuario de Windows, y el PNG no debe traer bloques de texto (`tEXt`, `iTXt`, `zTXt` ni `eXIf`). Si los trae, se reescribe sin ellos.
- [ ] **Paso 4: si una carga falló,** se diagnostica con `superpowers:systematic-debugging`. Si el arreglo toca el código, va con su prueba en un commit `fix(...)`, y se vuelve a la Task 8.
- [ ] **Paso 5: cerrar los documentos** con lo que salió de la prueba:
  - el ADR-004 pasa a *Aceptada*, con la evidencia: la versión de Power BI, las dos cargas, los tipos y `Binary.Buffer`;
  - `docs/decisiones/README.md`, el `README.md` (la F2 «Hecha» y el enlace al release) y el diseño técnico, si la prueba cambió algo;
  - la entrada de la F2 en la bitácora, con tu explicación.
- [ ] **Paso 6:** `make check` en verde; commit `docs(f2): ADR-004 aceptado y cierre de la fase con la prueba de Power BI`; push y CI en verde.

### Task 10: Fusión y release v0.1.0

- [ ] **Paso 1: fusionar.** Revisar el diff final y correr `gh pr merge <n> --squash --author-email 354748412+francode8@users.noreply.github.com --match-head-commit <sha>`.
- [ ] **Paso 2: verificar el autor.** `gh api repos/francode8/radar-contratacion/commits/main --jq .commit.author.email` debe dar el noreply. Luego `git switch main && git pull`, y comprobar que `main` tiene el código con que se generó el Parquet: `git diff <sha del pre-release> HEAD -- src transform Makefile pyproject.toml uv.lock config` debe salir vacío.
- [ ] **Paso 3: publicar.** `gh release create v0.1.0 --target <sha de la fusión> --latest --title "v0.1.0 · Corte vertical" --notes-file <scratchpad>/notas_v0.1.0.md <ruta>/mart_contratos_mensual.parquet <ruta>/captura_visual_f2.png`, con estas notas:

  ```markdown
  Primer corte vertical del Radar de contratación: los contratos del Atlántico firmados en 2025 recorren toda la cadena, desde la API de SECOP II hasta Power BI.

  **Archivos**
  - `mart_contratos_mensual.parquet`: contratos y valor por mes de firma, departamento y modalidad (<N> filas). Pesos corrientes, sin depurar: la capa de calidad llega en la v0.2.0. Datos extraídos el <fecha>.
  - `captura_visual_f2.png`: el visual de Power BI que lee este archivo.

  **Cómo leerlo en Power BI:** [`powerbi/README.md`](https://github.com/francode8/radar-contratacion/blob/v0.1.0/powerbi/README.md).

  **Cómo reproducirlo:** `git clone` y `make pipeline`.

  **Fuente y licencia:** SECOP II, publicado por la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente en datos.gov.co, bajo CC BY-SA 4.0. Este archivo derivado conserva esa licencia. El código es MIT.

  Este proyecto habla de alertas para revisión, nunca de corrupción: un dato atípico no prueba ninguna irregularidad.
  ```
- [ ] **Paso 4: borrar el pre-release y su etiqueta.** `gh release delete v0.1.0-rc.1 --cleanup-tag --yes`.
- [ ] **Paso 5: verificar.**
  - `https://github.com/francode8/radar-contratacion/releases/latest/download/mart_contratos_mensual.parquet` se descarga sin sesión, con el mismo SHA-256;
  - el CI de `main` está en verde;
  - opcional: en Power BI, cambiar `Etiqueta` a `"latest"` y actualizar.
- [ ] **Paso 6: limpiar y registrar.** Borrar los clones y archivos temporales del scratchpad, y anotar en las notas de la sesión las decisiones y los menores diferidos.

## Qué vas a poder explicar

- **El flujo en un minuto** (Tasks 2–5): extracción con lista blanca y conciliación → Parquet crudo particionado → dbt (*source*, staging, mart y pruebas) → exportación con contrato → release → Power BI.
- **Por qué un corte vertical antes de profundizar:** cada capa se prueba con lo mínimo, y los problemas de integración, como el `Binary.Buffer` de Power BI, aparecen en la semana 2 y no en la 8.
- **Parquet frente a CSV:** columnar, con tipos y comprimido (Tasks 2 y 4).
- **La partición por fecha de extracción y la idempotencia** (Task 2).
- **dbt:** `source` frente a `ref`, vista frente a tabla, el grano escrito antes del SQL, y pruebas genéricas frente a singulares (Task 3).
- **La puerta de calidad y el contrato de exportación** (Tasks 4 y 5).
- **GitHub Releases:** una etiqueta fija frente a `latest`, y por qué los datos van ahí y no en Git (Tasks 6 y 10).
- **Power Query:** `Parquet.Document`, `Web.Contents` con `RelativePath` y `Binary.Buffer` (Task 9).

## Qué cambió al ejecutarlo

El plan quedó como lo aprobaste. El PR de la fase se fusionó antes de la prueba en Power BI, y el cierre va en otro PR. La v0.1.0 se etiqueta sobre el commit de ese cierre, que parte del código de la F2, porque `main` ya trae la F3. Sale solo con el Parquet: la prueba salió bien, pero no quedó captura.
