# Radar de Contratación · SECOP II (Atlántico y Caribe)

[![CI](https://github.com/francode8/radar-contratacion/actions/workflows/ci.yml/badge.svg)](https://github.com/francode8/radar-contratacion/actions/workflows/ci.yml)

> **¿Cómo contratan las entidades del Atlántico y del Caribe, y qué contratos muestran patrones atípicos que merecen revisión?**

Cuando esté completo, el radar extraerá con Python los contratos de la API de datos abiertos de SECOP II (Colombia Compra Eficiente) y los organizará en un modelo en estrella con SQL, DuckDB y dbt. Calculará indicadores sobre el peso de la contratación directa, la concentración de proveedores, las adiciones y los plazos. Asignará a cada contrato un puntaje con reglas explicables y generará alertas para revisión. Un tablero de Power BI con DAX mostrará los resultados y se actualizará cada semana.

**Hoy** (F3) la cadena funciona de punta a punta y baja completas sus cinco fuentes: contratos, procesos, adiciones, modificaciones y proveedores del Atlántico. `make pipeline` compara cada consulta con el conteo de la API y reintenta las fallas pasajeras. Si algo no cuadra, no publica nada y sigue la foto anterior. Después transforma los contratos con dbt en un mart mensual y lo exporta a Parquet. Power BI lo lee desde un GitHub Release ([ADR-004](docs/decisiones/ADR-004-parquet-en-releases-para-power-bi.md)): el de la [v0.1.0](https://github.com/francode8/radar-contratacion/releases/tag/v0.1.0) trae los contratos firmados en 2025. En la F1 se perfiló la fuente: hay un [diccionario de datos](docs/diccionario_datos.md) y un [perfilamiento](docs/perfilamiento.md). El CI ejecuta los hooks y las pruebas.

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
| F4 | Staging y calidad de datos | v0.2.0 | Pendiente |
| F5 | Modelo en estrella | v0.3.0 | Pendiente |
| F6 | Actualización semanal automática | v0.4.0 | Pendiente |
| F7 | Indicadores | — | Pendiente |
| F8 | Reglas, puntaje y validación de alertas | v0.5.0 | Pendiente |
| F9 | Tablero Power BI | v0.6.0 | Pendiente |
| F10 | Caribe completo y publicación | v1.0.0 | Pendiente |

## Cómo empezar

Requisitos: macOS o Linux, con [uv](https://docs.astral.sh/uv/), git y make. En Windows hace falta WSL, porque el extractor usa `fcntl`, un módulo de Python que allí no existe. uv instala la versión de Python que fija el proyecto (3.13).

```bash
git clone https://github.com/francode8/radar-contratacion.git
cd radar-contratacion
make setup              # instala las dependencias exactas y activa los hooks de git
cp .env.example .env    # y completa SOCRATA_APP_TOKEN (token de datos.gov.co)
make check              # hooks de calidad + pruebas: lo mismo que corre el CI
```

`make` sin argumentos lista todos los atajos.

Para correr la cadena completa, extract → build → export:

```bash
make pipeline ANIO=2025   # una prueba de unos 6 minutos: solo los contratos firmados en 2025
make pipeline             # la foto completa del Atlántico, unos 40 minutos
```

1. `make extract` baja las cinco fuentes a `data/raw/`, con un manifiesto por tabla que dice qué se bajó y de qué versión de la fuente. Si algo falla, queda lo que había: basta con volver a correrlo.
2. `make build` corre dbt: los modelos y sus pruebas, en `data/warehouse/radar.duckdb`.
3. `make export` deja `data/export/mart_contratos_mensual.parquet`, solo si el mart cumple su contrato de exportación.

Con `ANIO`, los tres pasos trabajan aparte, en `data/prueba/`, para que una prueba no tape la foto completa. No hace falta el token, pero sin él la API aplica una cuota menor. Si el computador entra en reposo, la descarga se detiene; en un Mac lo evita `caffeinate -i make pipeline`.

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
├── src/radar/           # paquete Python: alcance, extracción, exportación y exploración
├── transform/           # proyecto dbt: source, staging, marts y pruebas
├── powerbi/             # guía para leer los Parquet en Power BI (el PBIP llega en la F9)
├── sql/exploracion/     # consultas SQL del perfilamiento de la F1
├── tests/               # pruebas con pytest
├── docs/                # propuesta, diseño, plan, decisiones y bitácora
├── data/                # fuera de Git: se regenera con el pipeline
├── .github/             # CI y plantillas de PR e issues
├── Makefile             # atajos: make help
└── pyproject.toml       # dependencias (fijadas en uv.lock)
```

La estructura completa a la que se llega está en el [diseño técnico](docs/diseno_tecnico.md#estructura-del-repositorio).

## Documentos

- [Propuesta de valor](docs/propuesta_de_valor.md): para quién es y qué pregunta responde.
- [Diseño técnico](docs/diseno_tecnico.md): fuentes, modelo dimensional, indicadores, reglas de alerta y tablero.
- [Diccionario de datos](docs/diccionario_datos.md): qué significa cada columna que se descarga y qué problemas trae.
- [Perfilamiento de la fuente](docs/perfilamiento.md): cómo es SECOP II por dentro, con cifras de la muestra.
- [Plan de trabajo](docs/plan_de_trabajo.md): fases, ramas, versiones y criterios de terminado.
- [Planes de implementación](docs/planes/): el paso a paso de cada fase.
- [Registro de decisiones (ADR)](docs/decisiones/README.md): qué se decidió, frente a qué alternativas y por qué.
- [Bitácora](docs/bitacora.md): qué se hizo, qué se aprendió y qué se decidió en cada sesión.

## Licencia y fuente de datos

- **Código:** [MIT](LICENSE).
- **Datos:** SECOP II, publicado por la Agencia Nacional de Contratación Pública – Colombia Compra Eficiente en [datos.gov.co](https://www.datos.gov.co/d/jbjy-vk9h), bajo licencia CC BY-SA 4.0. Los datos derivados que publique este proyecto conservan esa licencia y esa atribución.
