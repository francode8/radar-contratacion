# Bitácora

Una entrada por sesión de trabajo, la más reciente arriba. Escríbela con tus palabras: si no puedes explicar algo aquí, todavía no lo aprendiste.

Formato fijo:

```markdown
## AAAA-MM-DD · Fase

**Qué hice:**
**Qué aprendí:**
**Qué decidí y por qué:**
```

---

## 2026-12-21 · F2 Corte vertical

**Qué hice:**
- Un extractor mínimo (`make extract`): los 31.793 contratos del Atlántico firmados en 2025, conciliados con el `count(*)` de la API, a un Parquet de solo texto en `data/raw/contratos/fecha_extraccion=2026-12-21/`. Sin token tomó 2 peticiones y 4 s. La carga con conciliación salió de la muestra de la F1 a `radar.extract.carga`, que ahora comparten.
- El proyecto dbt en `transform/` (`make build`):
  - una *source* externa sobre el Parquet;
  - `stg_secop__contratos`, una vista con solo la extracción más reciente y sus tipos;
  - `mart_contratos_mensual`, una tabla por mes de firma × departamento × modalidad.

  Son 2 modelos y 15 pruebas, entre ellas el grano único y la conciliación del mart con el staging.
- El exportador (`make export`): el mart pasa a `data/export/mart_contratos_mensual.parquet` solo si trae exactamente las columnas y los tipos de su contrato. Va con Snappy y con la fuente y la licencia en los metadatos: 119 filas, 3,4 KB.
- `make pipeline`, que une los tres pasos. Un clon limpio lo corrió sin `make setup` en 32 s y dio un Parquet idéntico byte a byte.
- La guía de Power BI ([`powerbi/README.md`](../powerbi/README.md)) y el [ADR-004](decisiones/ADR-004-parquet-en-releases-para-power-bi.md), como propuesta.
- La revisión de Codex: 0 hallazgos críticos, 6 importantes y 9 menores. Se corrigieron dos; el resto quedó con su motivo en el PR.
- El pre-release `v0.1.0-rc.1`, con el Parquet, para probar Power BI. Lo generé en un clon limpio de GitHub y salió idéntico al local.
- La prueba en Power BI Desktop, después de fusionar. El Parquet cargó desde el archivo local y desde el pre-release, con 119 filas y 6 columnas en los dos casos. Con él armé un gráfico de contratos por mes, con una barra para cada mes de 2025. Con eso, el ADR-004 pasó a *Aceptada*.

**Qué aprendí:**
- En DuckDB, `sum` de un `decimal(18, 2)` da `decimal(38, 2)`, y `date_trunc` da `timestamp`. Sin un `cast` explícito, el mart no cumple su contrato de exportación.
- dbt-duckdb pasa `external_location` por el `str.format` de Python, así que unas llaves dentro, como `hive_types = {...}`, rompen la *source*. El tipo de `fecha_extraccion` se fija en el staging.
- dbt-duckdb deja la base abierta mientras vive el proceso. En las pruebas hay que soltarla antes de abrirla en solo lectura.
- Con un contrato por grupo, un `count(distinct …)` o un `max(…)` en el mart pasaban por buenos. Probar una agregación exige dos filas en el mismo grupo.
- Power BI no lee Parquet de cualquier URL: el conector solo admite archivos locales y de Azure. Desde GitHub hay que cargarlo antes en memoria con `Binary.Buffer`. Es justo lo que un corte vertical saca a la luz en la semana 2 y no en la 8.
- Con los mismos datos y la misma fecha de extracción, el Parquet sale idéntico byte a byte: se puede comprobar con un SHA-256.
- El Parquet declara el tipo de cada columna, y Power BI los respetó: `mes` como fecha, `contratos` como número entero y `valor_contratos` como número decimal. Un CSV no los trae: Power Query los deduce de las primeras 200 filas.
- Un Parquet vacío no aporta filas al `max(fecha_extraccion)` del staging. dbt volvía a la extracción anterior y la exportaba sin ningún error. Lo encontró la revisión de Codex. Ahora, si el año no tiene contratos, la extracción falla y no escribe nada.

