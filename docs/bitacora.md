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

## 2026-12-21 · F0 Cimientos

**Qué hice:**
- Repositorio git con `main` protegida por convención: todo entra por rama y PR (`chore/f0-cimientos`).
- Entorno Python 3.13 reproducible con uv: `pyproject.toml` declara, `uv.lock` fija las versiones exactas.
- Primera pieza con pruebas: `config/alcance.yml` y su validador `radar.alcance.cargar_alcance()` (14 casos).
- Hooks de calidad (ruff, detector de secretos) y `make check`, que corre lo mismo que el CI de GitHub Actions.
- Plantillas de PR e issues, y este registro de decisiones y bitácora.

**Qué aprendí:**
- La API de datos.gov.co compara texto exacto: `Atlantico` sin tilde devuelve 0 filas sin dar error. Por eso el alcance se valida antes de descargar nada.
- Una misma letra con tilde puede escribirse de dos formas en Unicode (NFC y NFD); se normaliza a NFC para comparar.
- TDD: primero la prueba, verla fallar por la razón correcta, luego el código mínimo que la hace pasar.
- Un secreto que llega a Git queda en el historial aunque se borre después; el hook lo detiene antes del commit.

**Qué decidí y por qué:**
- DuckDB como base analítica ([ADR-001](decisiones/ADR-001-duckdb.md)) y dbt para la transformación ([ADR-002](decisiones/ADR-002-dbt.md)).
- Identidad de git con el correo *noreply* de GitHub, para no exponer el correo personal en un repositorio público.
