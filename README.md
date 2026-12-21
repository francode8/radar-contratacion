# Radar de Contratación · SECOP II (Atlántico y Caribe)

[![CI](https://github.com/francode8/radar-contratacion/actions/workflows/ci.yml/badge.svg)](https://github.com/francode8/radar-contratacion/actions/workflows/ci.yml)

> **¿Cómo contratan las entidades del Atlántico y del Caribe, y qué contratos muestran patrones atípicos que merecen revisión?**

Cuando esté completo, el radar extraerá con Python los contratos de la API de datos abiertos de SECOP II (Colombia Compra Eficiente) y los organizará en un modelo en estrella con SQL, DuckDB y dbt. Calculará indicadores sobre el peso de la contratación directa, la concentración de proveedores, las adiciones y los plazos. Asignará a cada contrato un puntaje con reglas explicables y generará alertas para revisión. Un tablero de Power BI con DAX mostrará los resultados y se actualizará cada semana.

**Hoy** (F1) el proyecto baja una muestra de SECOP II (Atlántico, contratos firmados en 2025) a DuckDB y la perfila con SQL. Con eso escribió el [diccionario de datos](docs/diccionario_datos.md), el [perfilamiento de la fuente](docs/perfilamiento.md) y el [ADR-003](docs/decisiones/ADR-003-foto-completa-y-modificaciones.md). El CI ejecuta los hooks y las pruebas. El pipeline llega en las fases siguientes.

## Uso responsable

> Las alertas son señales calculadas con reglas sobre datos públicos de SECOP II. No constituyen prueba ni indicio de irregularidad: pueden tener causas legítimas o deberse a errores de captura en la fuente. Verifique siempre el expediente en SECOP II antes de sacar conclusiones. Fuente: Colombia Compra Eficiente, datos.gov.co (CC BY-SA 4.0).

Este proyecto habla de **alertas para revisión**, nunca de corrupción: un dato público atípico no prueba ninguna irregularidad.

## Estado

| Fase | Entrega | Versión | Estado |
|---|---|---|---|
| F0 | Cimientos: repositorio, entorno, convenciones y CI | — | Hecha |
| F1 | Conocer la fuente: perfilamiento y diccionario de datos | — | Hecha |
| F2 | Corte vertical: un hilo de punta a punta hasta Power BI | v0.1.0 | Pendiente |
| F3 | Extracción robusta de las cinco fuentes | — | Pendiente |
| F4 | Staging y calidad de datos | v0.2.0 | Pendiente |
| F5 | Modelo en estrella | v0.3.0 | Pendiente |
| F6 | Actualización semanal automática | v0.4.0 | Pendiente |
| F7 | Indicadores | — | Pendiente |
| F8 | Reglas, puntaje y validación de alertas | v0.5.0 | Pendiente |
| F9 | Tablero Power BI | v0.6.0 | Pendiente |
| F10 | Caribe completo y publicación | v1.0.0 | Pendiente |

## Cómo empezar

Requisitos: [uv](https://docs.astral.sh/uv/), git y make. uv instala la versión de Python que fija el proyecto (3.13).

```bash
git clone https://github.com/francode8/radar-contratacion.git
cd radar-contratacion
make setup              # instala las dependencias exactas y activa los hooks de git
cp .env.example .env    # y completa SOCRATA_APP_TOKEN (token de datos.gov.co)
make check              # hooks de calidad + pruebas: lo mismo que corre el CI
```

`make` sin argumentos lista todos los atajos.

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
├── src/radar/           # paquete Python: alcance, cliente Socrata y exploración
├── sql/exploracion/     # consultas SQL del perfilamiento de la F1
├── tests/               # pruebas con pytest
├── docs/                # propuesta, diseño, plan, decisiones y bitácora
├── data/                # fuera de Git: se regenera con el pipeline
├── .github/             # CI y plantillas de PR e issues
├── Makefile             # atajos: make help
└── pyproject.toml       # dependencias (fijadas en uv.lock)
```

Las carpetas del pipeline (`transform/` con dbt, `powerbi/` con el proyecto PBIP) llegan en las fases siguientes; la estructura completa está en el [diseño técnico](docs/diseno_tecnico.md#estructura-del-repositorio).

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
