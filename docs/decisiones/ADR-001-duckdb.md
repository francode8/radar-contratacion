# ADR-001: DuckDB como base analítica (y no PostgreSQL)

- **Estado:** Aceptada
- **Fecha:** 2026-12-21
- **Fase:** F0

## Contexto

El radar responde preguntas analíticas: sumas, conteos, participaciones, rankings y funciones de ventana sobre contratos. El volumen es moderado: unos 194 mil contratos en el Atlántico y unos 703 mil en los ocho departamentos del Caribe (consulta a la API del 2026-12-21). Hay un solo usuario que escribe (el pipeline), que corre en un portátil y en un runner de GitHub Actions. Los resultados salen en Parquet hacia Power BI, y la transformación se escribe con dbt ([ADR-002](ADR-002-dbt.md)).

## Opciones consideradas

1. **DuckDB:** base columnar que corre dentro del proceso, sin servidor. Lee y escribe Parquet de forma nativa y tiene adaptador para dbt (dbt-duckdb). En contra: un solo proceso escribe a la vez; no sirve como base compartida de una aplicación.
2. **PostgreSQL:** robusto, estándar de la industria y con concurrencia real. En contra: hay que instalar, mantener y levantar un servidor (también en el CI); almacenamiento por filas, más lento para agregaciones grandes; leer o escribir Parquet exige extensiones.
3. **SQLite:** embebido como DuckDB. En contra: orientado a filas, con funciones analíticas y manejo de Parquet limitados.
4. **Warehouse en la nube (BigQuery, Snowflake):** escala sin límite práctico. En contra: cuentas, credenciales y costos para un volumen que cabe en un portátil; complica que cualquiera reproduzca el proyecto.

## Decisión

DuckDB es la base analítica. Vive en `data/warehouse/radar.duckdb`, fuera de Git, y se reconstruye con el pipeline. Lo que se publica son los Parquet de los marts, no el archivo de la base.

## Consecuencias

- Cero infraestructura: el mismo comando corre igual en el portátil y en el CI.
- Consultas analíticas rápidas a esta escala, y Parquet sin conversiones.
- Un solo escritor a la vez: el pipeline no debe correr en paralelo sobre el mismo archivo.
- Al subir de versión de DuckDB puede cambiar el formato del archivo; como la base se reconstruye desde las fuentes, basta con regenerarla.

## Cuándo se reconsideraría

- Si varias personas o servicios necesitan escribir a la vez sobre una base compartida y siempre encendida → PostgreSQL.
- Si el alcance pasa a escala nacional con muchos usuarios consultando → un warehouse en la nube o MotherDuck.
