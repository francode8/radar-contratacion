# Radar de Contratación Pública · Diseño técnico

> **Estado:** borrador v0.1 para aprobación · 21-dic-2026
> **Documentos hermanos:** [Propuesta de valor](propuesta_de_valor.md) · [Plan de trabajo](plan_de_trabajo.md)
> Las cifras marcadas con † salen de consultas exploratorias a la API el 21-dic-2026, sin limpiar. Sirven para diseñar, no para publicar.

---

## 1. Intención

Construir un sistema reproducible que responda, con datos abiertos de SECOP II:

> **¿Cómo contratan las entidades del Atlántico y del Caribe, y qué contratos muestran patrones atípicos que merecen revisión?**

El entregable no es un tablero suelto. Es una cadena completa que otra persona puede clonar, ejecutar y auditar: extracción → base analítica → modelo dimensional → indicadores → reglas de alerta → tablero → actualización semanal.

### Subpreguntas

Cada subpregunta tiene indicadores propios y una página en el tablero.

| # | Pregunta | Se responde con |
|---|---|---|
| P1 | ¿Cuánto, qué y por qué modalidad contrata cada entidad? | Volumen, valor, mezcla de modalidades y de tipos de contrato |
| P2 | ¿Qué tanta competencia hay? | Oferentes por proceso, % de procesos competitivos con un solo oferente |
| P3 | ¿Qué tan concentrado está el gasto? | Participación del mayor proveedor y de los 5 mayores, índice HHI |
| P4 | ¿Cuánto cambian los contratos después de firmados? | Adiciones en valor y en plazo, suspensiones, cesiones |
| P5 | ¿Cuándo se contrata? | Estacionalidad, cierre de vigencia, periodos de Ley de Garantías |
| P6 | ¿Qué contratos revisar primero? | Reglas de alerta y puntaje de prioridad, cada alerta con su explicación |

---

## 2. Metas, no-metas y anti-metas

**Metas (v1.0)**
- Pipeline de punta a punta que corre con un solo comando (`make pipeline`) y se actualiza solo cada semana.
- Modelo en estrella con el grano de cada tabla escrito y probado.
- 12 indicadores y 10 reglas de alerta, versionados y explicables.
- Calidad de datos medida y visible en el tablero.
- Tablero Power BI con DAX para el Atlántico y los 8 departamentos del Caribe.
- Documentación suficiente para que un tercero entienda de dónde sale cada número.

**No-metas (quedan fuera de v1.0 a propósito)**
- Detectar o afirmar corrupción, fraude o irregularidades.
- SECOP I, Tienda Virtual del Estado (acuerdos marco) y cobertura nacional. Quedan para v2.
- Leer los documentos del expediente (pliegos, actas, PDF).
- Machine learning. Primero reglas explicables; la detección no supervisada es v2.
- Orquestadores pesados (Airflow, Dagster). Un job semanal no los justifica.

**Anti-metas (si pasa esto, el proyecto fracasa aunque funcione)**
- Que una alerta pueda leerse como acusación contra una entidad o una persona.
- Exponer datos personales: cédulas, cuentas bancarias, nombres de supervisores.
- Cifras que no cuadran con la fuente sin que nadie sepa por qué.
- Un tablero bonito sin metodología detrás.
- Un pipeline que solo funciona en tu computador.

---

## 3. Lo que ya verificamos en la fuente

| Hecho | Dato † | Implicación de diseño |
|---|---|---|
| Dataset principal | `jbjy-vk9h` *SECOP II – Contratos Electrónicos*: 95 columnas, actualización diaria | Extraer solo las ~40 columnas útiles con `$select` |
| Volumen nacional | 5.774.294 contratos | La cobertura nacional queda para v2 |
| Atlántico | 193.681 contratos · 146 entidades · 51.374 proveedores | El MVP cabe sin problema en un portátil |
| Caribe (8 departamentos) | ≈ 702.700 contratos | DuckDB lo maneja sin infraestructura adicional |
| Clave del contrato | `id_contrato` es único en el Atlántico (193.681 filas = 193.681 IDs) | Clave natural de `fct_contratos` |
| Adopción de SECOP II | Contratos del Atlántico firmados por año: 1.869 (2018) · 10.371 (2020) · 20.685 (2021) · 39.786 (2026) | El crecimiento no es que cada entidad contrate más. De 2021 a 2026, el 47 % es de entidades que no firmaban allí todos los años, casi todas recién llegadas, y el resto, de una sola entidad ([hallazgos](hallazgos_preliminares.md), 3). Las tendencias se leen desde 2021 |
| Contratación directa | 84% de los contratos del Atlántico. En 2025 (F1): 80,7% de los contratos y 42,7% del valor | De esos, el 98% son prestación de servicios. Los 584 contratos directos de 2025 que no lo son (2,3%) suman el 46,5% del valor directo. El indicador se muestra siempre segmentado ([perfilamiento](perfilamiento.md) §6) |
| Personas naturales | 87% de los contratos tienen un proveedor con cédula | Se seudonimizan en todo lo que se publique |
| Datos sensibles en la fuente | Cuenta bancaria, representante legal, supervisor, ordenador del gasto | Esas columnas no se descargan nunca |
| Calidad | 2.133 contratos sin fecha de firma · 654 con valor ≤ 0 · 31 de $100 mil millones o más (máximo: $1,57 billones) · 109.406 contratos del país con departamento "No Definido" | Capa de calidad con reglas propias y reporte |
| Modificaciones | `cb9c-h8sn` clasifica cada modificación (`Adicion en el valor`, `Reduccion en el valor`, `Suspensión`, `Cesion`…). `u8cx-r425` trae `valor_modificacion` y `dias_extendidos` | Ninguno trae departamento: se filtran por `id_contrato` |
| Competencia | `p6dx-8zbt` (procesos) trae `respuestas_al_procedimiento`. En el Atlántico, 3.086 de 9.358 procesos competitivos adjudicados (33%) tuvieron una sola respuesta | Sostiene la regla de oferente único. La F1 confirmó, con un caso, que cuenta las ofertas ([perfilamiento](perfilamiento.md) §5). Un proveedor puede hacer más de una: cuántos se presentaron lo dice `proveedores_unicos_con` (§7) |
| Enlace contrato ↔ proceso | `proceso_de_compra` (contratos) = `id_del_portafolio` (procesos). Un portafolio puede tener varios procesos, por ejemplo uno cancelado y otro seleccionado. En la F1 cruzan los 31.793 contratos de 2025; por el `id_contrato` de procesos, solo 1.595. Escoger el adjudicado deja 24 contratos ambiguos; el aviso (`noticeUID` de `urlproceso`) no deja ninguno | El cruce se hace por portafolio y, dentro de él, por aviso. Si no hay aviso y el portafolio tiene un solo proceso, se usa ese. Lo que quede ambiguo no se une y se reporta ([perfilamiento](perfilamiento.md) §4) |
| Valores (F1) | `valor_del_contrato` ya incluye las adiciones. `valor_modificacion` es el valor total del contrato en cada versión, no lo que se agrega: el de la última modificación publicada coincide con el valor del contrato en 13.819 de 14.309 contratos. En SECOP II, la página del proceso trae el valor inicial, menor que el de los datos | El valor adicionado no sale de sumar modificaciones ([perfilamiento](perfilamiento.md) §5) |
| Zona horaria (F1) | Se decide por columna. Contratos y procesos vienen en hora de Colombia. Adiciones y modificaciones vienen en UTC: el inicio de la modificación, menos 5 h, coincide con el del contrato en 14.309 de 14.309. El registro de los proveedores también viene en UTC, según la hora en que se registran (F8). `modificaciones.fecha_de_carga` no se verificó. Las páginas de SECOP II, en UTC−5, lo confirman para procesos, para el inicio, el fin y la liquidación de los contratos, y para el inicio y el fin en modificaciones; no muestran la firma ni la aprobación | El staging les resta 5 horas solo a las columnas en UTC de la lista del [diccionario](diccionario_datos.md) («Horas»). La que no se verificó no se convierte |
| Frescura (F1) | Contratos y procesos se recrean cada día: todas sus filas tienen el mismo `:created_at` y `:updated_at`. Modificaciones llega con más de un mes de retraso: el 93,5% de las adiciones de noviembre de 2026 todavía no tiene detalle | Foto completa semanal ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)) |
| API | SODA 2.1 sigue soportada. SODA3 exige token de aplicación | Usar siempre un token en el encabezado `X-App-Token` |
| Licencia | CC BY-SA 4.0, atribución a Colombia Compra Eficiente | Los datos derivados que publiquemos llevan la misma licencia y la atribución |

