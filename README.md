# Radar de Contratación · SECOP II (Atlántico y Caribe)

[![CI](https://github.com/francode8/radar-contratacion/actions/workflows/ci.yml/badge.svg)](https://github.com/francode8/radar-contratacion/actions/workflows/ci.yml)
[![Actualización semanal](https://github.com/francode8/radar-contratacion/actions/workflows/actualizacion_semanal.yml/badge.svg)](https://github.com/francode8/radar-contratacion/actions/workflows/actualizacion_semanal.yml)
[![Últimos datos](https://img.shields.io/github/v/release/francode8/radar-contratacion?label=datos)](https://github.com/francode8/radar-contratacion/releases/latest)

> **¿Cómo contratan las entidades del Atlántico y del Caribe, y qué contratos muestran patrones atípicos que merecen revisión?**

Cuando esté completo, el radar extraerá con Python los contratos de la API de datos abiertos de SECOP II (Colombia Compra Eficiente) y los organizará en un modelo en estrella con SQL, DuckDB y dbt. Calculará indicadores sobre el peso de la contratación directa, la concentración de proveedores, las adiciones y los plazos. Asignará a cada contrato un puntaje con reglas explicables y generará alertas para revisión. Un tablero de Power BI con DAX mostrará los resultados y se actualizará cada semana.

**Hoy** (F8) la cadena funciona de punta a punta, y se actualiza sola, con las cinco fuentes: contratos, procesos, adiciones, modificaciones y proveedores del Atlántico. `make pipeline` las baja completas, comparando cada consulta con el conteo de la API. Con dbt las limpia y mide su calidad: 30 reglas marcan y cuentan cada problema, y ningún registro se pierde sin contarlo ([calidad de los datos](docs/calidad_datos.md)). Luego las organiza en un modelo en estrella, con los contratos y sus modificaciones en el centro, y cualquier cifra se puede [seguir hasta la fuente](docs/diseno_tecnico.md#cómo-rastrear-un-número-hasta-la-fuente). Las personas aparecen con un seudónimo, nunca con su nombre ni su documento ([ADR-005](docs/decisiones/ADR-005-seudonimos-para-las-personas.md)).

Sobre la estrella calcula [los indicadores](docs/indicadores.md) de cada entidad y año: qué tanto contrata de forma directa, cuánta competencia hay, qué tan concentrado está el valor y cuánto cambian los contratos después de firmarse. Cada cifra dice sobre cuántos contratos se calculó o por qué no se muestra. Lo primero que se ve en ellos está en [tres hallazgos preliminares](docs/hallazgos_preliminares.md).

Diez [reglas de alerta](docs/alertas.md) miran cada contrato: cuánto creció después de la firma, cuántos proveedores se presentaron, cuánto tiempo hubo para ofertar o qué tan lejos está su valor del de los parecidos. Con eso, cada uno tiene una prioridad de revisión, y cada alerta dice en una frase qué midió y desde cuánto se revisa. Se listan las de contratos con empresas. Las de personas solo cuentan en las cifras de su entidad ([ADR-007](docs/decisiones/ADR-007-que-alertas-se-publican.md)). Antes de publicarlas se compara una muestra con SECOP II, a mano ([validación](docs/validacion_alertas.md)).

Al final exporta las tablas a Parquet, y Power BI las lee desde un GitHub Release ([ADR-004](docs/decisiones/ADR-004-parquet-en-releases-para-power-bi.md)). El CI ejecuta los hooks, las pruebas y `dbt build` sobre una muestra inventada.

**Cada lunes,** GitHub Actions corre la cadena completa, compara el resultado con el de la semana anterior y publica un [release con los datos](https://github.com/francode8/radar-contratacion/releases/latest) y las novedades de la semana. Si algo no cuadra, no publica nada y los datos anteriores siguen en su lugar ([ADR-006](docs/decisiones/ADR-006-publicacion-semanal.md)). Qué mirar y qué hacer si falla está en la [guía de operación](docs/operacion.md).

## Uso responsable

> Las alertas son señales calculadas con reglas sobre datos públicos de SECOP II. No constituyen prueba ni indicio de irregularidad: pueden tener causas legítimas o deberse a errores de captura en la fuente. Verifique siempre el expediente en SECOP II antes de sacar conclusiones. Fuente: Colombia Compra Eficiente, datos.gov.co (CC BY-SA 4.0).

Este proyecto habla de **alertas para revisión**, nunca de corrupción: un dato público atípico no prueba ninguna irregularidad.

## Estado

| Fase | Entrega | Versión | Estado |
|---|---|---|---|
| F0 | Cimientos: repositorio, entorno, convenciones y CI | — | Hecha |
| F1 | Conocer la fuente: perfilamiento y diccionario de datos | — | Hecha |
| F2 | Corte vertical: un hilo de punta a punta hasta Power BI | [v0.1.0](https://github.com/francode8/radar-contratacion/releases/tag/v0.1.0) | Hecha |
| F3 | Extracción robusta de las cinco fuentes | — | Hecha |
| F4 | Staging y calidad de datos | [v0.2.0](https://github.com/francode8/radar-contratacion/releases/tag/v0.2.0) | Hecha |
| F5 | Modelo en estrella | [v0.3.0](https://github.com/francode8/radar-contratacion/releases/tag/v0.3.0) | Hecha |
| F6 | Actualización semanal automática | v0.4.0 | En curso |
| F7 | Indicadores | — | Hecha |
| F8 | Reglas, puntaje y validación de alertas | v0.5.0 | En curso |
| F9 | Tablero Power BI | v0.6.0 | Pendiente |
| F10 | Caribe completo y publicación | v1.0.0 | Pendiente |

## Cómo empezar

Requisitos: macOS o Linux, con [uv](https://docs.astral.sh/uv/), git y make. En Windows hace falta WSL, porque el extractor usa `fcntl`, un módulo de Python que allí no existe. uv instala la versión de Python que fija el proyecto (3.13).

```bash
git clone https://github.com/francode8/radar-contratacion.git
cd radar-contratacion
make setup              # instala las dependencias exactas y activa los hooks de git
cp .env.example .env    # y completa SAL_SEUDONIMOS y SOCRATA_APP_TOKEN: ahí dice cómo
make check              # hooks, pruebas y dbt sobre datos inventados: lo mismo que corre el CI
```

`make` sin argumentos lista todos los atajos. La sal es obligatoria para los datos reales: protege las claves de los proveedores, y sin ella `make build` no empieza. `make check` no la necesita, porque usa una inventada.

Para correr la cadena completa, extract → frescura → build → export:

```bash
make pipeline ANIO=2025   # una prueba de unos 6 minutos: solo los contratos firmados en 2025
make pipeline             # la foto completa del Atlántico, unos 40 minutos
```

1. `make extract` baja las cinco fuentes a `data/raw/`, con un manifiesto por tabla que dice qué se bajó y de qué versión de la fuente. Si algo falla, queda lo que había: basta con volver a correrlo.
2. `make frescura` avisa si alguna tabla de la fuente lleva más de diez días sin datos nuevos. No detiene nada.
3. `make build` corre dbt: los modelos y sus pruebas, en `data/warehouse/radar.duckdb`. Si una prueba que detiene falla, la cadena para ahí.
4. `make export` deja en `data/export/` el mart mensual, las tablas de la estrella, las de indicadores y las de alertas: todas o ninguna. Exige que el último `make build` haya terminado bien, que cada tabla traiga solo las columnas previstas y que ninguna celda sea el nombre o el documento de una persona protegida.

Después hay cinco atajos para mirar el resultado:

- `make resumen` dice qué pruebas pasaron y qué hacer con la que detuvo el build.
- `make calidad` muestra cuántos registros toca cada regla de calidad.
- `make validacion` escribe una hoja con 80 contratos para comprobar las alertas a mano en SECOP II y, ya empezada, dice cómo va.
- `make novedades` compara la foto con la publicada: qué cambió y si se podría publicar. No publica nada.
- `make docs` arma en `data/docs/index.html` la documentación de cada modelo, con su SQL y de dónde sale.

Sin bajar nada, `make build-sintetico` corre dbt sobre la muestra inventada, como en el CI, y `make docs-sintetico` arma con ella la [página de dbt que se publica](https://francode8.github.io/radar-contratacion/).

Con `ANIO` no se mira la frescura y todo se trabaja aparte, en `data/prueba/`, para que una prueba no tape la foto completa. No hace falta el token, pero sin él la API aplica una cuota menor. Si el computador entra en reposo, la descarga se detiene; en un Mac lo evita `caffeinate -i make pipeline`.

Para leerlo en Power BI, sigue [`powerbi/README.md`](powerbi/README.md).

Para explorar la fuente como en la F1:

```bash
make muestra    # baja la muestra (Atlántico, 2025) a data/exploracion/muestra.duckdb
make perfil     # corre sql/exploracion/ y deja los resultados en data/exploracion/resultados/
```

Sin token la muestra baja igual, con menos cuota: son unas 700 peticiones y unos 9 minutos, porque cada lote se concilia con su propio conteo. Los datos quedan en `data/`, que no se versiona.

## Estructura

```
radar-contratacion/
├── config/alcance.yml   # departamentos, años y datasets que procesa el radar
├── src/radar/           # paquete Python: alcance, extracción, calidad, validación, exportación, publicación, documentación y exploración
├── transform/           # proyecto dbt: seeds, staging, reglas de calidad, estrella, indicadores, alertas y pruebas
├── powerbi/             # guía para leer los Parquet en Power BI (el PBIP llega en la F9)
├── sql/exploracion/     # consultas SQL del perfilamiento de la F1
├── tests/               # pruebas con pytest
├── docs/                # propuesta, diseño, plan, decisiones y bitácora
├── data/                # fuera de Git: se regenera con el pipeline
├── .github/             # CI, actualización semanal, página de dbt y plantillas de PR e issues
├── Makefile             # atajos: make help
└── pyproject.toml       # dependencias (fijadas en uv.lock)
```

La estructura completa a la que se llega está en el [diseño técnico](docs/diseno_tecnico.md#estructura-del-repositorio).

## Documentos

- [Propuesta de valor](docs/propuesta_de_valor.md): para quién es y qué pregunta responde.
- [Diseño técnico](docs/diseno_tecnico.md): fuentes, modelo dimensional, indicadores, reglas de alerta y tablero.
- [Los indicadores](docs/indicadores.md): qué mide cada uno, cómo se lee, qué límites tiene y un ejemplo comprobado desde el crudo.
- [Las alertas para revisión](docs/alertas.md): cómo se calcula la prioridad y, de cada regla, qué mira, por qué, qué explicaciones legítimas tiene y cómo repetirla.
- [Validación de las alertas](docs/validacion_alertas.md): cómo se compara una muestra con SECOP II, a mano, qué dio y qué no prueba.
- [El tablero](docs/tablero.md): el boceto de las ocho páginas, qué responde cada una, de dónde salen sus cifras y cómo se construye.
- [Tres hallazgos preliminares](docs/hallazgos_preliminares.md): qué se ve en el Atlántico, cómo se comprobó y qué no dice.
- [Diccionario de datos](docs/diccionario_datos.md): qué significa cada columna que se descarga y qué problemas trae.
- [Calidad de los datos](docs/calidad_datos.md): qué problemas trae la fuente, cuántos registros toca cada uno y qué se hace con ellos.
- [Perfilamiento de la fuente](docs/perfilamiento.md): cómo es SECOP II por dentro, con cifras de la muestra.
- [Documentación de dbt](https://francode8.github.io/radar-contratacion/): qué trae cada tabla, su SQL y de dónde sale, sobre una muestra inventada.
- [Guía de operación](docs/operacion.md): qué mirar cada lunes, qué hacer si algo falla y cómo devolver una publicación.
- [Plan de trabajo](docs/plan_de_trabajo.md): fases, ramas, versiones y criterios de terminado.
- [Planes de implementación](docs/planes/): el paso a paso de cada fase.
- [Registro de decisiones (ADR)](docs/decisiones/README.md): qué se decidió, frente a qué alternativas y por qué.
- [Bitácora](docs/bitacora.md): qué se hizo, qué se aprendió y qué se decidió en cada sesión.

## Licencia y fuente de datos

- **Código:** [MIT](LICENSE).
- **Datos:** SECOP II, publicado por la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente en [datos.gov.co](https://www.datos.gov.co/d/jbjy-vk9h), bajo licencia CC BY-SA 4.0. Los datos derivados que publique este proyecto conservan esa licencia y esa atribución.
- **Nombres UNSPSC:** [transform/seeds/unspsc.csv](transform/seeds/unspsc.csv) sale de [SECOP I](https://www.datos.gov.co/d/f789-7hwg), publicado por la misma agencia, y también es CC BY-SA 4.0.