**Qué decidí y por qué:**
- dbt Core 1.12 y no dbt v2: el ADR-002 fijó la 1.12, y la v1.x sigue con soporte completo.
- La exportación va en Python, después de `dbt build`, y no con la materialización `external` de dbt-duckdb. Así, si una prueba falla, no se publica nada.
- Un contrato de exportación: solo sale lo declarado. Una columna de más, como un documento, hace fallar la exportación.
- El raw se particiona por fecha de extracción, en hora de Colombia, y el staging lee solo la más reciente: repetir el mismo día no duplica nada.
- Power BI corre en un PC con Windows. El Parquet le llega desde un pre-release de prueba y, al cerrar la fase, desde la v0.1.0.
- Fusioné la F2 antes de la prueba en Power BI, porque no tenía acceso al PC. El pre-release quedó publicado para hacerla después, y la v0.1.0 sale con la prueba ya hecha.
- La v0.1.0 sale sin captura del visual, solo con el Parquet. La prueba salió bien, pero no alcancé a tomar la captura y por ahora no tengo acceso al PC con Windows. Tampoco anoté la versión de Power BI ni el total de la tarjeta. Las capturas del tablero llegan en la F9.

**El flujo, con mis palabras:**

Entiendo que primero extraemos los datos de SECOP II mediante su API y los almacenamos en archivos Parquet. Luego, mediante DuckDB y dbt, consultamos, transformamos y organizamos esos datos para generar una tabla de análisis mensual, que finalmente exportamos a Parquet para visualizarla en Power BI. Todo este proceso se puede ejecutar con `make pipeline`.

La idea de hacer primero un corte vertical es comprobar que todas las herramientas funcionan correctamente entre sí, utilizando un alcance reducido, antes de desarrollar cada capa en su totalidad. Así podemos detectar problemas de integración desde temprano, evitar reprocesos y tener una primera versión funcional sobre la cual seguir construyendo.

## 2026-12-21 · F1 Conocer la fuente

**Qué hice:**
- Un cliente mínimo de la API de Socrata (`radar.extract`), con SoQL, paginación por `:id` y lotes de 300 IDs. El token viaja solo en el encabezado.
- La muestra de la F1 en DuckDB (`make muestra`): los 31.793 contratos del Atlántico firmados en 2025, con sus procesos, adiciones, modificaciones y proveedores. Toda petición lleva `$select` con la lista blanca, y la descarga se concilia con el `count(*)` de la API: los contratos en total y por ID, y cada lote con su propio conteo.
- Once archivos de consultas en `sql/exploracion/` (`make perfil`): tipos, volumen, nulos, claves, dominios, rangos, cruces, preguntas, contratación directa, calidad y la hoja de validación manual.
- La validación de 10 contratos contra SECOP II ([perfilamiento](perfilamiento.md) §5). SECOP II pide un reCAPTCHA, así que se hizo a mano: la página de cada proceso y, en tres contratos, la del contrato, guardadas en PDF, y de ahí solo cifras, fechas y horas.
- El [diccionario de datos](diccionario_datos.md) de las 94 columnas que se quedan. Salieron 20 de la lista blanca.
- La medición de cómo bajar adiciones y modificaciones, que terminó en el ADR-003.
- Una revisión independiente de toda la rama (Codex). Sus hallazgos se corrigieron con pruebas que fallaban antes de la corrección.

**Qué aprendí:**
- `valor_del_contrato` ya incluye las adiciones, y `valor_modificacion` es el total del contrato en cada versión. Sumarlo no tiene sentido.
- Contratos y procesos vienen en hora de Colombia, pero adiciones y modificaciones vienen en UTC. La zona horaria se decide por columna: `fecha_de_carga` no se verificó y no se convierte.
- La página del proceso en SECOP II no es la del contrato: trae el valor con que se adjudicó y un cronograma planeado, pero no el valor actual, la firma real ni las modificaciones. La del contrato se abre encima, con «Ver contrato», y al imprimirla solo sale su primera pestaña, que tampoco trae la firma. Aun así, las dos sirvieron de patrón porque declaran su zona horaria: confirmaron (a), (b) y (d), y la zona horaria de las tablas. La hora real de firma quedó sin ver.
- `adiciones.tipo` no dice si cambió el valor: en dos de los 10 contratos el valor subió dentro de una «Modificacion General». Una regla tiene que mirar los valores, no la etiqueta.
- Un hallazgo puede ser un artefacto. Parecía que las modificaciones se aprobaban después de la última actualización del contrato, pero la diferencia era de décimas de segundo. Con un minuto de holgura, `ultima_actualizacion` sí sigue a las modificaciones, aunque no a los pagos.
- El contrato cruza con los procesos de su portafolio (100 %), no por `id_contrato` (5 %). Si el portafolio tiene varios, el aviso de la URL escoge el suyo: escoger el adjudicado dejaba 24 contratos ambiguos.
- Un conteo total no basta para conciliar: un contrato repetido puede tapar a uno perdido, y un lote cortado pasa si nadie lo cuenta.
- Una variación neta esconde movimientos: un contrato que sube y después baja parece no haber cambiado. R01 mide el aumento acumulado.
- Un NIT no prueba que el proveedor sea una persona jurídica: 24 contratos con NIT son de personas naturales según el registro.
- El 84 % de contratación directa es casi todo prestación de servicios. La conversación está en los 584 contratos directos que no lo son: son el 2,3 % y suman casi la mitad del valor directo.
- Una descarga larga puede colgarse sin dar error, por ejemplo si el computador entra en reposo. Hay que cortarla cuando se estanca.