---

## 4. Enfoques considerados

### 4.1 Cómo se escribe la transformación

| Opción | A favor | En contra |
|---|---|---|
| **A. dbt Core + dbt-duckdb (recomendada)** | Es SQL puro con dependencias declaradas (`ref`), pruebas de calidad integradas y documentación con grafo de linaje publicable. Es lo que piden las vacantes de analytics engineering | Una herramienta más que aprender (Jinja básico, `profiles.yml`) |
| B. Scripts SQL numerados y un runner en Python | Cero dependencias nuevas, muy transparente | El orden, las pruebas y la documentación hay que construirlos a mano; menos valor en el mercado |
| C. pandas o Polars | Flexible | Esconde el SQL, que es justo lo que el proyecto quiere mostrar |

**Recomendación: A.** La exploración de la Fase 1 se hace en SQL directo sobre DuckDB; el pipeline formal, en dbt. Versiones verificadas en PyPI: dbt-core 1.12, dbt-duckdb 1.12 y duckdb 2.0, todas compatibles con Python 3.14.

### 4.2 Estrategia de carga

| Opción | A favor | En contra |
|---|---|---|
| **A. Foto completa semanal de la región (recomendada para v1)** | Simple y correcta: refleja el estado actual, incluidas correcciones y registros que la fuente retira. El Caribe completo son ~700 mil filas | Descarga más de lo estrictamente nuevo |
| B. Incremental por `ultima_actualizacion` con ventana de reproceso | Rápida, buena para escala nacional | Si la fuente no actualiza ese campo en todo cambio, se pierden cambios en silencio. Exige `MERGE` y conciliaciones |
| C. Descarga masiva del CSV nacional y filtro local | Una sola petición por dataset | Descarga gigas cada semana para usar una fracción |

**Recomendación: A**, como decidió el [ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md). Los contratos se piden por departamento. Lo demás cuelga de ellos y se pide por lotes de IDs: procesos por portafolio, adiciones y modificaciones por `id_contrato`, y proveedores por código. La descarga masiva quedó medida en la F1 (opción B del ADR) y se reconsidera en la F10, con el Caribe. La opción B queda documentada como evolución para la escala nacional; es una buena pregunta de entrevista.

### 4.3 Cómo llegan los datos a Power BI

| Opción | A favor | En contra |
|---|---|---|
| **A. Parquet de los marts publicados en GitHub Releases (elegida en el [ADR-004](decisiones/ADR-004-parquet-en-releases-para-power-bi.md))** | Power Query los lee con `Parquet.Document(Binary.Buffer(Web.Contents(...)))`. La URL es pública y estable, y el refresco en la nube no necesita gateway | Los archivos deben ser livianos: marts podados. `Binary.Buffer` carga el archivo entero en memoria. A esta escala no es problema |
| B. Conexión ODBC directa al archivo DuckDB | Sin pasos intermedios | Solo funciona en local. Para refrescar en la nube exige un gateway en Windows |
| C. MotherDuck (DuckDB en la nube) | Elegante | Otra cuenta y otro servicio que mantener |

### 4.4 Dónde corre Power BI

Power BI Desktop solo existe para Windows, y tu Mac es Apple Silicon (arm64).

| Opción | A favor | En contra |
|---|---|---|
| **A. Windows 11 ARM en una máquina virtual (Parallels, VMware Fusion o UTM)** | Todo en un mismo equipo | Licencia de Windows; Parallels es de pago (VMware Fusion y UTM son gratuitos); consume RAM |
| **B. Un PC con Windows** (propio, del trabajo o de la universidad) | Rendimiento nativo | Dos máquinas; se sincronizan por Git |
| C. Prescindir de Power BI (Evidence, Streamlit) | Todo en el Mac | Se pierde DAX, que es parte central de la propuesta |

**Recomendación: A o B**, según lo que tengas. Se decide en la Fase 0 y se prueba en la Fase 2 (corte vertical), para no descubrir el problema en la semana 8.

**Decisión (F2): B, un PC con Windows.** El Parquet le llega desde un GitHub Release ([ADR-004](decisiones/ADR-004-parquet-en-releases-para-power-bi.md)), y la guía está en [`powerbi/README.md`](../powerbi/README.md). En Windows no se hacen commits: al Mac vuelven solo las capturas y lo observado.

Publicar en Power BI Service (publicar en la web o refresco programado) requiere una cuenta de trabajo o de estudio: Microsoft no acepta correos personales como Gmail. Si no hay una, la evidencia queda en el repositorio: proyecto PBIP, PDF exportado, capturas y un video corto.

---

## 5. Arquitectura

```mermaid
flowchart LR
    subgraph F["datos.gov.co · API Socrata"]
        C["Contratos<br/>jbjy-vk9h"]
        P["Procesos<br/>p6dx-8zbt"]
        A["Adiciones<br/>cb9c-h8sn"]
        M["Modificaciones<br/>u8cx-r425"]
        V["Proveedores<br/>qmzu-gj57"]
    end
    E["Extractor Python<br/>paginación · reintentos · token"]
    R[("data/raw<br/>Parquet inmutable + manifiesto")]
    subgraph B["DuckDB + dbt"]
        S["staging<br/>tipos · limpieza"]
        I["intermediate<br/>normalización · agregados"]
        K["marts<br/>estrella · indicadores · alertas"]
        T{{"pruebas de calidad"}}
    end
    X["Parquet de marts<br/>GitHub Releases"]
    BI["Power BI<br/>modelo semántico + DAX"]
    D["Docs de dbt<br/>GitHub Pages"]
    GH["GitHub Actions<br/>CI en cada PR · cron semanal"]

    C & P & A & M & V --> E --> R --> S --> I --> K --> X --> BI
    K --> D
    T -.- S
    T -.- I
    T -.- K
    GH -.-> E
```

**Un solo comando, cuatro pasos:** `make pipeline` = extraer → mirar la frescura → `dbt build` (modelos + pruebas) → exportar los Parquet. Cada lunes GitHub corre esos mismos pasos, compara el resultado con la semana anterior y publica el release.

### Estructura del repositorio

```
radar-contratacion/
├── README.md
├── LICENSE                      # MIT para el código (los datos van con CC BY-SA 4.0)
├── Makefile                     # setup · extract · build · export · novedades · pipeline · validacion · test · docs
├── pyproject.toml · uv.lock     # dependencias fijadas con uv
├── .env.example                 # SOCRATA_APP_TOKEN=  SAL_SEUDONIMOS=
├── .pre-commit-config.yaml      # ruff, sqlfluff, detector de secretos
├── config/
│   └── alcance.yml              # departamentos, años, datasets, columnas permitidas
├── src/radar/
│   ├── extract/                 # cliente Socrata, extracción por dataset, manifiesto
│   ├── semillas/                # genera dos seeds: los nombres UNSPSC y los umbrales de R08
│   ├── sal.py                   # la sal de los seudónimos, para dbt
│   ├── calidad.py               # imprime dq_resultados
│   ├── validacion.py            # la hoja para comprobar alertas a mano, y sus conteos
│   ├── documentacion.py         # revisa la página de dbt antes de publicarla
│   ├── export/                  # marts → Parquet
│   ├── publicacion/             # compara con la semana anterior y publica el release
│   └── resumen.py               # qué falló y qué hacer, para la página de la corrida
├── transform/                   # proyecto dbt
│   ├── models/
│   │   ├── staging/secop/       # stg_secop__contratos.sql … + _sources.yml
│   │   ├── intermediate/        # int_contratos__proceso.sql, int_contratos__calidad.sql …
│   │   └── marts/
│   │       ├── core/            # dim_*, fct_contratos, fct_modificaciones
│   │       ├── indicadores/     # ind_entidad_anual, ind_proceso y sus dos pasos intermedios
│   │       └── alertas/         # una regla por modelo, su puntaje, fct_alertas, dim_regla
│   ├── seeds/                   # reglas, modalidades, causales, plazos, SMMLV, IPC, festivos, Ley de Garantías, UNSPSC
│   ├── tests/                   # pruebas singulares: conciliaciones, rangos
│   └── macros/
├── powerbi/                     # proyecto PBIP: modelo en TMDL + reporte
├── notebooks/                   # exploración (no producción)
├── tests/                       # pytest + fixtures sin datos personales
├── docs/                        # diseño, plan, propuesta, diccionario, ADRs, bitácora
└── .github/
    ├── workflows/               # ci.yml · actualizacion_semanal.yml · docs.yml
    ├── pull_request_template.md
    └── ISSUE_TEMPLATE/

data/  ← ignorado por Git: raw/ · warehouse/radar.duckdb · export/ · docs/
```

