# F1 · Conocer la fuente — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** entender SECOP II antes de modelarlo. Una muestra reproducible (Atlántico, contratos firmados en 2025) se perfila con SQL en DuckDB y alimenta tres documentos: el diccionario de datos, el informe de perfilamiento y el ADR-003.

**Arquitectura:** un cliente Socrata mínimo (`radar.extract`: SoQL, paginación, token) baja la muestra en CSV con una lista blanca de columnas y la carga en `data/exploracion/muestra.duckdb`. Las tablas `*_raw` guardan todo como texto. Las consultas de `sql/exploracion/` crean vistas tipadas y perfilan los datos, y un ejecutor guarda sus resultados en `data/exploracion/resultados/`, fuera de Git. Los documentos citan esas cifras sin datos personales.

**Stack:** Python 3.13 · httpx 0.29 · duckdb 2.0.1 · pytest con `httpx.MockTransport` (sin internet) · API SODA 2.1 de datos.gov.co.

**Spec:** [plan de trabajo §5 F1](../plan_de_trabajo.md#f1--conocer-la-fuente-semanas-12) y [diseño técnico](../diseno_tecnico.md) (§3 hechos, §6 extracción, §7 decisiones de modelado, §9 reglas, §10 calidad, §11 privacidad).

## Hechos medidos al planear (21-dic-2026)

- Atlántico tiene **31.793** contratos firmados en 2025 (`jbjy-vk9h`) y **50.249** procesos publicados en 2025 (`p6dx-8zbt`).
- El `count(*)` nacional de adiciones (`cb9c-h8sn`) y de modificaciones (`u8cx-r425`) no responde en 90 s. Filtrar por `id_contrato in (...)` responde en menos de 1 s.
- Límite de la URL: un lote de 600 IDs (16 mil caracteres) responde 200; uno de 1.000 IDs (27 mil caracteres) responde **414**.
- `rows.csv?accessType=DOWNLOAD` está deprecado (410). `/api/v3/views/<id>/export.csv` funciona sin token, pero trae todas las columnas y no admite `$select`. `/resource/<id>.csv` con un `$limit` enorme sí descarga todo con `$select`.
- El CSV de `/resource` entrega `urlproceso` como texto, los números como texto y el texto libre con saltos de línea entre comillas. En JSON, `urlproceso` llega como objeto.
- Las fechas traen hora y milisegundos (`2025-02-21T13:50:39.603`). Algunas tienen horas raras (inicio a las 20:30), y eso abre la pregunta de la zona horaria.
- La interfaz de SECOP II (`community.secop.gov.co`) responde 403 a los scripts, así que la validación de los 10 contratos se hace en un navegador.
- No hay `.env`: sin token la muestra se baja igual, con menos cuota.

## Decisiones de este plan (para tu revisión)

1. **`sql/exploracion/` en lugar de un notebook.** Los diffs se leen bien y nada queda guardado en Git. Un notebook guarda sus salidas, y esas salidas pueden traer nombres o documentos de personas.
2. **Tablas crudas en texto y vistas tipadas en SQL.** Las fallas de conversión también se perfilan, y así se practica lo que en la F4 será el staging.
3. **Lista blanca en `config/alcance.yml`** (`columnas` por dataset), validada contra patrones sensibles. Empieza con las columnas *candidatas* y, al cerrar la F1, se recorta a las del diccionario; una prueba exige que ambas listas coincidan.
4. **Cliente mínimo sin reintentos.** Los reintentos con espera exponencial, el manifiesto, el contrato de esquema y Parquet llegan en la F3. Si la API corta, el comando falla con un mensaje claro y se vuelve a correr.
5. **Población de la muestra.** Entran los contratos del Atlántico firmados en 2025, todos los procesos de sus portafolios, las adiciones y modificaciones de esos contratos y sus proveedores (por código de la plataforma). Así los cruces se miden sin el sesgo de filtrar procesos por fecha.
6. **Descargas que autorizas al aprobar:**
   - la muestra (unas 370 peticiones a la API);
   - el manual de datos abiertos (PDF de 655 KB, a la carpeta temporal);
   - para el ADR-003, una descarga masiva de adiciones y modificaciones nacionales con la lista blanca, a `data/exploracion/masivo/`. Pesará uno o varios GB (se mide) y se borra al terminar.
7. **La validación de los 10 contratos la haces tú** con una hoja que prepara el SQL (Task 8). Es el ejercicio central de la fase.
8. **Publicación:** al aprobar el plan autorizas el PR y la fusión con *squash* de la Task 12.

**Fuera de alcance:** reintentos, `data/raw/` en Parquet, manifiesto y contrato de esquema (F3); dbt y sqlfluff (F2); seudonimización (F5).

## Restricciones globales

- Rama `docs/f1-perfilamiento`, que nace de `main`. Commits pequeños con Conventional Commits en español y el trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- `make check` en verde antes de cada commit. Las pruebas no tocan internet: usan `httpx.MockTransport` y DuckDB en memoria o en `tmp_path`.
- Ningún dato se versiona. Todo lo que se descarga o se calcula vive en `data/exploracion/`, que ya está ignorado y protegido por el hook `sin-archivos-de-datos`.
- **Nunca se descargan:**
  - las columnas del diseño técnico §11;
  - `nombre_del_adjudicador` de procesos;
  - teléfonos, correos, direcciones, fax y sitio web de proveedores.
  Toda petición lleva `$select` con la lista blanca.
- **Token:** se lee de `SOCRATA_APP_TOKEN` y viaja solo en el encabezado `X-App-Token`. Nunca aparece en la URL, en un log, en un error ni en un archivo. Sin token la descarga funciona y lo avisa.
- **Documentos sin datos personales:** ni nombres ni documentos de personas naturales, y ningún ejemplo de texto libre. Para identificar un caso basta con `id_contrato` y la entidad.
- Lenguaje: «alertas para revisión», nunca corrupción ni fraude.
- SODA 2.1 (`/resource/<id>.csv|json`). Páginas de 50.000 filas ordenadas por `:id` y lotes de 300 IDs (unos 8 mil caracteres; el 414 aparece cerca de los 27 mil).
- Todo comando debe funcionar en la ruta actual, que tiene espacios y tildes.

## Foco de revisión

1. **Una columna sensible entra a la descarga** (porque alguien editó `alcance.yml` o porque falta un `$select`). Debe fallar antes de hacer cualquier petición → Task 1 `test_columna_sensible_falla`; Task 4 `test_toda_peticion_lleva_select_de_la_lista_blanca`.
2. **El token aparece en una URL, un error o el resumen** → Task 3 `test_token_va_en_el_encabezado_y_no_en_la_url`, `test_error_http_es_claro_y_no_expone_el_token`; Task 4 `test_resumen_no_contiene_el_token`.
3. **Una descarga incompleta que parece completa** (la paginación corta antes, un lote pierde o repite IDs, o el conteo no cuadra) → Task 3 `test_paginas_pide_una_mas_si_la_ultima_esta_llena`; Task 4 `test_lotes_cubren_cada_id_una_vez`, `test_conciliacion_falla_si_faltan_contratos`.
4. **Texto libre con comillas, comas y saltos de línea** que corre columnas o parte filas → Task 3 `test_contar_filas_csv_con_saltos_de_linea`; Task 4 `test_texto_con_comillas_comas_y_saltos_de_linea_se_conserva`.
5. **Un dato personal llega a un documento versionado** (como ejemplo en el diccionario) → Task 9 `test_datos_personales_y_texto_libre_sin_ejemplos`; Task 10, verificación con `rg`.

---

### Task 1: Lista blanca de columnas en el alcance

**Archivos:**
- Modificar: `config/alcance.yml`, `src/radar/alcance.py`
- Prueba: `tests/test_alcance.py`

**Interfaces:**
- Produce:
  - `Dataset(clave: str, id: str, nombre: str, columnas: tuple[str, ...], filtro_departamento: str | None = None)`. `columnas` es obligatoria.
  - `PATRONES_SENSIBLES: tuple[str, ...] = ("representante_legal", "supervisor", "ordenador", "banco", "cuenta", "telefono", "fax", "correo", "direcci", "domicilio", "sitio_web", "adjudicador")`.

**Reglas de validación de `columnas`:**
- lista de al menos un texto, recortado y sin duplicados;
- cada nombre cumple `^[a-z_][a-z0-9_]*$`;
- ningún nombre contiene un patrón sensible;
- todo error es `ErrorDeAlcance` y nombra la columna (y el patrón, si aplica).

- [ ] **Paso 1: escribir las pruebas que fallan.** Agregar `columnas` a cada dataset de `alcance_valido()` y escribir estas pruebas:
  - `test_columna_sensible_falla`, parametrizada con `nombre_supervisor`, `n_mero_de_cuenta`, `nombre_representante_legal`, `nombre_ordenador_del_gasto`, `correo`, `telefono`, `direccion`, `nombre_del_adjudicador`, `domicilio_representante_legal` y `sitio_web`;
  - `test_faltan_columnas_falla`, `test_columnas_vacias_falla`, `test_columna_duplicada_falla`;
  - `test_nombre_de_columna_invalido_falla`, parametrizada con `"Valor Del Contrato"`, `"valor-del-contrato"`, `"1valor"` y `""`;
  - `test_columnas_se_recortan` (`" id_contrato "` → `"id_contrato"`).

  Ampliar `test_alcance_del_repositorio_es_valido`:
  ```python
  assert "id_contrato" in a.datasets["contratos"].columnas
  todas = [c for d in a.datasets.values() for c in d.columnas]
  assert not [c for c in todas if any(p in c for p in PATRONES_SENSIBLES)]
  ```
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_alcance.py -v` → fallan las nuevas (`columnas` no existe).
- [ ] **Paso 3: implementar** la validación en `src/radar/alcance.py` (agregar `columnas` a `_CLAVES_DATASET`) y poner en `config/alcance.yml` estas columnas **candidatas**:
  - `contratos`: `nombre_entidad, nit_entidad, codigo_entidad, departamento, ciudad, orden, sector, rama, entidad_centralizada, proceso_de_compra, id_contrato, referencia_del_contrato, urlproceso, estado_contrato, codigo_de_categoria_principal, tipo_de_contrato, modalidad_de_contratacion, justificacion_modalidad_de, objeto_del_contrato, fecha_de_firma, fecha_de_inicio_del_contrato, fecha_de_fin_del_contrato, ultima_actualizacion, fecha_inicio_liquidacion, fecha_fin_liquidacion, tipodocproveedor, documento_proveedor, proveedor_adjudicado, codigo_proveedor, es_grupo, es_pyme, habilita_pago_adelantado, liquidaci_n, el_contrato_puede_ser_prorrogado, valor_del_contrato, valor_de_pago_adelantado, valor_facturado, valor_pendiente_de_pago, valor_pagado, valor_pendiente_de_ejecucion, dias_adicionados, duraci_n_del_contrato, origen_de_los_recursos`
  - `procesos`: `entidad, nit_entidad, codigo_entidad, departamento_entidad, id_del_proceso, referencia_del_proceso, id_del_portafolio, id_contrato, urlproceso, modalidad_de_contratacion, tipo_de_contrato, subtipo_de_contrato, codigo_principal_de_categoria, fase, estado_del_procedimiento, estado_resumen, adjudicado, id_adjudicacion, fecha_de_publicacion_del, fecha_de_ultima_publicaci, fecha_de_recepcion_de, fecha_de_apertura_de_respuesta, fecha_de_apertura_efectiva, fecha_adjudicacion, precio_base, valor_total_adjudicacion, duracion, unidad_de_duracion, proveedores_invitados, proveedores_con_invitacion, proveedores_que_manifestaron, respuestas_al_procedimiento, respuestas_externas, conteo_de_respuestas_a_ofertas, proveedores_unicos_con, numero_de_lotes, codigoproveedor`
  - `adiciones`: `identificador, id_contrato, tipo, descripcion, fecharegistro`
  - `modificaciones`: `identificador, identificador_modificacion, id_contrato, fuente_del_registro, estado_modificacion, fecha_de_aprobacion, fecha_creacion, fecha_de_carga, fecha_inicio_contrato, fecha_fin_contrato, dias_extendidos, valor_modificacion, proposito_modificacion, descripcion, version_anterior_del_contrato, numero_version, fecha_version`
  - `proveedores`: `codigo, nit, es_entidad, es_grupo, esta_activa, fecha_creacion, codigo_categoria_principal, pais, departamento, tipo_empresa, espyme, tama_o_entidad`
- [ ] **Paso 4: verificar.** `make check` → todo en verde.
- [ ] **Paso 5:** commits `docs(f1): plan de implementación de la F1` (este archivo) y `feat(config): lista blanca de columnas por dataset`.

### Task 2: Constructor de consultas SoQL

**Archivos:**
- Crear: `src/radar/extract/__init__.py`, `src/radar/extract/soql.py`
- Prueba: `tests/test_soql.py`

**Interfaces:**
- Produce (funciones puras; cualquier nombre de columna inválido lanza `ValueError`):
  - `columna(nombre: str) -> str`: valida `^:?[a-z_][a-z0-9_]*$`; `:id` es válido;
  - `seleccion(columnas: Sequence[str]) -> str`: devuelve `"a,b,c"`;
  - `literal(valor: str | int) -> str`;
  - `igual(columna: str, valor: str | int) -> str`;
  - `en_lista(columna: str, valores: Iterable[str]) -> str`;
  - `en_anio(columna: str, anio: int) -> str`;
  - `todas(*condiciones: str) -> str`;
  - `lotes(valores: Iterable[str | None], tamano: int) -> list[tuple[str, ...]]`.

- [ ] **Paso 1: escribir las pruebas que fallan.**
  ```python
  assert literal("D'Arte") == "'D''Arte'"
  assert (
      literal("San Andrés, Providencia y Santa Catalina")
      == "'San Andrés, Providencia y Santa Catalina'"
  )
  assert literal(2025) == "2025"
  assert igual("departamento", "Atlántico") == "departamento = 'Atlántico'"
  assert en_lista("id_contrato", ["A", "B"]) == "id_contrato in('A','B')"
  assert en_anio("fecha_de_firma", 2025) == (
      "fecha_de_firma >= '2025-01-01T00:00:00' AND fecha_de_firma < '2026-01-01T00:00:00'"
  )
  assert todas("a = 1", "b = 2") == "(a = 1) AND (b = 2)"
  assert lotes(["b", None, "a", "", " ", "b", "c"], 2) == [("a", "b"), ("c",)]
  ```
  Además:
  - `test_literal_rechaza_otros_tipos`: `True`, `1.5` y `None` lanzan `TypeError`;
  - `test_en_lista_vacia_falla`, `test_todas_sin_condiciones_falla` y `test_lotes_tamano_invalido_falla` (tamaño 0) lanzan `ValueError`;
  - `test_columna_invalida_falla`, parametrizada con `"valor del contrato"`, `"x;drop"`, `"Departamento"` y `""`;
  - `test_columna_de_sistema_es_valida` (`":id"`).
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_soql.py -v` → error de importación.
- [ ] **Paso 3: implementar** `src/radar/extract/soql.py`. `en_anio` usa un intervalo semiabierto: así entra una firma del 31 de diciembre a las 23:59:59.900. `lotes` descarta `None` y los vacíos, deduplica, ordena y parte en trozos.
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(extract): constructor de consultas SoQL`.

### Task 3: Cliente Socrata mínimo

**Archivos:**
- Crear: `src/radar/extract/cliente.py`
- Prueba: `tests/test_cliente_socrata.py`
- Dependencia: `uv add "httpx>=0.29"`

**Interfaces:**
- Consume: `soql.columna`.
- Produce:
  - constantes `URL_BASE = "https://www.datos.gov.co"` y `TAM_PAGINA = 50_000`;
  - `class ErrorDeSocrata(RuntimeError)`;
  - `contar_filas_csv(texto: str) -> int`: filas sin el encabezado, con el módulo `csv`;
  - `class ClienteSocrata`:
    - `__init__(self, token: str | None = None, *, url_base: str = URL_BASE, timeout: float = 120.0, transporte: httpx.BaseTransport | None = None)`; un token vacío o de solo espacios cuenta como `None`;
    - `desde_entorno(cls, **opciones) -> ClienteSocrata` (método de clase): lee `SOCRATA_APP_TOKEN`;
    - propiedad `con_token -> bool` y atributo `peticiones: int`, que cuenta las peticiones HTTP hechas;
    - `csv(self, dataset_id: str, parametros: Mapping[str, str]) -> str`: hace `GET /resource/{id}.csv`;
    - `contar(self, dataset_id: str, where: str) -> int`: hace `GET /resource/{id}.json` con `$select=count(*) AS n`;
    - `paginas_csv(self, dataset_id: str, parametros: Mapping[str, str], tam_pagina: int = TAM_PAGINA) -> Iterator[str]`: agrega `$order=:id`, `$limit` y `$offset`; entrega solo las páginas que tienen filas y para cuando una página trae menos de `tam_pagina`;
    - `cerrar()` y soporte de `with`.

- [ ] **Paso 1: escribir las pruebas que fallan**, con un `httpx.MockTransport` que registra cada petición:
  - `test_token_va_en_el_encabezado_y_no_en_la_url`: con `"tok-de-prueba-123"`, `request.headers["X-App-Token"]` es el token y el token no aparece en `str(request.url)`;
  - `test_sin_token_no_envia_encabezado` (además, `con_token is False`);
  - `test_desde_entorno_lee_la_variable` y `test_desde_entorno_vacio_es_sin_token`, con `monkeypatch`;
  - `test_csv_usa_el_endpoint_resource`: la ruta es `/resource/jbjy-vk9h.csv` y pasan los parámetros;
  - `test_error_http_es_claro_y_no_expone_el_token`, parametrizada con 429 (el mensaje menciona el token), 414 (el mensaje menciona el lote) y 500. El mensaje incluye el código y el ID del dataset, y nunca el token;
  - `test_error_de_red_es_error_de_socrata`: un `httpx.ConnectError` se convierte en `ErrorDeSocrata`;
  - `test_contar_lee_el_conteo`: la respuesta `[{"n": "31793"}]` da `31793`;
  - `test_paginas_ordena_por_id_y_avanza_el_offset`: con 5 filas y `tam_pagina=2` entrega 3 páginas, con los offsets 0, 2 y 4 y `$order` igual a `:id`;
  - `test_paginas_pide_una_mas_si_la_ultima_esta_llena`: con 4 filas y `tam_pagina=2` hace 3 peticiones y entrega 2 páginas;
  - `test_paginas_rechaza_parametros_de_paginacion_propios`: un `$limit`, `$offset` u `$order` recibido lanza `ValueError`;
  - `test_contar_filas_csv_con_saltos_de_linea`: `'"a","b"\n"1","x\ny"\n'` cuenta 1; solo el encabezado cuenta 0; `""` cuenta 0.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_cliente_socrata.py -v`.
- [ ] **Paso 3: implementar** `src/radar/extract/cliente.py`.
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(extract): cliente Socrata mínimo con paginación y token por encabezado`.

### Task 4: Descarga de la muestra a DuckDB

**Archivos:**
- Crear: `src/radar/exploracion/__init__.py`, `src/radar/exploracion/muestra.py`, `tests/conftest.py`, `tests/test_muestra.py`
- Modificar: `Makefile`, que gana `ENV_FILE := $(if $(wildcard .env),--env-file .env)` y el objetivo `muestra`
- Dependencia: `uv add "duckdb>=2.0.1"`

**Interfaces:**
- Consume: `cargar_alcance`, `Alcance`, `Dataset.columnas`, `soql.*` y `ClienteSocrata`.
- Produce:
  - `RUTA_MUESTRA: Path`, que apunta a `<repo>/data/exploracion/muestra.duckdb`;
  - `class ErrorDeMuestra(RuntimeError)`;
  - `@dataclass(frozen=True) class ResumenTabla: tabla: str; dataset_id: str; peticiones: int; filas: int; segundos: float`;
  - `descargar_muestra(cliente: ClienteSocrata, alcance: Alcance, base: Path, *, anio: int = 2025, tam_lote: int = 300) -> list[ResumenTabla]`;
  - `main(argv: Sequence[str] | None = None) -> int`, con las opciones `--anio`, `--base` y `--tam-lote`;
  - las tablas `contratos_raw`, `procesos_raw`, `adiciones_raw`, `modificaciones_raw` y `proveedores_raw`: todas `VARCHAR`, con las columnas de la lista blanca en el mismo orden;
  - el archivo `<base sin extensión>.resumen.json` con `fecha_descarga` (UTC), `anio`, `departamentos`, `con_token`, `tam_lote`, `version` y `tablas`. Nunca guarda el token.

**Qué descarga:**

| Tabla | Filtro |
|---|---|
| contratos | `todas(en_lista(filtro_departamento, departamentos), en_anio("fecha_de_firma", anio))`, por páginas. Concilia con `contar()` usando el mismo `$where` |
| procesos | lotes de `proceso_de_compra`, con `en_lista("id_del_portafolio", lote)` |
| adiciones y modificaciones | lotes de `id_contrato` |
| proveedores | lotes de `codigo_proveedor`, con `en_lista("codigo", lote)` |

**Cómo carga y qué valida:**
- Cada tabla se crea vacía con la lista blanca. Cada página se carga con `INSERT INTO <tabla> BY NAME SELECT * FROM read_csv(<archivo temporal>, header=true, all_varchar=true)`.
- Antes de cualquier petición exige las columnas que usan los cruces (`id_contrato`, `proceso_de_compra`, `codigo_proveedor`, `fecha_de_firma` y el filtro en contratos; `id_del_portafolio`; `id_contrato`; `codigo`). Si falta una, lanza `ErrorDeMuestra` sin hacer ninguna petición.
- Escribe primero en `<base>.parcial` y lo renombra al terminar. Si algo falla, no queda una base a medias.

- [ ] **Paso 1: escribir el doble de la API en `tests/conftest.py`.**
  - `FILAS_SINTETICAS: dict[str, list[dict[str, str]]]`: unas pocas filas ficticias por dataset con IDs que cruzan entre sí. Una de ellas tiene un `objeto_del_contrato` con comillas, comas y un salto de línea. Los proveedores son ficticios (`"Proveedor Ficticio S.A.S."`, documento `"900000001"`).
  - La clase `ApiFalsa`, que se usa con `httpx.MockTransport`:
    - sirve `/resource/<id>.csv` y respeta los `in(...)` del `$where`, `$limit` y `$offset`;
    - sirve `/resource/<id>.json` para los conteos, que se pueden forzar;
    - `fallar_en` hace que un dataset responda 500;
    - registra cada petición en `peticiones`.
  - Con fixtures que la entregan lista.
- [ ] **Paso 2: escribir las pruebas que fallan:**
  - `test_carga_las_cinco_tablas_con_la_lista_blanca`: columnas en el orden de la lista blanca, todas `VARCHAR`, y el conteo de filas esperado;
  - `test_toda_peticion_lleva_select_de_la_lista_blanca`: en cada petición CSV, `$select == seleccion(columnas)`;
  - `test_contratos_filtran_por_departamento_y_anio`: el `$where` es exactamente el de la tabla de arriba;
  - `test_lotes_cubren_cada_id_una_vez`: con `tam_lote=2`, la unión de los `in(...)` de modificaciones es el conjunto de IDs, sin repetidos y con lotes de 2 o menos;
  - `test_conciliacion_falla_si_faltan_contratos`: si el conteo forzado es mayor que las filas, lanza `ErrorDeMuestra` con ambos números;
  - `test_texto_con_comillas_comas_y_saltos_de_linea_se_conserva`;
  - `test_dataset_sin_filas_deja_tabla_vacia_con_columnas`;
  - `test_falla_si_falta_una_columna_necesaria`: sin `proceso_de_compra`, lanza `ErrorDeMuestra` y no hace ninguna petición;
  - `test_si_la_descarga_falla_no_queda_base_a_medias`: con `fallar_en` igual a modificaciones, no existe ni `base` ni `<base>.parcial`;
  - `test_resumen_no_contiene_el_token`: con `"tok-secreto-xyz"`, el texto del JSON no contiene el token y `con_token` vale `true`;
  - `test_funciona_en_ruta_con_espacios_y_tildes`: `tmp_path / "carpeta con tildes ó" / "muestra.duckdb"`.
- [ ] **Paso 3: verificar que fallan.** `uv run pytest tests/test_muestra.py -v`.
- [ ] **Paso 4: implementar** `muestra.py` y el objetivo `muestra: ## Descarga la muestra de la F1 (Atlántico, 2025) a data/exploracion/` con `uv run --locked $(ENV_FILE) python -m radar.exploracion.muestra`. Sin token, `main` avisa por `stderr` que la cuota es menor y que un 429 se resuelve con el token en `.env`.
- [ ] **Paso 5: verificar.** `make check` → en verde.
- [ ] **Paso 6: bajar la muestra real.** `make muestra` debe mostrar:
  - unos 31.800 contratos conciliados;
  - las filas, peticiones y segundos de cada tabla;
  - `git status` sin archivos nuevos.
- [ ] **Paso 7:** commit `feat(exploracion): muestra de la F1 en DuckDB con lista blanca y conciliación`.

### Task 5: Ejecutor de consultas SQL

**Archivos:**
- Crear: `src/radar/exploracion/consultas.py`
- Prueba: `tests/test_consultas.py`
- Modificar: `Makefile` (objetivo `perfil`)

**Interfaces:**
- Produce:
  - `MARCA = "-- consulta:"`: cada consulta de un archivo empieza con esa línea y un título;
  - `RUTA_RESULTADOS: Path`, que apunta a `<repo>/data/exploracion/resultados`;
  - `@dataclass(frozen=True) class Consulta: titulo: str; sql: str`;
  - `@dataclass(frozen=True) class Resultado: titulo: str; columnas: tuple[str, ...]; filas: list[tuple]`;
  - `leer_consultas(texto: str) -> list[Consulta]`: ignora lo que haya antes de la primera marca;
  - `ejecutar(con: duckdb.DuckDBPyConnection, consultas: Sequence[Consulta]) -> list[Resultado]`: las sentencias sin resultado (DDL) devuelven `columnas=()` y `filas=[]`;
  - `a_markdown(resultado: Resultado, max_filas: int = 200) -> str`: `###` con el título y una tabla; escapa `|`, convierte los saltos de línea en espacios y `None` en vacío; si trunca, agrega la nota «… N filas más»;
  - `main(argv: Sequence[str] | None = None) -> int`: recibe archivos `.sql` y las opciones `--base` (por defecto `RUTA_MUESTRA`) y `--salida` (por defecto `RUTA_RESULTADOS`); escribe un `.md` por archivo.

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_leer_consultas_separa_por_marca`, `test_archivo_sin_marcas_falla` y `test_consulta_vacia_falla` (el mensaje nombra el título);
  - `test_ejecutar_devuelve_columnas_y_filas` y `test_ejecutar_ddl_sin_resultado`;
  - `test_a_markdown_escapa_barras_y_saltos` (`"a|b\nc"` → `a\|b c`) y `test_a_markdown_trunca`;
  - `test_main_escribe_un_md_por_archivo`;
  - `test_main_sin_base_falla_con_mensaje`: sale con 1 y el mensaje menciona `make muestra`;
  - `test_error_sql_indica_archivo_y_consulta`.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_consultas.py -v`.
- [ ] **Paso 3: implementar** el módulo y el objetivo `perfil: ## Corre sql/exploracion/ sobre la muestra (resultados en data/exploracion/resultados/)` con `uv run --locked python -m radar.exploracion.consultas sql/exploracion/*.sql`.
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(exploracion): ejecutor de consultas SQL con resultados en Markdown`.

### Task 6: Consultas de perfilamiento

**Archivos:**
- Crear: `sql/exploracion/README.md`, que explica cómo correr las consultas, la convención `-- consulta:` y que los resultados pueden traer datos personales (por eso quedan en `data/`); y los archivos de la tabla de abajo
- Prueba: `tests/test_sql_exploracion.py`

**Interfaces:**
- Consume: las tablas `*_raw` de la Task 4, `FILAS_SINTETICAS` de `tests/conftest.py` y el ejecutor de la Task 5.
- Produce: las vistas tipadas `contratos`, `procesos`, `adiciones`, `modificaciones` y `proveedores`, que crea `00_tipos.sql`.

| Archivo | Consultas |
|---|---|
| `00_tipos.sql` | Vistas tipadas sobre `*_raw` (`TRY_CAST` a `DECIMAL(18,2)`, `BIGINT` o `TIMESTAMP`; texto con `trim`). Por columna, cuántos valores no convierten |
| `01_volumen.sql` | Filas por tabla; contratos por mes de firma; entidades y proveedores distintos |
| `02_nulos.sql` | Por tabla y columna: % nulo, % vacío y % «No Definido», «No definido» o «Sin Descripción» (`UNPIVOT INCLUDE NULLS`) |
| `03_claves.sql` | Unicidad de `id_contrato`, `id_del_proceso`, `identificador`, `identificador_modificacion` y `codigo`. Los duplicados se muestran solo con sus IDs |
| `04_dominios.sql` | Frecuencias de modalidad, tipo y estado del contrato; tipo de documento del proveedor; orden, sector y rama; `tipo` de las adiciones; estado de las modificaciones; fase, estado y `adjudicado` de los procesos; tipo de empresa |
| `05_rangos.sql` | Percentiles 1, 50, 99 y 99,9 de `valor_del_contrato`; contratos con valor ≤ 0 o de $100 mil millones o más. Fechas mínima y máxima, fechas fuera de [2015, hoy + 10 años] y fin antes del inicio. Distribución de `dias_adicionados` |
| `06_cruces.sql` | Contrato → proceso, por `proceso_de_compra = id_del_portafolio` y por `id_contrato`; procesos (y procesos adjudicados) por portafolio; contratos con adiciones y con modificaciones; contrato → proveedor por `codigo` y por documento |
| `07_preguntas.sql` | (a) valor del contrato frente al valor adjudicado, según tenga o no una adición en valor; (b) `valor_modificacion` frente a esa diferencia y frente al valor del contrato; (c) distribución por hora de `fecha_de_firma` y de `fecha_de_aprobacion`; (d) respuestas, conteo de ofertas y proveedores únicos en procesos competitivos adjudicados; (e) ¿la fecha de fin incluye las prórrogas?; (f) modificaciones aprobadas después de `ultima_actualizacion` (evidencia para el ADR-003) |
| `08_directa.sql` | Participación por modalidad en número y en valor; la contratación directa con y sin prestación de servicios; % de contratos con proveedor persona natural |
| `09_calidad.sql` | Conteo y % de cada regla Q01–Q06 y de los problemas nuevos que aparezcan |
| `10_validacion_manual.sql` | 10 contratos en estratos: 3 con adición en valor, 2 con días adicionados, 2 competitivos con una sola respuesta, 2 directos sin modificaciones y 1 con valor extremo o ≤ 0. Orden determinista por `md5(id_contrato)`, con los campos que se comparan en SECOP II |

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_cada_archivo_tiene_consultas_con_titulo`;
  - `test_todas_las_consultas_corren_sobre_datos_sinteticos`: crea las `*_raw` desde la lista blanca y `FILAS_SINTETICAS`, corre todos los archivos en orden y exige al menos un `Resultado` por archivo, sin excepciones;
  - `test_vistas_tipadas_convierten_valores_y_fechas`: `valor_del_contrato` es `Decimal`, `fecha_de_firma` es `datetime` y una fecha `"No Definido"` da `None`.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_sql_exploracion.py -v` (aún no hay archivos).
- [ ] **Paso 3:** escribir los 11 archivos.
- [ ] **Paso 4: verificar.** `make check` → en verde; luego `make perfil` sobre la muestra real → un `.md` por archivo en `data/exploracion/resultados/`.
- [ ] **Paso 5:** commit `feat(exploracion): consultas de perfilamiento de la muestra`.

### Task 7: Medición para el ADR-003

Es un experimento: no agrega código. Los comandos exactos y los números quedan en el ADR.

- [ ] **Paso 1: método A (lotes de `id_contrato`).** Del `muestra.resumen.json`, tomar las peticiones, filas y segundos de adiciones y modificaciones, y convertirlos en segundos por cada 1.000 contratos.
- [ ] **Paso 2: método B (masivo con lista blanca)**, en segundo plano, para `cb9c-h8sn` y `u8cx-r425`:
  - `curl` a `/resource/<id>.csv` con `$select` (la lista blanca) y `$limit=100000000`;
  - `--max-time 5400`, salida en `data/exploracion/masivo/<id>.csv` y registro de código, bytes y segundos;
  - después, en DuckDB, el total de filas nacional y el tiempo de un `SEMI JOIN` contra `contratos_raw`.

  **Las filas del semi-join deben coincidir con las de los lotes.** Si no coinciden, se investiga antes de decidir.
- [ ] **Paso 3: métodos C y D.** Medir 60 s de `/api/v3/views/<id>/export.csv` para conocer el caudal; trae todas las columnas, incluida `direccion_de_la_operacion`, así que se descarta por minimización. Registrar el 410 de `rows.csv`.
- [ ] **Paso 4: foto completa.** Con SoQL `$group`, contar contratos y procesos por departamento del Caribe y por año. Con el caudal de la Task 4, estimar cuánto tarda la foto semanal del Atlántico y del Caribe.
- [ ] **Paso 5:** borrar `data/exploracion/masivo/` y anotar las cifras para la Task 10.

### Task 8: Validación manual de 10 contratos (la haces tú)

- [ ] **Paso 1 (Claude):** con `10_validacion_manual.sql`, preparar en `docs/perfilamiento.md` una hoja con una fila por contrato:
  - `id_contrato`, entidad y enlace;
  - lo que dicen los datos: valor, valor adjudicado, Σ de las modificaciones, días adicionados, fecha y hora de firma y respuestas;
  - columnas vacías para lo que muestra SECOP II.
- [ ] **Paso 2 (tú):** abrir cada enlace en el navegador y anotar el valor inicial y el actual, las adiciones, la hora de firma y las ofertas recibidas.
- [ ] **Paso 3:** concluir cada una de las preguntas (a)–(d) como confirmada, refutada o no concluyente, con la evidencia de SQL y de la validación.

### Task 9: Diccionario de datos y recorte de la lista blanca

**Archivos:**
- Crear: `docs/diccionario_datos.md`
- Prueba: `tests/test_diccionario.py`
- Modificar: `config/alcance.yml`

**Formato del diccionario:**
- una sección `## <clave> · <id> · <nombre>` por dataset;
- una tabla con las columnas `Columna | Definición | Tipo (fuente → radar) | % nulos | Dato personal | Ejemplo | Problemas`;
- en `Columna` va el nombre entre comillas invertidas;
- `Dato personal` vale `sí`, `no` o `texto libre`.

- [ ] **Paso 1: escribir las pruebas que fallan:**
  - `test_diccionario_cubre_exactamente_la_lista_blanca`: por dataset, el conjunto de columnas del diccionario es igual a `set(columnas)`;
  - `test_datos_personales_y_texto_libre_sin_ejemplos`: si `Dato personal` no es `no`, el ejemplo es `—`;
  - `test_columnas_personales_conocidas_estan_marcadas`:
    - deben ir como `sí`: `documento_proveedor`, `proveedor_adjudicado` y `codigo_proveedor` (contratos); `codigoproveedor` (procesos); `nit` y `codigo` (proveedores);
    - deben ir como `texto libre`: `objeto_del_contrato`, `descripcion` y `proposito_modificacion`.
    - La prueba solo exige las columnas que sigan en la lista blanca.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_diccionario.py -v` (aún no hay diccionario).
- [ ] **Paso 3: leer las fuentes.** Leer el manual de datos abiertos (el PDF, en la carpeta temporal) y las fichas (`/api/views/<id>.json` y `datos.gov.co/d/<id>`). Las definiciones del diccionario son propias, citan la oficial y dicen dónde la corrige la evidencia de la F1.
- [ ] **Paso 4: escribir el diccionario y recortar `columnas`** a lo que se usará, sea en la exploración, en los cruces o en las fases F2–F8. Cada columna que sale del alcance queda anotada con su motivo en el perfilamiento.
- [ ] **Paso 5: verificar.** `make check` → en verde. `test_todas_las_consultas_corren_sobre_datos_sinteticos` confirma que ningún SQL usa una columna recortada.
- [ ] **Paso 6:** commit `docs(f1): diccionario de datos y lista blanca definitiva`.

### Task 10: Perfilamiento, ADR-003 y documentos de cierre

**Archivos:**
- Crear: `docs/perfilamiento.md`, `docs/decisiones/ADR-003-foto-completa-y-modificaciones.md`
- Modificar: `docs/decisiones/README.md`, `docs/diseno_tecnico.md` (§3, §6, §7 y §9, solo con hechos comprobados), `README.md` (estado, «Hoy», estructura, `make muestra` y `make perfil`), `docs/bitacora.md`

- [ ] **Paso 1: escribir `docs/perfilamiento.md`:**
  1. Resumen en seis respuestas: cuántos contratos hay; cuál es la clave; qué campos son confiables y cuáles no; cómo se relacionan contratos, procesos y modificaciones; las respuestas (a)–(d); y qué esconde el 84 %.
  2. Cómo se obtuvo la muestra: comandos, fecha, población y limitaciones.
  3. Dimensionamiento con SoQL (`$select`, `$where`, `$group`, `$order`, `$limit` y `$offset`), con cada consulta como URL.
  4. Claves y cruces.
  5. Preguntas de validación y la hoja de la Task 8.
  6. La contratación directa segmentada.
  7. Problemas de calidad → reglas Q: problema, % afectado, regla y tratamiento.
  8. Columnas que salieron de la lista blanca y por qué.
  9. Qué cambia en el diseño.
- [ ] **Paso 2: escribir el ADR-003**, con la plantilla del índice: opciones A–D, la tabla de mediciones, la decisión, las consecuencias y cuándo se reconsideraría. Marcarlo como *Aceptada* en `docs/decisiones/README.md`.
- [ ] **Paso 3:** actualizar el diseño técnico y el README (F1 → «Hecha»), y escribir la entrada de la bitácora con el formato fijo.
- [ ] **Paso 4: verificar:**
  - `make check` → en verde;
  - `rg -n '\b[0-9]{6,10}\b' docs/perfilamiento.md docs/diccionario_datos.md`: cada resultado debe ser un conteo, un NIT de una entidad pública o parte de un `id_contrato`, nunca el documento de una persona;
  - los enlaces relativos apuntan a archivos que existen.
- [ ] **Paso 5:** commit `docs(f1): perfilamiento de la fuente, ADR-003 y cierre de la fase`.

### Task 11: Revisión independiente con Codex

- [ ] **Paso 1:** `codex exec -s read-only -C "<repo>" -o <temporal>/revision_f1.md "<prompt>" < /dev/null`, en segundo plano. El prompt pide revisar `git diff main...HEAD` en busca de:
  - errores de lógica y SQL;
  - privacidad: columnas sensibles, el token y datos personales en los documentos;
  - paginación, lotes y conciliación;
  - documentos que contradicen el código;
  - incumplimientos de las restricciones de este plan.
- [ ] **Paso 2:** clasificar cada hallazgo como «corregir» o «descartar con motivo».
- [ ] **Paso 3:** Codex corrige con `exec -s workspace-write`, con prueba primero, en commits `fix(...)`.
- [ ] **Paso 4: verificar cada corrección.** En un worktree temporal en el commit anterior a la corrección, la prueba nueva debe **fallar**; en la rama, debe **pasar**. `make check` en verde.

### Task 12: Publicación

- [ ] **Paso 1:** `git push -u origin docs/f1-perfilamiento` y `gh pr create`, con la plantilla y la evidencia (conteos, resultados de pruebas, decisiones).
- [ ] **Paso 2:** vincular el PR, esperar el CI en verde («Hooks y pruebas») y revisar el diff final.
- [ ] **Paso 3:** `gh pr merge <n> --squash --author-email 354748412+francode8@users.noreply.github.com --match-head-commit <sha>`.
- [ ] **Paso 4: verificar el autor.** `gh api repos/francode8/radar-contratacion/commits/main --jq .commit.author.email` debe dar el noreply. Después, `git switch main && git pull`.
