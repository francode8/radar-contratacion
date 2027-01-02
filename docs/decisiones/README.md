# Registro de decisiones (ADR)

Un ADR (*Architecture Decision Record*) deja por escrito una decisión de peso: el contexto, las alternativas, lo que se eligió y lo que cuesta. No se reescriben: si una decisión cambia, se escribe un ADR nuevo que reemplaza al anterior y se marca el viejo como *Reemplazada*.

| ADR | Decisión | Fase | Estado |
|---|---|---|---|
| [001](ADR-001-duckdb.md) | DuckDB como base analítica (y no PostgreSQL) | F0 | Aceptada |
| [002](ADR-002-dbt.md) | dbt para la transformación | F0 | Aceptada |
| [003](ADR-003-foto-completa-y-modificaciones.md) | Foto completa semanal, con adiciones y modificaciones por lotes de `id_contrato` | F1 | Aceptada |
| [004](ADR-004-parquet-en-releases-para-power-bi.md) | Parquet en GitHub Releases como fuente de Power BI | F2 | Aceptada |
| [005](ADR-005-seudonimos-para-las-personas.md) | Seudónimos para las personas, y el nombre solo de empresas sin ninguna duda | F5 | Aceptada |
| [006](ADR-006-publicacion-semanal.md) | La actualización semanal corre en GitHub Actions y publica todo o nada | F6 | Aceptada |
| [007](ADR-007-que-alertas-se-publican.md) | Las alertas se listan solo si el contrato es con una empresa, y solo después de comprobar una muestra | F8 | Aceptada |

Estados posibles: *Propuesta*, *Aceptada*, *Reemplazada por ADR-NNN*, *Descartada*.

## Plantilla

Copia este bloque en `ADR-NNN-tema-corto.md`:

```markdown
# ADR-NNN: Título en forma de decisión

- **Estado:** Propuesta
- **Fecha:** AAAA-MM-DD
- **Fase:** FN

## Contexto
Qué problema hay que resolver y qué hechos lo condicionan (con cifras cuando existan).

## Opciones consideradas
1. **Opción A:** a favor / en contra.
2. **Opción B:** a favor / en contra.

## Decisión
Qué se elige, en una o dos frases.

## Consecuencias
Qué se gana, qué se pierde y qué queda como deuda.

## Cuándo se reconsideraría
La señal concreta que haría cambiar esta decisión.
```