---

## 6. Extracción

### Fuentes

| Dataset | ID | Para qué | Cómo se filtra |
|---|---|---|---|
| Contratos electrónicos | `jbjy-vk9h` | Hecho principal | `departamento IN (...)` |
| Procesos de contratación | `p6dx-8zbt` | Oferentes, precio base, fechas de publicación y cierre | Por el portafolio de los contratos (`id_del_portafolio`), no por año de publicación: un contrato de 2025 puede venir de un proceso de 2022 ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)) |
| Adiciones | `cb9c-h8sn` | Tipo de cada modificación | Por `id_contrato` ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)) |
| Modificaciones a contratos | `u8cx-r425` | Valor total y días del contrato en cada versión | Por `id_contrato` ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)) |
| Proveedores registrados | `qmzu-gj57` | Fecha de registro, tipo de empresa, pyme | Por el código del proveedor de los contratos (`codigo`): cruza con el 97,6% de los contratos ([perfilamiento](perfilamiento.md) §4) |

Las referencias que no vienen de SECOP II se cargan como *seeds* de dbt: SMMLV por año (decretos), IPC del DANE (pesos constantes), festivos (generados una vez con la librería `holidays`; una prueba los vuelve a calcular desde la ley), mapas de modalidades y de fases, periodos de Ley de Garantías, reglas de calidad y nombres UNSPSC (clase, familia y grupo). Los nombres UNSPSC salen de SECOP I, que tiene licencia abierta, porque el catálogo original del PNUD no autoriza a redistribuirlo. SECOP I no trae el nombre del segmento, pero sí el del grupo («Servicios»). De dónde sale cada seed y cuándo se actualiza: [calidad de los datos](calidad_datos.md).

Valores exactos del campo `departamento` para el Caribe: `Atlántico`, `Bolívar`, `Cesar`, `Córdoba`, `La Guajira`, `Magdalena`, `Sucre`, `San Andrés, Providencia y Santa Catalina`.

### Reglas del extractor

- **Configuración, no código:** `config/alcance.yml` define departamentos, años y la lista blanca de columnas, cada una con su tipo en la fuente. Pasar del Atlántico al Caribe es cambiar una línea.
- **Paginación estable:** páginas de 50.000 filas con `$limit` y `$offset`, siempre con `$order=:id`, el identificador de fila de Socrata. Sin orden, las páginas pueden repetir o saltar filas.
- **Lotes:** lo que cuelga del contrato se pide con `$where=<columna> in (...)` en lotes de 300 IDs. Con 1.000 la URL pasa el límite y la API responde 414 ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)).
- **Foto completa:** cada semana se baja todo el alcance. La fuente no trae una marca confiable de lo que cambió ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)).
- **Reintentos:** solo ante lo que puede ser pasajero: 202 («en proceso»), 429, 500, 502, 503, 504, errores de red, tiempos agotados y respuestas cortadas o dañadas. Son hasta siete intentos, con esperas de 2, 4, 8, 16, 32 y 60 segundos, o más, hasta 120, si la API lo pide con `Retry-After`. Un 400, 401, 403, 404 o 414 falla de una vez, porque repetirlo da lo mismo. Son unas 30 líneas propias (`radar.extract.reintentos`), sin `tenacity`: se leen, se explican y evitan una dependencia.
- **Token:** `X-App-Token` desde la variable de entorno `SOCRATA_APP_TOKEN` (`.env` en local, *secret* en GitHub). Nunca en el código.
- **Contrato de esquema:** antes de pedir datos, los nombres y tipos de la lista blanca se comparan con los que publica cada dataset. Si falta una columna de las que pedimos, o cambió de nombre o de tipo, la extracción falla y dice cuál. Una columna nueva no la detiene: `$select` no la pide, así que no entra al radar.
- **Una sola versión de la fuente por tabla:** cada respuesta dice de cuándo son los datos (`X-SODA2-Secondary-Last-Modified`). Si cambian mientras se baja una tabla, la extracción falla: mezclar páginas de dos versiones puede repetir o perder filas.
- **Conciliación:** cada partición y cada lote se comparan con el `count(*)` de su mismo filtro en la API. Los contratos se parten por departamento y año, más una partición para los que no tienen `fecha_de_firma`, y la suma de las particiones se compara con el total del departamento. Si algo no cuadra, falla ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)).
- **Salida:** `data/raw/<dataset>/fecha_extraccion=AAAA-MM-DD/<dataset>.parquet`, de solo texto, y a su lado un `_manifiesto.json`. El manifiesto dice qué se bajó (filas, columnas, tamaño y SHA-256), de qué versión de la fuente, cuánto costó (segundos, consultas y reintentos) y con qué versión del código.
- **Todo o nada:** las cinco tablas se bajan y se comprueban en una carpeta temporal dentro de `raw/`. Solo cuando están completas, cada una reemplaza su partición del día. Si algo falla, también a mitad del reemplazo, vuelve la foto anterior. Un bloqueo de la carpeta impide dos extracciones a la vez, que podrían mezclar sus tablas.
- **Idempotencia:** correr dos veces el mismo día reescribe solo la partición de ese día. Las filas se ordenan antes de escribirlas: con los mismos datos, el Parquet sale idéntico byte a byte.
- **Dos modos:** `make pipeline` trabaja con la foto completa, en `data/`. `make pipeline ANIO=2025` es una prueba rápida con los contratos firmados ese año y lo que cuelga de ellos, aparte, en `data/prueba/`. dbt lee la fecha más reciente, así que una prueba en la misma carpeta taparía la foto completa. Como segundo seguro, el extractor se niega a hacerlo.

---

## 7. Modelo dimensional

### Capas de dbt

| Capa | Prefijo | Qué hace | Se materializa como |
|---|---|---|---|
| staging | `stg_secop__*` | 1 a 1 con la fuente: tipos, nombres, relleno (`"No Definido"`, `"No Provisto"`, `"Sin Descripción"`) → NULL, espacios, NIT normalizado. Solo quita los proveedores repetidos, y los cuenta | vista |
| intermediate | `int_*` | Resuelve una pregunta sobre cada contrato: de qué proceso salió, qué problemas de calidad trae, quién es su proveedor y si puede mostrar su nombre, qué modificaciones valen, y cuánto valía y duraba al firmarse. No se publica. Los de los indicadores y los de las alertas están en `marts/`, junto a las tablas que arman, porque leen dimensiones o hechos | tabla |
| marts | `dim_*`, `fct_*`, `ind_*`, `mart_*`, `dq_resultados` | Estrella, indicadores, alertas y conteos de calidad, listos para BI | tabla |

Convenciones: nombres en `snake_case` y en español; claves `*_key`; fechas `fecha_*`; montos `valor_*` en pesos corrientes y `valor_*_constante` en pesos de diciembre de 2025, con el IPC del DANE.

### El grano de cada tabla

Es la decisión más importante del modelo: dice qué representa una fila.