**Qué decidí y por qué:**
- La exploración se hace en SQL plano (`sql/exploracion/`) y no en un notebook: los diffs se leen bien y no se guardan salidas con datos.
- Foto completa semanal, y lo que cuelga del contrato se baja por lotes de IDs ([ADR-003](decisiones/ADR-003-foto-completa-y-modificaciones.md)).
- Los procesos se bajan por portafolio y los proveedores por código, no por año ni por documento. Así cruzan casi todos: cada contrato encuentra su proceso, y el 97,6 % su proveedor (756 no lo encuentran).
- Salen de la lista blanca las columnas constantes, vacías, repetidas o de texto libre sin uso ([perfilamiento](perfilamiento.md) §8).
- La validación manual no anota nombres. Si un proceso tiene varios contratos, cada línea solo se reconoce por el proveedor, así que se compara el rango de valores. El reCAPTCHA de SECOP II no se resuelve ni se esquiva con ningún medio automático: las páginas las guarda una persona.

## 2026-12-21 · F0 Cimientos

**Qué hice:**
- Repositorio git con `main` protegida por convención: todo entra por rama y PR (`chore/f0-cimientos`).
- Entorno Python 3.13 reproducible con uv: `pyproject.toml` declara, `uv.lock` fija las versiones exactas.
- Primera pieza con pruebas: `config/alcance.yml` y su validador `radar.alcance.cargar_alcance()` (39 casos de prueba).
- Hooks de calidad (ruff, detector de secretos) y `make check`, que corre lo mismo que el CI de GitHub Actions.
- Guardas propias en pre-commit (79 casos de prueba): `.env.example` siempre vacío, y ni los secretos del proyecto ni los archivos de datos pueden entrar a Git.
- Revisión independiente de la rama con Codex: 5 hallazgos importantes y 9 menores, todos corregidos con pruebas antes de publicar.
- Plantillas de PR e issues, y este registro de decisiones y bitácora.

**Qué aprendí:**
- La API de datos.gov.co compara texto exacto: `Atlantico` sin tilde devuelve 0 filas sin dar error. Por eso el alcance se valida antes de descargar nada.
- Una misma letra con tilde puede escribirse de dos formas en Unicode (NFC y NFD); se normaliza a NFC para comparar.
- TDD: primero la prueba, verla fallar por la razón correcta, luego el código mínimo que la hace pasar.
- Un secreto que llega a Git queda en el historial aunque se borre después. `detect-secrets` bloquea lo que reconoce como un secreto genérico. Los hooks propios bloquean los valores literales del token de Socrata y de la sal de seudónimos, así como los archivos de datos.
- `detect-secrets` no detectó un token de prueba pegado en `.env.example`. Por eso existe una guarda propia que exige dejar vacías todas sus variables.
- Las acciones de GitHub se fijan por SHA: `setup-uv@v10` no existía como etiqueta y el CI habría fallado en su primera corrida. Dependabot mantiene esos SHA al día.

**Qué decidí y por qué:**
- DuckDB como base analítica ([ADR-001](decisiones/ADR-001-duckdb.md)) y dbt para la transformación ([ADR-002](decisiones/ADR-002-dbt.md)).
- Identidad de git con el correo *noreply* de GitHub, para no exponer el correo personal en un repositorio público.
