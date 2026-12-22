# F3 · Extracción robusta — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** que la extracción de las cinco fuentes sea confiable, repetible y auditable. Aguanta las fallas pasajeras de la API, no publica nada incompleto y deja por escrito qué bajó.

**Arquitectura:** `make extract` corre `python -m radar.extract`, que da cuatro pasos. Si uno falla, `data/raw/` queda como estaba.
1. **Contrato de esquema.** Compara la lista blanca (nombres y tipos) con los metadatos de los cinco datasets. Si algo no coincide, falla antes de pedir datos.
2. **Descarga conciliada.** Baja los contratos por departamento y año, más una partición para los que no tienen fecha de firma en ese rango. Con los IDs de esos contratos baja las otras cuatro tablas, en lotes de 300. Cada consulta se compara con su propio `count(*)`, y el cliente reintenta las fallas pasajeras.
3. **Parquet y manifiesto.** Escribe un Parquet de solo texto por dataset, ordenado para que los mismos datos den los mismos bytes, y un `_manifiesto.json` a su lado.
4. **Publicación.** Solo cuando las cinco tablas están completas, cada una reemplaza su partición del día.

`data/raw/` solo guarda fotos completas. Las corridas de prueba de un año (`ANIO=2025`) hacen toda la cadena en `data/prueba/`.

**Stack:** el de la F2, sin dependencias nuevas: Python 3.13 · httpx 0.29 · duckdb 2.0.1 · dbt-core 1.12.8 · pytest con `httpx.MockTransport` (sin internet).