| Tabla | Una fila es… | Clave | Filas |
|---|---|---|---:|
| `fct_contratos` | un contrato, también si no se ha firmado | `id_contrato` | 193.681 |
| `fct_modificaciones` | una modificación publicada de un contrato | `identificador_modificacion` | 136.305 |
| `dim_entidad` | una entidad compradora: su NIT y su código | `entidad_key` | 149 |
| `dim_proveedor` | un proveedor: su documento o, si no trae uno válido, su código | `proveedor_key` | 51.455 |
| `dim_fecha` | un día del calendario, de 2015 a 2027 | `fecha_key` | 4.750 |
| `dim_modalidad` | una modalidad tal como aparece en la fuente, con su grupo | `modalidad_key` | 14 |
| `dim_categoria` | una clase UNSPSC, con su familia y su grupo | `categoria_key` | 1.092 |
| `ind_entidad_anual` | una medida de una entidad, en un año y un ámbito | entidad + año + ámbito + medida | 42.985 |
| `ind_proceso` | un proceso competitivo que terminó en contrato | `id_del_proceso` | 9.563 |
| `fct_alertas` | una regla activada en un contrato firmado con una empresa | `id_contrato` + `regla_key` | 7.476 |
| `dim_regla` | una versión de una regla de alerta | `regla_key` | 10 |

Son las filas de la foto del 22-dic-2026. Las de cada dimensión incluyen la de «Sin información», y las de `dim_fecha`, dos que no son un día.

### Diagrama

```mermaid
erDiagram
    dim_entidad ||--o{ fct_contratos : "contrata"
    dim_proveedor ||--o{ fct_contratos : "es contratista"
    dim_modalidad ||--o{ fct_contratos : "clasifica"
    dim_categoria ||--o{ fct_contratos : "clasifica"
    dim_fecha ||--o{ fct_contratos : "firma (activa), inicio y fin (inactivas)"
    fct_contratos ||--o{ fct_modificaciones : "tiene"
    dim_fecha ||--o{ fct_modificaciones : "aprobación (inactiva)"
    dim_entidad ||--o{ ind_entidad_anual : "se mide en"
    dim_fecha ||--o{ ind_entidad_anual : "año"
    dim_entidad ||--o{ ind_proceso : "publica"
    dim_modalidad ||--o{ ind_proceso : "clasifica"
    dim_fecha ||--o{ ind_proceso : "publicación"
    fct_contratos ||--o{ fct_alertas : "activa"
    dim_regla ||--o{ fct_alertas : "define"

    fct_contratos {
        string id_contrato PK
        string url_proceso
        string entidad_key FK
        string proveedor_key FK
        string modalidad_key FK
        string categoria_key FK
        int fecha_firma_key FK
        int fecha_inicio_key FK
        int fecha_fin_key FK
        string estado_contrato
        string tipo_de_contrato
        bool es_prestacion_servicios
        decimal valor_contrato
        decimal valor_contrato_constante
        bool valor_extremo
        decimal valor_inicial_estimado
        string metodo_valor_inicial
        decimal valor_adicionado
        decimal valor_pagado
        int plazo_inicial_dias
        string metodo_plazo_inicial
        int dias_adicionados
        int n_modificaciones
        int n_oferentes
        int puntaje_alerta
        string prioridad
        int reglas_aplicables
        int reglas_evaluadas
    }
    fct_alertas {
        string id_contrato FK
        string regla_key FK
        double valor_observado
        double umbral
        string explicacion
    }
    dim_regla {
        string regla_key PK
        string regla
        int version
        bool vigente
        string nombre
        string familia
        int peso
        double umbral
        string fuente
    }
    fct_modificaciones {
        string identificador_modificacion PK
        string id_contrato FK
        int fecha_aprobacion_key FK
        int orden
        string tipo
        decimal valor_version
        decimal valor_anterior
        decimal cambio_valor
        int dias_extendidos
        date fecha_fin_version
    }
    ind_entidad_anual {
        string entidad_key FK
        int fecha_anio_key FK
        string ambito
        string medida
        decimal numerador
        decimal denominador
        double valor
        int n_base
        int n_total
        string nota
    }
    ind_proceso {
        string id_del_proceso PK
        string entidad_key FK
        string modalidad_key FK
        int fecha_publicacion_key FK
        int ventana_dias
        int n_oferentes
    }
    dim_entidad {
        string entidad_key PK
        string nit_entidad
        string codigo_entidad
        string nombre_entidad
        string departamento
        string orden
    }
    dim_proveedor {
        string proveedor_key PK
        string proveedor_nombre_publico
        string tipo_proveedor
        bool protegido
    }
    dim_modalidad {
        string modalidad_key PK
        string modalidad
        string grupo_modalidad
    }
    dim_categoria {
        string categoria_key PK
        string clase
        string nombre_clase
        string nombre_familia
        string nombre_grupo
    }
    dim_fecha {
        int fecha_key PK
        date fecha
        bool es_festivo
        bool es_dia_habil
        bool es_cierre_vigencia
        bool ley_garantias_directa
    }
```

Los hechos también traen sus fechas como fecha, y no solo como clave. La lista completa de columnas, con su descripción, está en [`_core__models.yml`](../transform/models/marts/core/_core__models.yml), en [`_indicadores__models.yml`](../transform/models/marts/indicadores/_indicadores__models.yml), en [`_alertas__models.yml`](../transform/models/marts/alertas/_alertas__models.yml) y en la página que arma `make docs`.

### Cómo rastrear un número hasta la fuente

El mart mensual dice que en marzo de 2025 se firmaron 8 contratos de «Licitación pública Obra Publica» por $330.297.462.877,32. Para ver de dónde sale, abre `data/warehouse/radar.duckdb` con cualquier cliente de DuckDB, desde la carpeta del proyecto:

```sql
-- 1. Los contratos que suma ese número, en la estrella.
select id_contrato, valor_contrato, url_proceso
from fct_contratos
inner join dim_modalidad using (modalidad_key)
inner join dim_fecha on fecha_firma_key = fecha_key
where anio = 2025 and mes = 3 and modalidad = 'Licitación pública Obra Publica';

-- 2. Uno de ellos, tal como lo respondió la API. Allí todo es texto.
select id_contrato, fecha_de_firma, valor_del_contrato, ultima_actualizacion
from read_parquet('data/raw/contratos/fecha_extraccion=2026-12-22/contratos.parquet')
where id_contrato = 'CO1.PCCNTR.…';
```

El `_manifiesto.json` de esa misma carpeta dice de qué versión de la fuente salió el archivo y con cuántas filas. `url_proceso` abre el proceso en SECOP II.

No hace falta revisar uno por uno. En cada corrida, estas pruebas detienen el build si algo no vuelve a la fuente:

- `fct_contratos_vuelve_a_la_fuente` y `fct_modificaciones_vuelve_a_la_fuente`: no falta, sobra ni se repite ninguna fila, y cada columna que viene de la fuente dice lo mismo que el staging. El proveedor, las estimaciones, la prioridad y el orden de las versiones los calcula un modelo intermedio, y se comparan con él: eso prueba que llegan bien, no que la estimación acierte.
- `dim_entidad_vuelve_a_la_fuente`: cada dato de una entidad lo trae alguno de sus contratos.
- `mart_contratos_mensual_concilia_con_staging` y `mart_contratos_mensual_sale_de_la_estrella`: el mart mensual da lo mismo por los dos caminos, grupo por grupo.
- `ind_entidad_anual_cuadra`: en cada entidad, año y ámbito, los indicadores suman los mismos contratos y el mismo valor que la estrella, y los mismos procesos y oferentes que `ind_proceso`. Ninguna medida falta.
- `prioridad_sale_de_sus_alertas`: el puntaje y la prioridad de cada contrato firmado salen de las reglas que tiene activas, ni una más ni una menos.
- `exclusiones_contadas`: el staging tiene las filas de la fuente, menos las que cuenta una regla.

Un paso antes, `make extract` compara cada consulta con el conteo de la API.

### Decisiones de modelado

