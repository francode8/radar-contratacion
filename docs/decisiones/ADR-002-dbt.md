# ADR-002: dbt para la transformación

- **Estado:** Aceptada
- **Fecha:** 2026-12-21
- **Fase:** F0

## Contexto

Entre los datos crudos de SECOP II y el tablero hay varias capas: limpieza y tipado (staging), uniones y reglas intermedias, el modelo en estrella, los indicadores y las reglas de alerta. Cada capa depende de las anteriores, necesita pruebas de calidad y debe poder explicarse. El proyecto quiere mostrar SQL, así que la transformación debe escribirse en SQL.

## Opciones consideradas

1. **dbt Core con dbt-duckdb:** cada modelo es un `SELECT`; las dependencias se declaran con `ref()` y dbt calcula el orden; trae pruebas (`unique`, `not_null`, `relationships`, `accepted_values`) y genera documentación con el grafo de linaje. Es lo que piden las vacantes de analytics engineering. En contra: hay que aprender Jinja básico, `profiles.yml` y la estructura del proyecto.
2. **Scripts SQL numerados y un ejecutor en Python:** cero dependencias nuevas y muy transparente. En contra: el orden, las pruebas y la documentación se construyen a mano, y muestra menos ante el mercado.
3. **pandas o Polars:** flexible. En contra: esconde el SQL, que es justo lo que el proyecto quiere mostrar.

## Decisión

dbt Core con el adaptador dbt-duckdb, en la carpeta `transform/`. La exploración de la Fase 1 se hace en SQL directo sobre DuckDB; el pipeline formal, en dbt. Versiones verificadas: dbt-core 1.12 y dbt-duckdb 1.12 (se fijan en `uv.lock` cuando entren, en la Fase 2).

## Consecuencias

- El orden de ejecución sale de las dependencias, no de nombres de archivo.
- Las pruebas de calidad viven junto a cada modelo y fallan el pipeline si algo se rompe.
- La documentación con linaje se publica sin esfuerzo extra.
- Una herramienta más que aprender y mantener; hay que fijar versiones para que dbt y DuckDB sigan siendo compatibles.

## Cuándo se reconsideraría

- Si el proyecto se redujera a un puñado de consultas sin capas, dbt sobraría.
- Si dbt-duckdb se quedara atrás frente a las versiones de DuckDB que el proyecto necesita.