**Spec:** [plan de trabajo §5 F3](../plan_de_trabajo.md#f3--extracción-robusta-semana-3) y [diseño técnico](../diseno_tecnico.md) (§6 reglas del extractor, §10 calidad, §11 privacidad), con el [ADR-003](../decisiones/ADR-003-foto-completa-y-modificaciones.md).

## Hechos medidos al planear (21 y 22-dic-2026)

- **Tamaño del Atlántico.** Son 193.681 contratos. El año más grande es 2026, con 39.786, así que cada año cabe en una página de 50.000. Hay 2.133 sin `fecha_de_firma` y ninguno con una fecha fuera de 2015–2026.
- **Lotes de 300 IDs.** Los contratos citan 121.963 portafolios (407 lotes) y 51.750 proveedores (173 lotes). Adiciones y modificaciones se piden por contrato: 646 lotes cada una.
- **El token no acelera cada consulta.** En 12 conteos repetidos, la mediana fue de 0,43 s con token y 0,48 s sin él. Lo que cambia es la cuota. En la F1, 700 peticiones sin token tardaron 8 min 59 s, sin ningún 429.
- **Un token inválido recibe un 403**, y el mensaje actual («revisa la consulta o inténtalo más tarde») no ayuda.
- **Esquema.** Los tipos de las 94 columnas de la lista blanca coinciden con los que publica hoy `/api/views/<id>.json`.
- **Versión de la fuente.** Cada respuesta trae la fecha de los datos con que se atendió (`X-SODA2-Secondary-Last-Modified`). Fue la misma en 10 de 10 peticiones, en los cinco datasets. Las últimas cargas entraron entre las 7:30 p. m. y las 3:45 a. m., hora de Colombia.
- **CSV.** Todo CSV de la API termina en salto de línea, incluso sin filas. Si falta, la respuesta llegó cortada.
- **Parquet repetible.** Con las cinco tablas de la muestra de la F1, `ORDER BY ALL` da archivos idénticos byte a byte aunque las filas lleguen en otro orden.
- **Disco.** La muestra de 2025 pesa 12,5 MB en Parquet. En proporción, la foto completa pesará unos 80 MB.
- **dbt.** El staging exige `fecha_de_firma` no nula. Con la foto completa, los 2.133 contratos sin firma detendrían `make build`.

## Decisiones de este plan (para tu revisión)

Las tres primeras cambian algo que ya estaba escrito o que ya usas.

1. **`make extract` y `make pipeline` bajan la foto completa** (50–55 minutos), no solo 2025.
   - `make pipeline ANIO=2025` queda como prueba rápida (unos 9 minutos): baja los contratos de ese año y lo que cuelga de ellos.
   - Con `ANIO`, los tres pasos trabajan en `data/prueba/`, con su propio `raw/`, `warehouse/` y `export/`. dbt lee la fecha más reciente que encuentra; si las dos corridas compartieran carpeta, una prueba hecha días después dejaría el mart con un solo año, sin aviso.
   - Como segundo seguro, el extractor se niega a escribir una corrida de un año en una carpeta que ya tiene una foto completa, de la fecha que sea.
   - La foto parcial que dejó la F2 (`contratos_2025.parquet`, del 21-dic-2026) no se borra: pasa de `data/raw/` a `data/prueba/raw/`.
2. **Una columna nueva en la fuente no detiene la extracción.** El diseño §6 dice que sí. Propongo que solo falle si falta, cambia de nombre o cambia de tipo una de las que pedimos. Una columna nueva no entra al radar, porque `$select` no la pide, y detener la carga semanal por ella no protege los datos que sí usamos. El manifiesto guarda cuántas columnas tiene la fuente.
3. **Reintentos propios, sin `tenacity`.** El diseño §6 la nombra. Son unas 30 líneas que puedes leer y explicar, y evitan una dependencia. Hay siete intentos, con esperas de 2, 4, 8, 16, 32 y 60 s.
4. **Se reintenta solo lo pasajero:** 429, 500, 502, 503, 504, errores de red, tiempos agotados y CSV cortados. Un 400, 401, 403, 404 o 414 falla de inmediato, porque repetirlo da lo mismo. El 401 y el 403 mandan a revisar `SOCRATA_APP_TOKEN`.
5. **Si la fuente se actualiza durante la descarga, la extracción falla** y pide volver a correrla. Mezclar páginas de dos versiones puede repetir o perder filas.
6. **Los contratos sin fecha de firma se bajan y se cuentan, pero no entran al mart**, que agrupa por mes de firma. El staging los conserva para la F4. Una prueba nueva detiene el build si una fecha viene escrita y no se puede convertir.
7. **Los tipos de la fuente entran a `config/alcance.yml`:** cada columna pasa a ser `nombre: tipo`. Así, agregar una columna obliga a declarar su tipo.
8. **Los lotes siguen en serie.** Pedirlos en paralelo bajaría el tiempo, pero complica el cliente y el control de versión. Queda como deuda para la F10, como dice el ADR-003.
9. **La F3 no espera la prueba de Power BI.** Se fusiona cuando esté lista. Si la v0.1.0 no ha salido, se etiqueta después sobre el código de la F2 (`7e33f06`), no sobre `main`. Ese commit tiene el mismo código con que se generó el Parquet del pre-release: entre `v0.1.0-rc.1` y `7e33f06` solo cambió `docs/bitacora.md`.
10. **Ejecución:** la hago yo en esta sesión, con TDD, porque las tareas comparten interfaces y van en orden. Codex revisa toda la rama antes de publicar.

## Qué se publica y qué se descarga (lo autorizas al aprobar)

**Se publica:** la rama `feat/f3-extraccion` y su PR hacia `main`, en el milestone «F3 · Extracción robusta». Al final se fusiona con *squash* y el correo noreply. No hay release: el próximo es el de la F4.

**No se publica:** nada de `data/`, `.env`, el token ni los manifiestos.

**Se descarga de datos.gov.co**, solo la lista blanca y con tu token:

| Corrida | Consultas | Con token | Sin token |
|---|---|---|---|
| Foto completa del Atlántico | 3.776 | 50–55 min | 50–55 min, con más riesgo de esperas por 429 |
| Un año (`ANIO=2025`) | 705 | unos 9 min | unos 9 min |

- **De dónde salen las 3.776:**
  - 5 de esquema;
  - 27 de contratos: 13 particiones × 2 (conteo y página) y el total;
  - 814 de procesos, 1.292 de adiciones, 1.292 de modificaciones y 346 de proveedores: dos por lote.
- **Cuántas corridas:** dos fotos completas el mismo día, para probar que dan lo mismo, y una que se corta a propósito al minuto. Además, una o dos de un año, en `data/prueba/`. En total, unas 9.000 consultas y dos horas.
- **Dónde queda:** en `data/raw/` y `data/prueba/`, en tu Mac, sin versionar. Trae datos personales de proveedores que autoriza la lista blanca, como `documento_proveedor`. Se seudonimizan en la F5, antes de publicar cualquier mart.

## Restricciones globales

- Rama `feat/f3-extraccion`, que nace de `main`. Commits pequeños con Conventional Commits en español y el trailer `Co-Authored-By` de Claude.
- `make check` en verde antes de cada commit. Las pruebas no tocan internet ni `data/`, y no esperan de verdad entre reintentos.
- Ningún dato, token, `.env`, dato personal ni ruta local se versiona. En los documentos se escribe `<raíz-del-repo>`.
- Toda petición de datos lleva `$select` con la lista blanca. De `/api/views/<id>.json` solo se leen `fieldName` y `dataTypeName`: la respuesta también trae valores de ejemplo, que no se guardan ni se registran.
- El token viaja solo en `X-App-Token`. Nunca aparece en una URL, un log, un error, un Parquet ni un manifiesto.
- Los errores y los logs no muestran IDs, filas ni el cuerpo de una respuesta.
- Lenguaje: «alertas para revisión», nunca corrupción.
- Toda función que recibe una ruta se prueba con espacios y tildes.

## Foco de revisión

1. **La API falla unos segundos en medio de una descarga larga.** La corrida debe terminar, con el mismo resultado que sin fallas → Task 4 `test_una_falla_pasajera_no_cambia_el_resultado`.
2. **La fuente se actualiza a mitad de la descarga.** No debe quedar una mezcla de dos versiones → Task 4 `test_si_la_fuente_cambia_no_se_publica`.
3. **Queda un archivo de la F2 en la partición del día** (`contratos_2025.parquet`). dbt lo sumaría al nuevo y duplicaría contratos → Task 4 `test_publicar_reemplaza_la_particion_entera`.
4. **Una prueba de un año, el mismo día o días después, reemplaza a la foto completa.** El mart quedaría con un solo año, sin aviso → Task 4 `test_un_anio_no_entra_donde_hay_una_foto_completa` y Task 5 `test_un_anio_posterior_no_cambia_lo_que_lee_make_build`.
5. **Un contrato sin fecha de firma** no debe detener dbt ni desaparecer sin que nadie lo note → Task 6 `test_un_contrato_sin_firma_queda_en_staging_y_no_en_el_mart`.

---

### Task 1: Contrato de esquema

**Archivos:**
- Crear: `src/radar/extract/esquema.py`, `tests/test_esquema.py`
- Modificar: `config/alcance.yml`, `src/radar/alcance.py`, `src/radar/extract/cliente.py`, `tests/conftest.py`, `tests/test_alcance.py`, `tests/test_diccionario.py`, `tests/test_cliente_socrata.py`

**Interfaces:**
- Produce:
  - `config/alcance.yml`: `columnas` pasa de lista a mapa `columna: tipo`, en el mismo orden y con los mismos comentarios. Los tipos son los de la columna «Tipo (fuente → radar)» del diccionario;
  - `radar.alcance.TIPOS_DE_COLUMNA = ("text", "number", "calendar_date", "url")`;
  - `Dataset.tipos: dict[str, str]`. `Dataset.columnas: tuple[str, ...]` sigue igual;
  - `ClienteSocrata.esquema(dataset_id: str) -> dict[str, str]`: `{fieldName: dataTypeName}` de `/api/views/<id>.json`;
  - `class ErrorDeEsquema(ErrorDeCarga)`;
  - `comprobar_esquema(dataset: Dataset, fuente: Mapping[str, str]) -> None`: junta todas las diferencias en un solo `ErrorDeEsquema`;
  - `ApiFalsa.esquemas: dict[str, dict[str, str]]`, por ID de dataset. Por defecto, los tipos del alcance.

- [ ] **Paso 1: escribir las pruebas que fallan.**
  - `test_alcance.py`: `columnas` como lista falla con un mensaje que pide `columna: tipo`; un tipo que no está en `TIPOS_DE_COLUMNA` falla y nombra la columna; `tipos["valor_del_contrato"] == "number"`. Los casos actuales pasan al formato nuevo.
  - `test_diccionario.py`, `test_los_tipos_coinciden_con_el_diccionario`: el lado izquierdo de «Tipo (fuente → radar)» es igual a `tipos`, para las 94 columnas.
  - `test_esquema.py`:
    - `test_esquema_igual_no_falla`, con los cinco datasets;
    - `test_columna_que_falta_falla`: el mensaje trae la clave del dataset, su ID, la columna y `config/alcance.yml`;
    - `test_tipo_distinto_falla`: con `valor_del_contrato` como `text`, el mensaje dice `number` y `text`;
    - `test_junta_todas_las_diferencias`: dos columnas que faltan y un tipo distinto salen en un solo error;
    - `test_columna_nueva_en_la_fuente_no_falla`.
  - `test_cliente_socrata.py`:
    - `test_esquema_solo_devuelve_nombre_y_tipo`: con `cachedContents` en la respuesta, el resultado solo trae nombres y tipos;
    - `test_esquema_inesperado_falla_sin_mostrar_el_cuerpo`.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_alcance.py tests/test_diccionario.py tests/test_esquema.py tests/test_cliente_socrata.py` → fallan las nuevas.
- [ ] **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(extract): contrato de esquema con los tipos de la fuente`.

### Task 2: Cliente que reintenta y vigila la versión de la fuente

**Archivos:**
- Crear: `src/radar/extract/reintentos.py`, `tests/test_reintentos.py`
- Modificar: `src/radar/extract/cliente.py`, `tests/test_cliente_socrata.py`, `tests/conftest.py`

**Interfaces:**
- Produce:
  - en `reintentos`: `ESPERAS = (2.0, 4.0, 8.0, 16.0, 32.0, 60.0)`, `ESPERA_MAXIMA = 120.0` y `ESTADOS_PASAJEROS = frozenset({429, 500, 502, 503, 504})`;
  - `reintentos.segundos_de_espera(fallidos: int, retry_after: str | None = None) -> float | None`: la espera después de `fallidos` intentos, o `None` si ya no quedan. Un `Retry-After` en segundos alarga la espera, hasta `ESPERA_MAXIMA`; en otro formato se ignora;
  - `ClienteSocrata(..., timeout=httpx.Timeout(120.0, connect=15.0), dormir: Callable[[float], None] = time.sleep)`;
  - `ClienteSocrata.reintentos: int`. `peticiones` cuenta cada intento;
  - `ClienteSocrata.nueva_descarga(dataset_id: str) -> None`: olvida la versión vista. La respuesta siguiente fija la nueva;
  - `ClienteSocrata.version(dataset_id: str) -> str | None`;
  - `ApiFalsa.fallas: dict[str, list[int | Exception]]`, que se consumen antes de responder bien, y `ApiFalsa.versiones: dict[str, list[str]]`, que se consumen y cuyo último valor se repite;
  - la fixture `sin_internet`, automática para todas las pruebas: abrir una conexión IPv4 o IPv6, o resolver un nombre, lanza `RuntimeError`.

- [ ] **Paso 1: escribir las pruebas que fallan.**
  - `test_reintentos.py`:
    - `[segundos_de_espera(n) for n in range(1, 8)] == [2, 4, 8, 16, 32, 60, None]`;
    - `segundos_de_espera(1, "30") == 30`, `segundos_de_espera(5, "3") == 32` y `segundos_de_espera(1, "9999") == 120`;
    - una fecha HTTP o `"-5"` como `Retry-After` dan 2.
  - `test_cliente_socrata.py`:
    - `test_reintenta_lo_pasajero`, parametrizada con los cinco estados, `ConnectError`, `ReadTimeout`, `RemoteProtocolError`, `DecodingError` y un CSV cortado: falla dos veces y a la tercera devuelve el CSV; `peticiones == 3`, `reintentos == 2` y esperas `[2, 4]`;
    - `test_se_rinde_al_septimo_intento`: con 503 siempre, `peticiones == 7` y el error dice `503` y `7 intentos`;
    - `test_no_reintenta_lo_que_no_va_a_cambiar`, con 400, 401, 403, 404 y 414: una petición y ninguna espera;
    - `test_token_rechazado_manda_a_revisarlo`, con 401 y 403: el error nombra `SOCRATA_APP_TOKEN` y no muestra el token. Sin token, no lo nombra;
    - `test_csv_cortado_tras_la_ultima_coma_no_se_acepta`: `'"a","b"\n"1",'` termina en `ErrorDeSocrata`;
    - `test_el_reintento_queda_en_el_log`: dice el dataset, el motivo y la espera, sin la URL ni el token;
    - `test_falla_si_la_fuente_cambia_entre_dos_respuestas`; con `nueva_descarga` en medio, no falla; la versión de otro dataset no cuenta.
  - `test_las_pruebas_no_usan_internet`: un `ClienteSocrata()` real lanza el `RuntimeError` de la fixture.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_reintentos.py tests/test_cliente_socrata.py`.
- [ ] **Paso 3: implementar.** El bucle de intentos va en `_get`. Una falla pasajera se señala con una excepción interna que lleva el motivo y el `Retry-After`; `_get` duerme o la convierte en `ErrorDeSocrata`.
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(extract): reintentos con espera exponencial y control de la versión de la fuente`.

### Task 3: Particiones y lotes conciliados

**Archivos:**
- Crear: `src/radar/extract/unidades.py`, `tests/test_unidades.py`, `tests/test_carga.py`
- Modificar: `src/radar/extract/soql.py`, `src/radar/extract/carga.py`, `src/radar/extract/contratos.py`, `src/radar/exploracion/muestra.py`, `tests/conftest.py`, `tests/test_soql.py`, `tests/test_muestra.py`

**Interfaces:**
- Consume: `ClienteSocrata.nueva_descarga` y `reintentos` (Task 2).
- Produce:
  - `soql.fuera_de_anios(nombre: str, desde: int, hasta: int) -> str`: nulo, antes de `desde` o después de `hasta`. Es el complemento de `en_anio`;
  - en `unidades`:
    - `CRUCES`, que sale de `muestra.py`;
    - `@dataclass(frozen=True) class Unidad: nombre: str; where: str; control: tuple[str, ...]; pertenece: Callable[..., bool]`. `pertenece` recibe las columnas de `control` de una fila;
    - `particiones_de_contratos(alcance: Alcance, desde: int, hasta: int, *, con_resto: bool) -> tuple[Unidad, ...]`, con nombres como `Atlántico 2025` y `Atlántico sin firma entre 2015 y 2026`;
    - `lotes_de_ids(columna: str, ids: Iterable[str | None], tam_lote: int) -> tuple[Unidad, ...]`, con nombres como `lote 3`;
  - en `carga`:
    - `ResumenTabla` gana `paginas: int`, `reintentos: int` y `por_unidad: tuple[int, ...]`;
    - `descargar_contratos(con, cliente, alcance, temporal, *, desde: int, hasta: int, completa: bool) -> ResumenTabla`. Con `completa`, agrega la partición del resto y compara la suma con el `count(*)` de los departamentos;
    - `descargar_dependiente(con, cliente, alcance, clave: str, temporal, *, tam_lote: int = 300) -> ResumenTabla`: toma los IDs de `contratos_raw`;
    - `Lote` desaparece: `cargar_paginas` recibe una `Unidad`.
- `ApiFalsa` evalúa el `$where` completo con DuckDB, porque el SoQL de estas consultas también es SQL válido. Hoy ignora las fechas. `conteos` admite además la llave `(dataset_id, where)`.

- [ ] **Paso 1: escribir las pruebas que fallan.**
  - `test_unidades.py`:
    - `test_cada_fecha_cae_en_una_sola_particion`: con nulo, `2014-12-31T23:59:59.900`, `2015-01-01T00:00:00.000`, `2026-12-31T23:59:59.900` y `2027-01-01T00:00:00.000`, exactamente una unidad la trae y solo esa la acepta en `pertenece`;
    - `test_un_solo_anio_no_trae_el_resto`;
    - `test_dos_departamentos_tienen_particiones_separadas`.
  - `test_carga.py`:
    - `test_fila_de_otro_anio_falla`: el CSV cambia una fecha a 2024 y el conteo cuadra; el error nombra `contratos, Atlántico 2025`;
    - `test_la_suma_debe_cuadrar_con_el_departamento`: con el total forzado a 99, lanza `ErrorDeCarga`. Con `completa=False` no se pide el total;
    - `test_ids_que_solo_difieren_en_espacios_son_repetidos`;
    - `test_el_avance_dice_paginas_filas_y_segundos` en el log, y no trae IDs.
  - `test_muestra.py`: cambian solo los mensajes que ahora nombran la partición (`contratos, Atlántico 2025`). Los demás casos quedan iguales y protegen el refactor.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_unidades.py tests/test_carga.py tests/test_muestra.py`.
- [ ] **Paso 3: implementar.** El avance se registra cada 50 lotes y al terminar cada tabla.
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(extract): particiones y lotes con conciliación por consulta`.

### Task 4: Foto completa, manifiesto y publicación

**Archivos:**
- Crear: `src/radar/extract/manifiesto.py`, `src/radar/extract/foto.py`, `tests/test_manifiesto.py`, `tests/test_foto.py`

**Interfaces:**
- Consume: `comprobar_esquema` (Task 1), `descargar_contratos`, `descargar_dependiente` y `CRUCES` (Task 3).
- Produce:
  - `manifiesto.ARCHIVO = "_manifiesto.json"`, `manifiesto.sha256(ruta: Path) -> str`, `manifiesto.leer(carpeta: Path) -> dict | None` y `manifiesto.version_del_codigo() -> dict`, con `radar`, `commit` y `cambios_sin_commit`. Sin git, los dos últimos son `None`;
  - `foto.RUTA_RAW` y `foto.hoy_en_colombia(ahora: datetime | None = None) -> date`, que salen de `contratos.py`;
  - `foto.particion(raw: Path, clave: str, fecha: date) -> Path` → `raw/<clave>/fecha_extraccion=AAAA-MM-DD`;
  - `foto.extraer_foto(cliente, alcance, raw: Path, *, fecha_extraccion: date, anio: int | None = None, tam_lote: int = 300) -> dict[str, dict]`: el manifiesto de cada dataset.

**Forma del manifiesto** (el bloque `resultado` es lo que debe repetirse en dos corridas):

```json
{
  "dataset": "contratos",
  "id": "jbjy-vk9h",
  "fecha_extraccion": "2026-12-22",
  "foto_completa": true,
  "alcance": {"departamentos": ["Atlántico"], "anios": [2015, 2026], "tam_lote": 300},
  "resultado": {
    "archivo": "contratos.parquet", "filas": 193681, "bytes": 0, "sha256": "…",
    "columnas": {"nombre_entidad": "text"}, "unidades": {"Atlántico 2015": 0}
  },
  "fuente": {"version": "Mon, 21 Dec 2026 08:41:11 GMT", "columnas": 95},
  "corrida": {
    "inicio": "…", "fin": "…", "segundos": 0.0, "peticiones": 27, "paginas": 13,
    "reintentos": 0, "con_token": true, "codigo": {"radar": "…", "commit": "…", "cambios_sin_commit": false}
  }
}
```

En las cuatro tablas dependientes, `unidades` es el número de lotes.

**Cómo escribe:**
- Los años van de `alcance.anio_desde` al año de `fecha_extraccion`. Con `anio`, solo ese, y `foto_completa` es `false`.
- Antes de cualquier petición exige las columnas de los cruces y las que usa el mart. Si se pidió un año, también comprueba en los manifiestos que `raw` no tenga una foto completa, de la fecha que sea.
- Después compara los cinco esquemas, y solo entonces pide datos.
- Trabaja en `raw/.temporal-*`, con la base DuckDB en disco. Esa carpeta se borra siempre.
- Escribe cada Parquet con `ORDER BY ALL`.
- Publica al final: mueve la partición anterior a la carpeta temporal y pone la nueva en su lugar. Si un movimiento falla, deshace los anteriores.

- [ ] **Paso 1: escribir las pruebas que fallan** en `test_foto.py`:
  - `test_deja_un_parquet_y_un_manifiesto_por_dataset`: las cinco carpetas tienen `<clave>.parquet`, con la lista blanca en orden y toda `VARCHAR`; las filas son 3, 3, 2, 2 y 2;
  - `test_dos_corridas_el_mismo_dia_dan_el_mismo_resultado`: en la segunda, la API entrega las filas al revés; los cinco Parquet son idénticos byte a byte y `resultado` es igual;
  - `test_si_la_api_se_cae_a_mitad_no_cambia_nada`, parametrizada con los cinco datasets: los archivos anteriores conservan sus bytes y no queda `.temporal-*`;
  - `test_una_falla_pasajera_no_cambia_el_resultado`: con `[503, ReadTimeout]` en cada dataset, `resultado` es igual al de una corrida sin fallas;
  - `test_si_la_fuente_cambia_no_se_publica`;
  - `test_esquema_distinto_falla_antes_de_pedir_datos`: cambia un tipo en `proveedores`, el último; ninguna petición llega a `/resource/`;
  - `test_publicar_reemplaza_la_particion_entera`: desaparece un `contratos_2025.parquet` del mismo día y las otras fechas quedan intactas;
  - `test_si_publicar_falla_vuelve_lo_de_antes`: el movimiento del tercer dataset lanza `OSError`;
  - `test_un_anio_no_entra_donde_hay_una_foto_completa`, parametrizada con el mismo día y dos días después: falla sin pedir nada ni tocar archivos, y el error sugiere `make extract ANIO=…` u otra carpeta en `--raw`. Al revés, la foto completa sí reemplaza la de un año del mismo día;
  - `test_sin_contratos_falla_y_no_escribe`;
  - `test_falla_sin_pedir_nada_si_falta_una_columna`, parametrizada;
  - `test_toda_peticion_de_datos_lleva_la_lista_blanca`;
  - `test_funciona_en_ruta_con_espacios_y_tildes`.
- [ ] **Paso 2: escribir las pruebas que fallan** en `test_manifiesto.py`:
  - `test_describe_la_descarga`: las llaves son las de arriba; `sha256` y `bytes` son los del archivo; las unidades de contratos suman `filas`;
  - `test_no_lleva_rutas_ids_ni_documentos`: el texto no contiene `tmp_path`, `CO1.` ni los documentos sintéticos;
  - `test_version_del_codigo_sin_git`.
- [ ] **Paso 3: verificar que fallan.** `uv run pytest tests/test_foto.py tests/test_manifiesto.py` → error de importación.
- [ ] **Paso 4: implementar.**
- [ ] **Paso 5: verificar.** `make check` → en verde.
- [ ] **Paso 6:** commit `feat(extract): foto de las cinco fuentes con manifiesto y publicación al final`.

### Task 5: Comando, Makefile y carpetas configurables

**Archivos:**
- Crear: `src/radar/extract/__main__.py`, `tests/test_extract_main.py`
- Borrar: `src/radar/extract/contratos.py` y `tests/test_extract_contratos.py`. Sus casos vigentes ya están en `test_foto.py` o pasan a `test_extract_main.py`
- Modificar: `src/radar/extract/foto.py`, `src/radar/export/parquet.py`, `Makefile`, `.gitignore`, `tests/test_transform.py`, `tests/test_pipeline.py`, `tests/test_guardas_del_repo.py`, las pruebas de la exportación

**Interfaces:**
- Consume: `extraer_foto` (Task 4).
- Produce:
  - `foto.main(argv: Sequence[str] | None = None) -> int`, con `--anio`, `--raw` y `--tam-lote`. Devuelve 0 si terminó, 1 si falló la descarga y 2 si el año no es válido;
  - `RADAR_RAW` y `RADAR_WAREHOUSE` valen para los tres pasos, como ya valen para dbt, y `RADAR_EXPORT` es la carpeta de salida de la exportación. En Python, vacías cuentan como ausentes;
  - `Makefile`:
    - `ANIO ?=` vacío, y `extract` corre `python -m radar.extract $(if $(ANIO),--anio $(ANIO))`;
    - con `ANIO`, `extract`, `build` y `export` llevan delante `RADAR_RAW=data/prueba/raw RADAR_WAREHOUSE=data/prueba/warehouse/radar.duckdb RADAR_EXPORT=data/prueba/export`, y `build` crea esa carpeta. Van en la línea del comando para que se vean al correr. Sin `ANIO` no se pasa ninguna;
  - `.gitignore`: `.temporal-*/` y `*.parcial`, en cualquier carpeta.

- [ ] **Paso 1: escribir las pruebas que fallan.**
  - `test_extract_main.py`:
    - un año fuera de `[anio_desde, año actual]` devuelve 2 sin crear el cliente;
    - sin token avisa por `stderr` y sigue;
    - un error de la API devuelve 1, sin traza;
    - `RADAR_RAW` decide la carpeta, y `--raw` manda sobre ella;
    - el resumen trae filas, páginas, peticiones, reintentos y segundos por tabla;
    - el token no aparece en `stdout`, `stderr`, el log, los Parquet ni los manifiestos.
  - `test_pipeline.py`, que quita `ANIO` y las `RADAR_*` del entorno antes de llamar a `make`:
    - `test_make_pipeline_corre_los_tres_pasos_en_orden`: `radar.extract` sin `--anio`, luego `dbt build` y luego `radar.export.parquet`, sin ninguna `RADAR_*`;
    - `test_make_con_un_anio_trabaja_en_data_prueba`: con `ANIO=2024`, trae `--anio 2024` y los tres comandos llevan las tres carpetas de `data/prueba/`;
    - `test_un_anio_posterior_no_cambia_lo_que_lee_make_build`: con contratos sintéticos de 2024 y 2025, corre la foto completa y dbt. Dos días después corre solo 2025, en la carpeta que anuncia `make -n extract ANIO=2025`. Al repetir dbt sin `ANIO`, el mart es el mismo y conserva los dos años.
  - `test_guardas_del_repo.py`: git ignora `.temporal-x/contratos.csv` y `algo.parquet.parcial` en la raíz.
  - Exportación: `RADAR_WAREHOUSE` decide la base y `RADAR_EXPORT`, la carpeta de salida.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_extract_main.py tests/test_pipeline.py tests/test_guardas_del_repo.py`.
- [ ] **Paso 3: implementar** y pasar `test_transform.py` y `test_pipeline.py` a `extraer_foto(..., anio=2025)`.
- [ ] **Paso 4: verificar.** `make check` → en verde. `grep -rn "extract.contratos" src tests Makefile transform` → sin resultados.
- [ ] **Paso 5:** commit `feat(extract): make extract baja la foto completa`.

### Task 6: dbt con contratos sin fecha de firma

**Archivos:**
- Crear: `transform/tests/stg_secop__contratos_fecha_de_firma_convierte.sql`
- Modificar: `transform/models/staging/secop/stg_secop__contratos.sql`, `_secop__models.yml` y `_secop__sources.yml`, `transform/models/marts/mart_contratos_mensual.sql` y `_marts__models.yml`, `transform/tests/mart_contratos_mensual_concilia_con_staging.sql`, `tests/test_transform.py`

**Interfaces:**
- `stg_secop__contratos`: conserva todos los contratos. `fecha_de_firma` puede ser nula y pierde su `not_null`.
- `mart_contratos_mensual`: solo contratos con `fecha_de_firma`. Mismas columnas y tipos, así que el contrato de exportación no cambia.
- La conciliación compara el mart con los contratos firmados del staging.
- La prueba singular devuelve los contratos de la última extracción cuya fecha viene escrita y no convierte.

- [ ] **Paso 1: escribir las pruebas que fallan.**
  - `test_un_contrato_sin_firma_queda_en_staging_y_no_en_el_mart`: con la foto completa y un contrato sintético sin fecha, el build pasa, el staging tiene 4 filas y el mart suma 3 contratos.
  - `test_una_fecha_de_firma_que_no_convierte_detiene_el_build`: con `"marzo 4"`, falla `stg_secop__contratos_fecha_de_firma_convierte`.
- [ ] **Paso 2: verificar que fallan.** `uv run pytest tests/test_transform.py`.
- [ ] **Paso 3: implementar.**
- [ ] **Paso 4: verificar.** `make check` → en verde.
- [ ] **Paso 5:** commit `feat(transform): los contratos sin fecha de firma quedan fuera del mart, no del staging`.

### Task 7: Corridas reales y documentos

- [ ] **Paso 1: apartar la foto parcial de la F2.** Mover `data/raw/contratos/fecha_extraccion=2026-12-21/` a `data/prueba/raw/contratos/`. El archivo conserva su SHA-256.
- [ ] **Paso 2: primera foto completa.** `caffeinate -i make extract`, en segundo plano, fuera de las horas en que la fuente se actualiza. Guardar los cinco bloques `resultado` en el scratchpad.
- [ ] **Paso 3: `make build` y `make export`.** El build pasa. Los contratos del mart más los que no tienen firma suman las filas de contratos del manifiesto.
- [ ] **Paso 4: corrida de un año.** `make pipeline ANIO=2025` termina y escribe en `data/prueba/`. Todos los archivos de `data/raw/`, `data/warehouse/` y `data/export/` conservan su SHA-256.
- [ ] **Paso 5: corte a propósito.** Empezar otra foto completa e interrumpirla al minuto. `data/raw/` conserva los SHA-256 y no queda `.temporal-*`.
- [ ] **Paso 6: segunda foto completa, el mismo día.** Los cinco `resultado` son iguales a los del paso 2. Si `fuente.version` cambió entre las dos, se repite la primera.
- [ ] **Paso 7: buscar fugas.** Un script lee el token del entorno, lo busca en los logs, los Parquet y los manifiestos, y solo imprime si lo encontró. Los manifiestos no traen rutas ni IDs.
- [ ] **Paso 8: pruebas sin red.** Correr `make test` con la red bloqueada por el sistema (`sandbox-exec`, en el Mac) → en verde.
- [ ] **Paso 9: actualizar los documentos** con lo medido:
  - `docs/diseno_tecnico.md` §6: reintentos, contrato de esquema, versión de la fuente, manifiesto y publicación;
  - ADR-003, sección «Seguimiento (F3)»: consultas, tiempo y tamaño reales con token. La decisión no cambia;
  - `README.md`: la F3 «En curso», los dos modos de `make pipeline`, sus carpetas y sus tiempos;
  - `data/README.md`: la forma de `raw/`, el manifiesto, cuánto pesa cada foto, cómo borrar las viejas y para qué es `prueba/`;
  - `docs/bitacora.md`: el borrador de la entrada de la F3.
- [ ] **Paso 10:** `make check` en verde; commit `docs(f3): extracción de las cinco fuentes, con tiempos y tamaños medidos`.

### Task 8: Revisión independiente con Codex

- [ ] **Paso 1:** en segundo plano, `/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex exec -s read-only -C <raíz-del-repo> -o <scratchpad>/revision_f3.md "<prompt>" < /dev/null`. El prompt pide revisar `git diff main...HEAD` en busca de:
  - filas perdidas, repetidas o mezcladas en particiones, lotes, páginas y reintentos;
  - casos en que la publicación deje algo a medias;
  - fugas del token, de datos personales o de rutas en logs, errores y manifiestos;
  - pruebas que pasarían con el código roto;
  - documentos que contradicen el código e incumplimientos de este plan.
- [ ] **Paso 2:** clasificar cada hallazgo como «corregir» o «descartar con motivo».
- [ ] **Paso 3:** Codex corrige con `exec -s workspace-write`, con la prueba primero, en commits `fix(...)`. Si se queda sin cuota, te aviso y corrijo yo con el mismo método.
- [ ] **Paso 4: verificar cada corrección.** En un worktree temporal con el código anterior, la prueba nueva **falla**; en la rama, **pasa**. `make check` en verde.
- [ ] **Paso 5:** si cambió el extractor, otra corrida real con `make pipeline ANIO=2025`.

### Task 9: Tu explicación, PR y fusión

- [ ] **Paso 1 (tú):** responder con tus palabras lo de «Qué vas a poder explicar». Va a la entrada de la bitácora.
- [ ] **Paso 2: poner la rama al día.** Si el cierre de la F2 ya está en `main`, traerlo y resolver los conflictos de documentos. Si no, se sigue igual (decisión 9). Comprobar que `powerbi/README.md` siga siendo cierto con la foto completa.
- [ ] **Paso 3: abrir el PR.** `README.md` pasa la F3 a «Hecha»; `make check` en verde; `git push -u origin feat/f3-extraccion` y `gh pr create --milestone "F3 · Extracción robusta"`, con la plantilla y la evidencia: tiempos, conciliación, las dos corridas iguales y el corte a propósito.
- [ ] **Paso 4: esperar el CI** («Hooks y pruebas») en verde.
- [ ] **Paso 5: fusionar.** `gh pr merge <n> --squash --author-email 354748412+francode8@users.noreply.github.com --match-head-commit <sha>`.
- [ ] **Paso 6: verificar.** `gh api repos/francode8/radar-contratacion/commits/main --jq .commit.author.email` da el noreply, y el CI de `main` queda en verde.
- [ ] **Paso 7: limpiar y registrar.** Borrar los temporales del scratchpad y anotar en las notas de la sesión las decisiones y los menores diferidos.

## Qué vas a poder explicar

- **Paginación y por qué se ordena** (Task 3): sin un orden fijo, dos páginas pueden repetir o saltar filas.
- **Espera exponencial** (Task 2): por qué cada espera se duplica, qué errores se reintentan y cuáles no.
- **Idempotencia** (Task 4): correr dos veces el mismo día deja lo mismo, y cómo se comprueba con el SHA-256.
- **Por qué Parquet y no CSV** (Task 4).
- **Por qué foto completa y no incremental, y cuándo cambiarías** (ADR-003).
- **Pregunta de entrevista:** *¿Qué pasa si la API se cae a mitad de la descarga?* (Tasks 2 y 4).

## Qué cambió al ejecutarlo

El plan quedó como lo aprobaste. Esto es lo que se hizo distinto, y por qué:

- **También se reintenta el 202.** Socrata lo usa para decir «en proceso, repite la petición», y el cliente lo tomaba como un error definitivo.
- **El avance sale cada 30 segundos,** no cada 50 lotes. Las 13 particiones de contratos tardaban minuto y medio sin decir nada.
- **Una sola extracción a la vez por carpeta.** Lo pidió la revisión de Codex: dos corridas simultáneas podían mezclar sus tablas al publicar.
- **La foto anterior espera fuera de la carpeta temporal** mientras se publica la nueva. Así no se pierde aunque también falle la vuelta atrás.
- **Un año sin carpeta indicada va a `data/prueba/raw/`,** también si se llama a `python -m radar.extract` sin el Makefile.
- **La primera foto se bajó a las 00:48** y no después de las 04:30: las dos corridas caben antes de las 03:40, cuando se actualizan contratos y procesos.
- **Hubo una tercera foto completa,** como preveía la Task 7: la fuente actualizó `adiciones` a la 01:08, entre las dos primeras. La segunda y la tercera sí se comparan con los mismos datos.