- **Claves.** Cada dimensión lleva una clave sustituta: un hash de su clave natural o, en `dim_fecha`, el día como número (`20261222`). No cambia de un build a otro, y así se puede comparar una semana con la anterior. Los hechos no la necesitan: `id_contrato` e `identificador_modificacion` ya son únicos, estables y públicos.
- **Miembro desconocido.** Lo que falta apunta a la fila `-1`, «Sin información», para no perder hechos al relacionar. `dim_fecha` tiene además la `-2`, «Fuera del calendario»: hoy van ahí 289 contratos que terminan después de 2027 y uno que empieza en 2007 ([calidad](calidad_datos.md), N15). El contrato conserva su fecha real. El calendario no se amplía más allá de los festivos que se conocen; si N15 pasa del 1 %, el build se detiene.
- **Fechas con rol.** Un contrato tiene fecha de firma, de inicio y de fin. En Power BI la relación activa es la de firma; las demás quedan inactivas y se usan con `USERELATIONSHIP` ([guía](../powerbi/README.md)).
- **Historial.** Dimensiones tipo 1 (se sobrescriben): si un proveedor cambia de nombre, queda el de su contrato firmado más reciente. De una entidad queda el último dato que se conoce en cada columna, y `entidades_sin_cambios` avisa si alguno cambió. El historial de los contratos no se guarda con SCD tipo 2: cada semana se compara con el release anterior y se generan las **novedades de la semana**: contratos y modificaciones nuevos, cambios de estado y lo que ya no aparece ([ADR-006](decisiones/ADR-006-publicacion-semanal.md)).
- **Proveedores.** El mismo proveedor aparece con nombres escritos distinto, y a veces con cédula y con NIT. Lo identifica su documento normalizado, sin el tipo. Quién muestra su nombre lo decide el [ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md).
- **Valor inicial.** La fuente no lo trae: `valor_del_contrato` ya incluye las adiciones, y `valor_modificacion` es el valor total en cada versión ([perfilamiento](perfilamiento.md) §5). `int_contratos__inicial` lo estima y dice cómo:

  | `metodo_valor_inicial` | Cuándo | Contratos |
  |---|---|---:|
  | `sin cambios` | No tiene modificaciones publicadas, días adicionados ni adiciones pendientes: es el valor actual | 100.603 |
  | `primera versión` | Su primera modificación lo suspendió, lo reactivó o lo concluyó. Eso casi nunca cambia el valor (1 de 21.414 versiones posteriores): es el de esa versión | 24.756 |
  | `adjudicado` | Su proceso tiene un solo contrato y trae el valor adjudicado | 6.467 |
  | `precio base` | Su proceso tiene un solo contrato y solo sirve el precio base | 36.626 |
  | nulo | No se puede estimar; casi siempre, porque el proceso tiene varios contratos (N16) | 25.229 |

  Salvo `sin cambios`, todos son estimaciones. Donde el valor inicial se conoce (los dos primeros), el adjudicado acierta en el 99 % y el precio base en el 98 %; en los contratos que usan esos precios no hay con qué comprobarlo. Un precio a diez veces o más de lo que valía el contrato no se usa: son 72, y los cuenta la regla N18. Con los 42 que están por encima aparecían 2,85 billones de pesos en reducciones que no son creíbles. Tampoco se usa si el proceso dice que es de otro contrato. `valor_adicionado` es `valor_contrato` menos `valor_inicial_estimado`, nunca la suma de las modificaciones.

  La primera versión no sirve, ni para el valor ni para el plazo, si antes se registró una adición de la que falta el detalle: ya puede traer ese otro cambio, y no se sabe cuál fue. Pasa en 44 contratos. Por lo mismo, en `fct_modificaciones` quedan sin `cambio_valor` todas las versiones aprobadas después de una adición así: son 59.
- **Plazo inicial.** Va del inicio al fin que tenía el contrato al firmarse: el de su primera versión publicada, menos sus días si es una modificación general. Las demás también traen días a veces, pero no mueven el fin: solo lo hicieron 3 de 1.555. El plazo se conoce en 186.014 contratos (96 %); el resto queda nulo (N17). `dias_adicionados` es el fin actual menos el inicial. No es la columna de la fuente que se llama igual: esa solo trae los días de la última modificación, y en 10.104 contratos dice cero aunque el fin se corrió. Queda nulo si no se conoce el fin que tenía o si, según esos días, habría terminado antes de empezar (197 contratos).
- **Modificaciones válidas.** `fct_modificaciones` trae solo las publicadas. Las otras 22.117 están canceladas, rechazadas o en trámite, y las cuenta la regla E02 ([calidad](calidad_datos.md)). La fecha de aprobación no sirve para separarlas: 18.605 de ellas la traen (N06).
- **Oferentes.** `n_oferentes` cuenta los proveedores distintos que respondieron (`proveedores_unicos_con`), no las respuestas: difieren en 122 contratos. Si esa columna dice cero pero hubo respuestas, usa el número de respuestas. Queda nulo cuando la fuente dice cero en una modalidad sin competencia: ahí el cero no significa que nadie se presentó.
- **Proceso del contrato.** Cada contrato se une al proceso de su portafolio que comparte su aviso (`noticeUID` de `urlproceso`). Si ninguno lo comparte y el portafolio tiene un solo proceso, se une a ese. Lo que quede ambiguo no se une y se cuenta en el reporte de calidad. En la foto completa de la F4, 41 de 193.681 contratos quedan sin proceso y ninguno queda ambiguo ([calidad](calidad_datos.md), N07).
- **Pesos constantes.** `valor_contrato_constante` es el valor × el índice de diciembre de 2025 ÷ el del mes de la firma. El mes base es fijo: si se moviera solo, todas las cifras publicadas cambiarían cada semana. Un mes que todavía no tiene índice usa el último publicado, y el indicador lo dice («IPC provisional»).
- **Valor extremo.** `valor_extremo` es la regla Q05 ([calidad](calidad_datos.md)). El contrato queda en el hecho, y los indicadores se calculan con y sin los extremos.
- **Alertas.** Las reglas leen `int_contratos__hechos`, y `fct_contratos` les suma lo que dicen. En un contrato con un proveedor protegido, `prioridad` es «Solo en cifras» y las otras tres columnas van vacías, tenga alertas o no: con un vacío solo donde las hay, el vacío las señalaría ([ADR-007](decisiones/ADR-007-que-alertas-se-publican.md)).
- **Zona horaria.** Se decide por columna. El staging pasa a hora de Colombia (UTC−5) las fechas de adiciones, modificaciones y proveedores que vienen en UTC, según la lista del [diccionario](diccionario_datos.md) («Horas»). Así se pueden comparar con las del contrato. `modificaciones.fecha_de_carga` no se convierte hasta verificar su zona horaria.

---

## 8. Indicadores

Se calculan en SQL al grano correcto (tablas `ind_*`). Power BI los muestra y agrega solo donde tiene sentido. La ficha de cada uno, con sus límites y un ejemplo comprobado desde el crudo, está en [Los indicadores](indicadores.md).

| Código | Indicador | Cálculo | Grano | Cuidado al interpretar |
|---|---|---|---|---|
| I01 | Contratos y valor | Conteo y suma de valor, en pesos corrientes y constantes | entidad × año | Unos pocos extremos pesan mucho: leerlo también sin ellos. Un valor negativo sumaría cero. Entrar a SECOP II no es contratar más |
| I02 | Peso de la contratación directa | Valor (y número) en modalidades directas ÷ total | entidad × año | Mostrar siempre con y sin prestación de servicios |
| I03 | Peso del régimen especial | Igual que I02, para régimen especial | entidad × año | Hospitales (ESE), universidades y empresas de servicios públicos operan legítimamente bajo este régimen |
| I04 | Competencia | Promedio de oferentes y % de procesos con un solo oferente | entidad × año | Solo procesos competitivos que terminaron en contrato. Por modalidad se calcula desde `ind_proceso`: partido, apenas 84 de 904 casillas llegan a 30 procesos |
| I05 | Concentración top-k | Participación del mayor proveedor y de los 5 mayores en el valor | entidad × año | Con pocos contratos la concentración es alta por construcción: exigir un mínimo de contratos. Un consorcio cuenta como otro proveedor |
| I06 | HHI | Σ (participación de cada proveedor, en %)², de 0 a 10.000 | entidad × año | Calcular con y sin prestación de servicios. No hay una norma para las compras de una entidad: se compara con la mediana del Atlántico o con ella misma en otros años |
| I07 | Adiciones en valor | % de contratos con adición; Σ lo que subió ÷ Σ valor inicial y, aparte, Σ lo que bajó ÷ Σ valor inicial | entidad × año | El valor inicial es una estimación y falta en el 13% de los contratos (§7): decir siempre sobre cuántos se calcula |
| I08 | Extensiones de plazo | % de contratos con días adicionados; días adicionados ÷ plazo inicial | entidad × año | Usar los días de `fct_contratos`, no los de la fuente (§7): el plazo creció en 34.485 contratos (18%), y la fuente solo lo dice en 24.381 de ellos |
| I09 | Ventana de ofertas | Días de calendario entre la publicación y el cierre de ofertas | proceso | Comparar solo dentro de la misma modalidad |
| I10 | Estacionalidad | % de los contratos y del valor firmados en diciembre, y en los 30 días antes de que se restrinja la contratación directa | entidad × año | Contratar al cierre de la vigencia es frecuente por ejecución presupuestal |
| I11 | Ejecución financiera | Valor pagado ÷ valor facturado | No se publica | El 23,4 % de los contratos no tiene nada facturado: por entidad diría quién registra sus pagos, no quién paga |
| I12 | Exposición a alertas | % de los contratos competitivos y, aparte, % de los directos en prioridad Alta | entidad × año | Dice por dónde empezar a revisar, no qué entidad contrata peor. La casilla que casi señala a una persona se tapa |

**Cómo quedaron:**

- **Una tabla larga.** Cada medida ocupa una fila de `ind_entidad_anual`, con su numerador, su denominador, sobre cuántos contratos se calculó y una nota. En una tabla ancha, un vacío no dice si faltan contratos, si el año no ha terminado o si no hubo restricción. A cambio, la columna `valor` mezcla pesos y porcentajes, y nunca se suma. En la F8, I12 entró como filas nuevas, sin cambiar las columnas.
- **Cuatro ámbitos con la misma fórmula:** todos los contratos, sin prestación de servicios, sin extremos y sin los dos. I04, que cuenta procesos, e I12 solo usan el primero.
- **Mínimo 30** contratos, o procesos, en la base de cada medida. Con menos, la fila sigue y la nota dice por qué no muestra el valor. En «Todos» quedan 303 de 562 casillas, con el 99 % de los contratos.
- **Cero oferentes es un dato que falta:** si hubo contrato, alguien se presentó. Lo cuenta la regla N19.

---

## 9. Reglas de alerta

La ficha de cada una, con su norma, sus explicaciones legítimas y la consulta para repetirla desde el crudo, está en [Las alertas](alertas.md).

### Principios

1. Cada regla responde en una frase: *¿por qué este contrato merece una segunda mirada?*
2. El umbral sale de la norma, si la norma da uno. Si no, es un criterio del proyecto, y la ficha lo dice.
3. Las reglas viven en el seed `reglas_alerta.csv` (nombre, familia, peso, umbral, versión y fuente). Los umbrales no se mueven solos: cambiar uno es un PR y otra versión de la regla (`R01-1` pasa a `R01-2`).
4. Una regla está activa, inactiva, no es evaluable o no aplica. «No evaluable» nunca se cuenta como «sin alerta».
5. Cada activación guarda su evidencia: el valor observado, el umbral y la frase que lo explica.
6. Hay dos clases. Las de **patrón contractual** suman al puntaje. Las de **calidad de datos** se reportan aparte, y no lo suben.

### Reglas de patrón contractual (versión 1)

| ID | Familia | Se activa si | A quién no le aplica | Peso | Explicaciones posibles |
|---|---|---|---|---:|---|
| R01 | Cambios | Sus aumentos de valor suman 40 % o más de lo que valía, en salarios mínimos. El tope es 50 % (art. 40, Ley 80 de 1993) | Régimen especial, interventoría | 3 | Cantidades de obra que solo se conocen al ejecutar; excepciones legales |
| R02 | Cambios | Su plazo creció 50 % o más, y 30 días o más | | 2 | Suspensiones justificadas |
| R03 | Competencia | Se presentó un solo oferente | Contratación directa y régimen especial | 2 | Mercados pequeños o muy especializados |
| R04 | Competencia | Hubo menos días hábiles para ofertar que el mínimo general de su modalidad | Contratación directa y régimen especial | 3 | Compras en grandes almacenes; fechas mal escritas |
| R05 | Competencia | Es directo y se firmó por más de 1.000 salarios mínimos | Causales en las que no hay con quién competir, como convenios y arriendos | 3 | Un servicio que solo ofrece un proveedor; urgencia manifiesta |
| R06 | Competencia | La entidad firmó 3 procesos o más con el mismo proveedor y la misma familia de productos en 30 días | Régimen especial, servicios directos y las causales de R05 | 3 | Compras distintas de la misma familia; sedes que compran por su cuenta |
| R07 | Proveedor | La empresa se registró menos de 30 días antes de firmar por más de 1.000 salarios mínimos | Proveedores protegidos | 2 | Una empresa con experiencia que entra a SECOP II |
| R08 | Valor | Vale mucho más que los contratos parecidos: z robusto mayor que 3,5 | | 2 | Un contrato de varios años; un cero de más |
| R09 | Pago | El pago adelantado es el 40 % del valor o más. El tope es 50 % (art. 40, Ley 80 de 1993) | Régimen especial | 2 | Equipos por encargo |
| R10 | Calendario | Se firmó un sábado, un domingo o un festivo | | 0 | Firmar en línea un sábado es corriente. Se mide y no suma |

La calibración cambió casi todas frente a la primera versión de este diseño. Qué cambió en cada una y por qué está en el [plan de la F8](planes/2026-12-23-f8-reglas.md#las-reglas-qué-cambia-frente-al-diseño).

### Reglas de calidad de datos

| ID | Regla |
|---|---|
| Q01 | Fecha de fin anterior a la fecha de inicio |
| Q02 | Valor del contrato ≤ 0 |
| Q03 | Sin fecha de firma en un estado que debería tenerla |
| Q04 | Departamento o modalidad "No Definido" |
| Q05 | Valor extremo (≥ $100 mil millones o > percentil 99,9): verificar contra SECOP |
| Q06 | Proveedor sin documento válido |

### Puntaje y prioridad

- **Puntaje:** de cada familia suma solo la regla que más pesa. Alargar un contrato y subirle el valor suele ser un mismo hecho, y no dos. Va de 0 a 12.
- **Prioridad:** Alta, 4 puntos o más, que solo se alcanzan con señales de dos familias · Media, 3 · Baja, 1 o 2.
- **Capacidad:** en 2025 quedaron en Alta 18 contratos al mes, y 38 en el mes más alto. Caben en los 50 que un analista alcanza a revisar.
- **Qué se publica:** las alertas de los contratos con empresas, una por una. Las de personas, consorcios y proveedores sin clasificar solo cuentan en las cifras de cada entidad (I12). Es el [ADR-007](decisiones/ADR-007-que-alertas-se-publican.md).
- **Validación:** 80 contratos a mano en SECOP II, 40 en prioridad Alta y 40 sin alerta, sin saber cuál es cuál. Cómo se hizo y qué dio está en la [validación de las alertas](validacion_alertas.md). Confirmar el patrón no es confirmar una irregularidad.

Las normas (Ley 80 de 1993, Ley 1150 de 2007, Ley 1474 de 2011, Decreto 1082 de 2015) se leyeron en su texto oficial, y cada ficha las enlaza. No las revisó un experto.

---

## 10. Calidad de datos

| Capa | Prueba | Si falla | Herramienta |
|---|---|---|---|
| Extracción | Conteo en la API = filas escritas | Detiene | Python |
| Extracción | Esquema esperado (columnas y tipos) | Detiene | Python |
| Fuente | Lo que viene escrito convierte a su tipo, en cada columna con tipo y en el NIT de la entidad | Detiene | prueba genérica `convierte` |
| Fuente | Las cinco tablas son de la misma fecha de extracción | Detiene | prueba singular |
| Staging | La clave de cada tabla es única y no nula; cada adición y cada modificación tiene su contrato | Detiene | dbt `unique`, `not_null`, `relationships` |
| Staging | Modalidad, estado, tipo de documento, fase y clase UNSPSC dentro de lo conocido | Avisa: un valor nuevo obliga a revisar el mapeo | dbt `accepted_values`, `relationships` |
| Staging | Valor > 0; fechas entre 2015 y la foto + 10 años | Avisa | pruebas singulares |
| Seudónimos | Hay una sal de 32 caracteres o más. Si falta, no se construye nada | Detiene, antes de empezar | Python (`radar.sal`) |
| Fuente a mart | Cada fila de la fuente está en el mart, o una regla la cuenta como excluida | Detiene | prueba singular `exclusiones_contadas` |
| Reglas | Ningún problema conocido pasa su tope | Detiene: algo cambió en la fuente | prueba singular `dq_resultados_bajo_su_tope` |
| Mart publicable | Departamento de la región y modalidad con grupo | Detiene, antes de exportar | dbt `accepted_values`, `relationships` |
| Estrella | Cada clave de un hecho está en su dimensión | Detiene | dbt `relationships` |
| Estrella | Cada contrato y cada modificación dicen lo mismo que el staging, sin que falte ni sobre ninguno | Detiene | pruebas singulares `fct_*_vuelve_a_la_fuente` |
| Estrella | El mart mensual sale igual desde el staging y desde la estrella | Detiene | pruebas singulares `mart_contratos_mensual_*` |
| Estrella | Ninguna entidad cambia de NIT, nombre, departamento, ciudad, orden, sector ni rama | Avisa | prueba singular `entidades_sin_cambios` |
| Indicadores | Hay una fila por entidad, año, ámbito y medida, y suma lo mismo que la estrella | Detiene | pruebas singulares `ind_entidad_anual_grano_unico` y `_cuadra` |
| Indicadores | Un valor se muestra con 30 contratos o más y sale de su numerador y su denominador; uno vacío trae su nota | Detiene | prueba singular `ind_entidad_anual_se_explica` |
| Indicadores | Las participaciones van de 0 a 1 y las de los proveedores suman 1; el HHI va de 0 a 10.000 | Detiene | prueba genérica `entre` y singular `participaciones_suman_uno` |
| Indicadores | Los procesos competitivos con contrato están todos, una vez cada uno, y ninguno con un contrato firmado trae una modalidad nueva | Detiene | prueba singular `ind_proceso_esta_completo` y dbt `unique` |
| Indicadores | El seed `ipc` trae cada mes que el DANE ya debió publicar | Avisa | prueba singular `ipc_al_dia` |
| Exportación | Cada Parquet trae solo sus columnas, con su tipo, y es idéntico a su tabla | Detiene: no se publica ninguno | Python (`make export`) |
| Exportación | Ninguna celda de texto es el nombre o el documento de una persona protegida | Detiene: no se publica ninguno | Python (`make export`) |
| Exportación | La explicación de una alerta es una de las frases fijas de las reglas, y solo cambian los números | Detiene: no se publica ninguno | Python (`make export`) |
| Publicación | Los contratos que ya estaban conservan la clave de su proveedor, salvo un 1 % | Detiene: es otra sal | Python (`make novedades`) |
| Publicación | No desaparece más del 1 % de los contratos ni de las modificaciones | Detiene: la fuente respondió a medias | Python (`make novedades`) |
| Publicación | Todos los archivos son de la misma foto, más nueva que la publicada, y llegan iguales a GitHub (SHA-256) | Detiene: no se publica ninguno | Python (`radar.publicacion`) |
| Documentación | La página no trae la sal ni rutas del equipo | Detiene | Python (`make docs`) |
| Alertas | Cada alerta trae su valor, su umbral y su frase, y lleva a su contrato y a su regla | Detiene | prueba singular `alertas_se_explican` y dbt `relationships` |
| Alertas | El puntaje y la prioridad salen de las reglas activas | Detiene | prueba singular `prioridad_sale_de_sus_alertas` |
| Alertas | Ninguna es de un proveedor protegido, ni se deduce de las cifras de su entidad | Detiene | pruebas singulares `alertas_sin_protegidos` e `ind_entidad_anual_protege` |
| Alertas | Los seeds `smmlv` y `umbrales_valor` están al día | Avisa | pruebas singulares `smmlv_al_dia` y `umbrales_valor_al_dia` |
| Alertas | Los contratos en prioridad Alta no cambian más de 30 % de una semana a otra | Avisa | Python (`make novedades`) |
| Frescura | La fecha más reciente de cada tabla tiene menos de 10 días | Avisa | dbt `source freshness` (`make frescura`) |

Los resultados se guardan en una tabla `dq_resultados`, con una fila por regla. Se publica con las demás, porque solo trae conteos, y alimenta la página «Calidad» del tablero. Ningún registro se borra en silencio: se marca, se cuenta y se explica. Las reglas, sus cifras y sus topes están en [calidad de los datos](calidad_datos.md).

---

## 11. Privacidad y lenguaje

**Minimización.** Estas columnas no se descargan nunca:
- De contratos: `nombre_del_banco`, `tipo_de_cuenta`, `n_mero_de_cuenta`, todas las de representante legal, supervisor, ordenador del gasto y ordenador de pago.
- De proveedores: teléfono, correo, dirección y representante legal.

**Seudónimos para las personas** ([ADR-005](decisiones/ADR-005-seudonimos-para-las-personas.md)). El nombre de un proveedor sale solo si es una empresa sin ninguna duda, en todos sus contratos: su tipo está en la lista permitida, su documento es un NIT de empresa, no es un consorcio ni una unión temporal, y su nombre no parece el de una persona ni lo lleva alguien protegido. Los demás aparecen con una etiqueta, como «Persona natural · 3F9A1C2B7D». Si hay una duda o una contradicción, se protege.

`proveedor_key` son los primeros 32 caracteres de `sha256(sal + documento)`. La sal es obligatoria: sin ella, cualquiera calcula la clave de todas las cédulas en minutos y sabe de quién es cada una. No se escribe en el SQL, los registros, la base ni la documentación.

**En GitHub Actions, solo conteos.** Los registros, los resúmenes y los artefactos de un repositorio público los ve cualquiera con cuenta de GitHub, y un error de dbt puede traer el dato que no pudo convertir. Por eso dbt corre allí sin escribir nada en el registro, el resumen dice qué prueba falló y cuántas filas halló, y la foto y la base nunca salen del servidor.

**Un seudónimo no es anónimo.** Con `id_contrato`, cualquiera abre SECOP II y ve el nombre, que es público. Lo que se evita es que nuestros archivos sirvan para buscar a una persona.

**Glosario obligatorio.**

| Usar | Evitar |
|---|---|
| alerta, señal, patrón atípico, prioridad de revisión, merece una segunda mirada | corrupción, fraude, irregular, sospechoso, culpable, "ranking de los peores" |

**Aviso en cada página del tablero:**

> Las alertas son señales calculadas con reglas sobre datos públicos de SECOP II. No constituyen prueba ni indicio de irregularidad: pueden tener causas legítimas o deberse a errores de captura en la fuente. Verifique siempre el expediente en SECOP II antes de sacar conclusiones. Fuente: Colombia Compra Eficiente, datos.gov.co (CC BY-SA 4.0).

---

## 12. Automatización

| Workflow | Cuándo corre | Qué hace |
|---|---|---|
| `ci.yml` | En cada PR | `ruff`, `pytest`, lint de SQL y `dbt build` sobre datos de muestra sin datos personales |
| `actualizacion_semanal.yml` | Lunes a las 11:17 y 17:17 UTC, y martes a las 11:17 UTC (06:17 y 12:17 en Bogotá). La primera que lo logra publica, y las demás terminan ahí. También a mano | Extrae → `dbt build` → si alguna prueba que detiene falla, **no publica** → exporta Parquet → compara con la semana anterior → publica un release fechado como *latest*. Escribe un resumen en la página de la corrida, también si algo falla |
| `docs.yml` | Al fusionar a `main` | Publica la [documentación de dbt](https://francode8.github.io/radar-contratacion/) en GitHub Pages, hecha con la muestra inventada |

Por qué así: [ADR-006](decisiones/ADR-006-publicacion-semanal.md). Qué mirar cada lunes y qué hacer si falla: [guía de operación](operacion.md).

- **Todo o nada.** Todos los Parquet se suben a un borrador, se comprueba que llegaron iguales y un solo cambio lo hace visible.
- **Dos clases de etiqueta:** `datos-AAAA-MM-DD` para los datos, siempre *latest*, y `vX.Y.Z` para el código.
- **Permisos:** cada job tiene los suyos, y solo el que publica puede escribir. Las acciones van fijadas por su SHA.
- ***Secrets:*** `SOCRATA_APP_TOKEN` y `SAL_SEUDONIMOS`, solo en los pasos que los usan. La sal es la misma del `.env`: con otra cambiarían todas las claves de los proveedores, y la comparación lo detendría.
- **Avisos:** GitHub manda un correo cuando una corrida falla, pero no cuando nunca empieza. Por eso la fecha de los datos está en el README.
- **Los 60 días:** GitHub apaga los horarios de un repositorio público sin actividad. El release semanal es la actividad.
- Power BI: con Service, refresco programado el martes contra las URLs del release *latest*; sin Service, refresco manual en Desktop.

---

## 13. Tablero Power BI

### Páginas

El boceto de cada una, con lo que responde, de dónde sale cada cifra y lo que no se puede concluir, está en [`tablero.md`](tablero.md).

| # | Página | Responde | Contenido principal |
|---|---|---|---|
| 1 | Resumen | Todas | Seis cifras: contratos y valor, % por contratación directa, % con un solo oferente, concentración, cambios y contratos en prioridad Alta; contratos firmados cada mes, con el mes más alto de cada año |
| 2 | Cómo contratan | P1, P5 | Modalidad × año, con y sin prestación de servicios; tipos de contrato; mapa de calor mes × año; periodos de Ley de Garantías |
| 3 | Competencia | P2, P3 | Oferentes por proceso, % con un solo oferente por modalidad, cuánto suman los mayores proveedores, HHI y valor por entidad |
| 4 | Cambios | P4 | % que subió de valor y % que se alargó, tamaño de los aumentos, días agregados, tabla por entidad en orden de número de contratos |
| 5 | Alertas | P6 | Contratos por prioridad y por regla; lista de los contratos con empresas (entidad, proveedor, valor, puntaje, por qué salió, enlace a SECOP); explicación del contrato escogido |
| 6 | Ficha de entidad (drill-through) | P1–P6 | Los indicadores de una entidad frente a sus pares: las que firman la mitad o más por régimen especial, o las demás |
| 7 | Ficha de proveedor (drill-through) | P3, P6 | Solo proveedores que muestran su nombre: entidades clientes, valor, contratos para revisar |
| 8 | Calidad | — | Registros con cada problema, fecha de los datos, reglas y versiones, qué cubre el tablero |

Cada página abre con su pregunta y la responde en una frase que se calcula con los filtros, y termina con el aviso completo. Ninguna lista ordena entidades ni proveedores por sus alertas. Por eso no hay una matriz de regla × entidad: con el filtro de entidad se llega a lo mismo, de una en una.

### Medidas DAX que vas a dominar

```dax
Valor Contratos = SUM ( fct_contratos[valor_contrato] )

Contratos = COUNTROWS ( fct_contratos )

Valor Directa =
CALCULATE ( [Valor Contratos], dim_modalidad[grupo_modalidad] = "Directa" )

% Directa (valor) = DIVIDE ( [Valor Directa], [Valor Contratos] )

% Directa sin prestación de servicios =
CALCULATE ( [% Directa (valor)], fct_contratos[es_prestacion_servicios] = FALSE () )

Valor por fecha de inicio =
CALCULATE (
    [Valor Contratos],
    USERELATIONSHIP ( fct_contratos[fecha_inicio_key], dim_fecha[fecha_key] )
)

Valor año anterior =
CALCULATE ( [Valor Contratos], SAMEPERIODLASTYEAR ( dim_fecha[fecha] ) )

HHI entidad =
IF (
    HASONEVALUE ( dim_entidad[entidad_key] ),
    VAR TotalEntidad = CALCULATE ( [Valor Contratos], ALL ( dim_proveedor ) )
    RETURN
        SUMX (
            VALUES ( dim_proveedor[proveedor_key] ),
            ( DIVIDE ( [Valor Contratos], TotalEntidad ) * 100 ) ^ 2
        )
)

Contratos prioridad alta =
CALCULATE ( [Contratos], fct_contratos[prioridad] = "Alta" )

Ranking proveedor =
RANKX ( ALLSELECTED ( dim_proveedor[proveedor_nombre_publico] ), [Valor Contratos] )
```

En el tablero están en la carpeta «Para aprender», tal como están aquí. Las páginas usan otras, que cuentan solo los contratos firmados, siguen el filtro de prestación de servicios y no dan un porcentaje de menos de 30: [`powerbi/README.md`](../powerbi/README.md), §9.

`Contratos prioridad alta` cuenta solo los que se listan, los de empresas. Con los de todos los proveedores, por entidad y año, está I12 (§8).

`HHI entidad` sirve para filtrar una entidad por año, modalidad o categoría. No sirve con un filtro de proveedor: el total seguiría siendo el de todos, y solo sumaría los escogidos. Tampoco exige un mínimo de contratos ni aparta los que no dicen su proveedor. Para una entidad y un año, el que se muestra es el de `ind_entidad_anual`. Cómo se lee esa tabla: [`powerbi/README.md`](../powerbi/README.md), §6.

### Buenas prácticas del modelo semántico

- Relaciones uno a muchos con filtro en una sola dirección. `dim_fecha` marcada como tabla de fechas, sin las dos filas que no son un día. La lista de relaciones está en [`powerbi/README.md`](../powerbi/README.md), §5.
- Claves ocultas, medidas en una tabla de medidas con carpetas y descripciones.
- Origen parametrizado: la misma consulta lee el Parquet local o el del release. Para que el refresco en la nube funcione, la URL se arma con `RelativePath`. Según la [documentación del conector Parquet](https://learn.microsoft.com/en-us/power-query/connectors/parquet), `Parquet.Document` solo lee directamente archivos locales, de Azure Blob Storage y de ADLS Gen2. Desde GitHub hay que cargar antes el archivo en memoria con `Binary.Buffer`; sin eso aparece el error «Parquet.Document cannot be used with streamed binary values». La F2 lo probó con `mart_contratos_mensual.parquet` ([`powerbi/README.md`](../powerbi/README.md)). Este ejemplo lee `fct_contratos.parquet`; la guía trae una función que sirve para todas las tablas:

```m
let
    Origen = Parquet.Document(
        Binary.Buffer(
            Web.Contents(
                "https://github.com",
                [RelativePath = "francode8/radar-contratacion/releases/latest/download/fct_contratos.parquet"]
            )
        )
    )
in
    Origen
```

- Se guarda como **Power BI Project (PBIP)** con el modelo en TMDL: Git ve como texto los cambios en medidas y relaciones. El `.pbix` binario solo se adjunta a los releases.
- Tema JSON propio, contraste accesible, texto alternativo en los visuales y el aviso en cada página.

---

## 14. Lo que queda a criterio de quien construye

- Nombres exactos de columnas y modelos intermedios, respetando las convenciones de §7.
- Los umbrales y los pesos de las reglas. Cambiar uno es otra versión de la regla (§9).
- Diseño visual del tablero dentro de las páginas de §13.
- Herramienta de lint de SQL y versiones exactas de las dependencias.

## 15. Decisiones que son tuyas

1. Dónde corre Power BI Desktop: máquina virtual en el Mac o un PC con Windows.
2. Si tienes una cuenta de trabajo o de estudio para Power BI Service, o si la entrega será repositorio + PDF + video.
3. dbt (recomendado) o SQL puro.
4. Tu dedicación semanal real. El calendario supone 10–12 horas.
5. Repositorio público desde el día 1 (recomendado: muestra el proceso) o privado hasta la v1.0.
