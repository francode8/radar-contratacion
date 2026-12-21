# F0 · Cimientos — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** dejar un repositorio profesional listo para trabajar: git con flujo de ramas, entorno Python reproducible, una primera pieza probada (el alcance configurable), hooks de calidad, CI y documentos de trabajo.

**Arquitectura:** paquete Python `radar` con estructura `src/`, gestionado con uv. El alcance del radar vive en `config/alcance.yml` y se valida con `radar.alcance.cargar_alcance()`. La calidad se impone igual en local (pre-commit + `make check`) y en GitHub Actions (`ci.yml`).

**Stack:** Python 3.13 · uv 0.13 · PyYAML · pytest · ruff · pre-commit · detect-secrets · GitHub Actions.

**Spec:** [docs/plan_de_trabajo.md §5 F0](../plan_de_trabajo.md#f0--cimientos-semana-1) y [docs/diseno_tecnico.md](../diseno_tecnico.md) (§5 estructura, §6 fuentes y departamentos, §12 automatización).

## Restricciones globales

- Python **3.13**, fijado en `.python-version` (uv ya tiene 3.13.18 instalado).
- `uv.lock` versionado; el CI instala con `uv sync --locked`.
- Versiones fijadas: `actions/checkout@v7`, `astral-sh/setup-uv@v10`, `pre-commit-hooks v6.0.0`, `ruff-pre-commit v0.17.8`, `detect-secrets v1.5.0`.
- Nombres en español y `snake_case`. Commits con Conventional Commits en español y el trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Nunca en Git: `data/` (salvo `data/README.md`), `.env`, `*.duckdb`, `*.pbix`, cachés.
- Identidad git **local al repo**: `francode8` / `354748412+francode8@users.noreply.github.com`, para no exponer el correo personal en un repo público.
- Departamentos con los valores exactos de SECOP II: `Atlántico`, `Bolívar`, `Cesar`, `Córdoba`, `La Guajira`, `Magdalena`, `Sucre`, `San Andrés, Providencia y Santa Catalina`.
- IDs de datasets: contratos `jbjy-vk9h`, procesos `p6dx-8zbt`, adiciones `cb9c-h8sn`, modificaciones `u8cx-r425`, proveedores `qmzu-gj57`.
- Licencia MIT para el código; los datos derivados van con CC BY-SA 4.0 y atribución a Colombia Compra Eficiente.
- Todo comando debe funcionar en la ruta actual, que tiene espacios y tildes.

## Foco de revisión

1. Departamento escrito sin tilde o con otras mayúsculas (`Atlantico`, `ATLÁNTICO`): debe fallar con un error claro, porque la API devolvería 0 filas sin avisar → Task 3, `test_departamento_sin_tilde_falla`.
2. Tilde en forma Unicode descompuesta (NFD, frecuente al copiar desde PDF o macOS): se normaliza a NFC y se acepta → Task 3, `test_departamento_en_nfd_se_normaliza`.
3. YAML vacío, inexistente o sin una clave obligatoria: `ErrorDeAlcance` que nombra el problema → Task 3, `test_yaml_vacio_falla`, `test_archivo_inexistente_falla`, `test_clave_obligatoria_faltante_falla`.
4. Un token pegado por error en un archivo versionado: el hook de secretos bloquea el commit → Task 4, paso de verificación con un secreto falso.
5. Ruta con espacios y tildes: `make check` funciona desde ella → Task 4, verificación final.

---

### Task 1: Repositorio git e higiene base

**Archivos:**
- Crear: `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example`, `data/README.md`, `LICENSE`

**Interfaces:**
- Produce: rama `main` con un commit inicial de documentos; rama de trabajo `chore/f0-cimientos`.

- [ ] **Paso 1:** `git init -b main`; configurar la identidad local de las restricciones globales.
- [ ] **Paso 2:** commit inicial en `main` solo con `docs/` (los tres documentos de planeación y este plan): `docs: documentos de planeación v0.1`.
- [ ] **Paso 3:** `git switch -c chore/f0-cimientos`.
- [ ] **Paso 4:** escribir `.gitignore` (Python, `.env`, `data/*` con excepción `!data/README.md`, `*.duckdb*`, `transform/target|dbt_packages|logs`, `*.pbix`, `powerbi/**/.pbi/cache.abf` y `localSettings.json`, `.DS_Store`, `.ipynb_checkpoints`), `.gitattributes` (`* text=auto`; LF para `Makefile` y `*.sh`; binarios: parquet, duckdb, pbix, png, jpg, pdf), `.editorconfig`, `.env.example` (`SOCRATA_APP_TOKEN=`, `SAL_SEUDONIMOS=` con instrucciones), `data/README.md` (capas raw/warehouse/export) y `LICENSE` MIT (titular: `francode8`).
- [ ] **Paso 5: verificar.**
  Ejecutar: `git check-ignore -v .env data/raw/x.parquet data/warehouse/radar.duckdb informe.pbix`
  Esperado: las cuatro rutas aparecen como ignoradas. `git check-ignore data/README.md` no devuelve nada.
- [ ] **Paso 6:** commit `chore(repo): higiene base de git y licencia`.

### Task 2: Entorno Python y paquete

**Archivos:**
- Crear: `.python-version`, `pyproject.toml`, `uv.lock`, `src/radar/__init__.py`

**Interfaces:**
- Produce: paquete importable `radar` con `radar.__version__: str` (leído de los metadatos del paquete).

- [ ] **Paso 1:** `uv python pin 3.13`.
- [ ] **Paso 2:** `pyproject.toml`: proyecto `radar-contratacion` 0.0.1, `requires-python = ">=3.13"`, backend `uv_build` con `module-name = "radar"`; ruff (`line-length = 100`, `target-version = "py313"`, reglas `E F W I UP B SIM RUF` ignorando `RUF001-003` por la tipografía en español); pytest (`testpaths = ["tests"]`, `addopts = "-ra --strict-markers"`).
- [ ] **Paso 3:** `uv add pyyaml` y `uv add --dev pytest ruff pre-commit`.
- [ ] **Paso 4: verificar.**
  Ejecutar: `uv run python -c "import radar; print(radar.__version__)"`
  Esperado: `0.0.1`
- [ ] **Paso 5:** commit `build: entorno Python 3.13 con uv y paquete radar`.

### Task 3: Alcance configurable

**Archivos:**
- Crear: `config/alcance.yml`, `src/radar/alcance.py`
- Prueba: `tests/test_alcance.py`

**Interfaces:**
- Produce (lo usará la extracción en F3):
  - `class ErrorDeAlcance(ValueError)`
  - `@dataclass(frozen=True) class Dataset: clave: str; id: str; nombre: str; filtro_departamento: str | None = None`
  - `@dataclass(frozen=True) class Alcance: departamentos: tuple[str, ...]; region_caribe: tuple[str, ...]; anio_desde: int; anio_tendencias_desde: int; datasets: dict[str, Dataset]`
  - `RUTA_ALCANCE_POR_DEFECTO: Path` → `<raíz del repo>/config/alcance.yml`
  - `def cargar_alcance(ruta: Path | None = None) -> Alcance`

Reglas de validación: claves obligatorias `departamentos`, `region_caribe`, `anio_desde`, `anio_tendencias_desde`, `datasets`; textos recortados y normalizados a NFC; `departamentos` no vacío, sin duplicados y contenido en `region_caribe` (comparación exacta); `2015 <= anio_desde <= anio_tendencias_desde`; datasets obligatorios `contratos`, `procesos`, `adiciones`, `modificaciones`, `proveedores`; cada `id` cumple `^[a-z0-9]{4}-[a-z0-9]{4}$`. Todo error es `ErrorDeAlcance` con un mensaje que nombra el valor o la clave problemática.

- [ ] **Paso 1: escribir las pruebas que fallan.** Un fixture `escribir_alcance(tmp_path)` que vuelca un diccionario válido con `yaml.safe_dump(..., allow_unicode=True)` y deja a cada prueba modificarlo.

```python
def test_alcance_del_repositorio_es_valido():
    a = cargar_alcance()
    assert a.departamentos == ("Atlántico",)
    assert a.region_caribe == (
        "Atlántico",
        "Bolívar",
        "Cesar",
        "Córdoba",
        "La Guajira",
        "Magdalena",
        "Sucre",
        "San Andrés, Providencia y Santa Catalina",
    )
    assert (a.anio_desde, a.anio_tendencias_desde) == (2015, 2021)
    assert {k: d.id for k, d in a.datasets.items()} == {
        "contratos": "jbjy-vk9h",
        "procesos": "p6dx-8zbt",
        "adiciones": "cb9c-h8sn",
        "modificaciones": "u8cx-r425",
        "proveedores": "qmzu-gj57",
    }
    assert a.datasets["contratos"].filtro_departamento == "departamento"
    assert a.datasets["procesos"].filtro_departamento == "departamento_entidad"
    assert a.datasets["adiciones"].filtro_departamento is None
```

  Más estas pruebas, cada una con `pytest.raises(ErrorDeAlcance, match=<valor o clave>)` salvo la de NFD:
  `test_departamento_sin_tilde_falla` (`"Atlantico"`), `test_departamento_en_nfd_se_normaliza` (entra `unicodedata.normalize("NFD", "Atlántico")`, sale `("Atlántico",)`), `test_departamento_duplicado_falla`, `test_id_de_dataset_invalido_falla` (`"jbjy-vk9"`), `test_falta_dataset_obligatorio_falla` (sin `procesos`), `test_clave_obligatoria_faltante_falla` (sin `datasets`), `test_anios_inconsistentes_falla` (2022 > 2021), `test_yaml_vacio_falla`, `test_archivo_inexistente_falla`.

- [ ] **Paso 2: verificar que fallan.**
  Ejecutar: `uv run pytest tests/test_alcance.py -v`
  Esperado: error de importación (`radar.alcance` no existe).
- [ ] **Paso 3:** escribir `config/alcance.yml` (Atlántico activo; los otros siete comentados como v1.0; `region_caribe` con los ocho; años 2015 y 2021; los cinco datasets con nombre oficial y filtro) e implementar `src/radar/alcance.py` con las interfaces de arriba.
- [ ] **Paso 4: verificar que pasan.**
  Ejecutar: `uv run pytest -v`
  Esperado: 10 pruebas en verde.
- [ ] **Paso 5:** commit `feat(config): alcance del radar validado (departamentos y datasets)`.

### Task 4: Calidad de código y Makefile

**Archivos:**
- Crear: `.pre-commit-config.yaml`, `.secrets.baseline`, `Makefile`

- [ ] **Paso 1:** `.pre-commit-config.yaml` con: `pre-commit-hooks v6.0.0` (`trailing-whitespace` con `--markdown-linebreak-ext=md`, `end-of-file-fixer`, `mixed-line-ending --fix=lf`, `check-yaml`, `check-toml`, `check-merge-conflict`, `check-added-large-files --maxkb=500`, `detect-private-key`), `ruff-pre-commit v0.17.8` (`ruff-check --fix`, `ruff-format`) y `detect-secrets v1.5.0` con `--baseline .secrets.baseline`, excluyendo `uv.lock`.
- [ ] **Paso 2:** generar `.secrets.baseline` con detect-secrets 1.5.0 usando la misma exclusión.
- [ ] **Paso 3:** `Makefile` con `help` (por defecto, lista los objetivos comentados con `##`), `setup` (`uv sync` + `pre-commit install`), `lint`, `format`, `test`, `hooks` (`pre-commit run --all-files`), `check` (`hooks` + `test`, lo mismo que el CI) y `clean`.
- [ ] **Paso 4: verificar el bloqueo de secretos.** Crear un archivo temporal con una clave falsa de AWS (`AKIA` + 16 caracteres), añadirlo al índice y ejecutar `uv run pre-commit run detect-secrets --files <archivo>`.
  Esperado: el hook falla y señala el archivo. Después se borra el archivo y se saca del índice.
- [ ] **Paso 5: verificar todo.**
  Ejecutar: `make setup && make check` desde la ruta actual (con espacios y tildes).
  Esperado: todos los hooks en `Passed` y las pruebas en verde.
- [ ] **Paso 6:** commit `chore(calidad): pre-commit, detector de secretos y Makefile`.

### Task 5: CI y plantillas de GitHub

**Archivos:**
- Crear: `.github/workflows/ci.yml`, `.github/pull_request_template.md`, `.github/ISSUE_TEMPLATE/tarea.yml`, `.github/ISSUE_TEMPLATE/hallazgo_datos.yml`, `.github/ISSUE_TEMPLATE/config.yml`

- [ ] **Paso 1:** `ci.yml`: se dispara en `pull_request` y en `push` a `main`; `permissions: contents: read`; `concurrency` por ref con cancelación; un job `calidad` en `ubuntu-latest` (timeout 15 min): checkout → setup-uv con `enable-cache: true` → `uv sync --locked` → `uv run pre-commit run --all-files --show-diff-on-failure` → `uv run pytest`.
- [ ] **Paso 2:** plantilla de PR (qué cambia · por qué · cómo se probó · evidencia · checklist: `make check`, documentación, sin datos personales ni secretos, lenguaje responsable, puedo explicar cada línea, bitácora).
- [ ] **Paso 3:** formularios de issue: *Tarea* (fase F0–F10, objetivo, terminado cuando, qué debo poder explicar) y *Hallazgo de calidad de datos* (dataset, campo, descripción, ejemplo con `id_contrato`, impacto, tratamiento propuesto).
- [ ] **Paso 4: verificar.**
  Ejecutar: `uvx --from actionlint-py actionlint` y `make hooks`
  Esperado: sin errores.
- [ ] **Paso 5:** commit `ci: pruebas y hooks en cada PR; plantillas de PR e issues`.

### Task 6: Documentos de trabajo y README

**Archivos:**
- Crear: `README.md`, `docs/bitacora.md`, `docs/decisiones/README.md`, `docs/decisiones/ADR-001-duckdb.md`, `docs/decisiones/ADR-002-dbt.md`

- [ ] **Paso 1:** README: pregunta, insignia de CI, párrafo de qué es, aviso de uso responsable (texto del diseño técnico §11), tabla de estado por fase (F0 en curso), cómo empezar (`make setup`, `.env`, `make check`), estructura, enlaces a documentos, licencia y fuente de datos.
- [ ] **Paso 2:** bitácora con formato fijo (fecha · fase · qué hice · qué aprendí · qué decidí y por qué) y la primera entrada de F0.
- [ ] **Paso 3:** índice y plantilla de ADR; ADR-001 (DuckDB) y ADR-002 (dbt) en estado *Aceptada*, con opciones descartadas y cuándo se reconsideraría; ADR-003 a 005 listados como pendientes con su fase.
- [ ] **Paso 4: verificar.** `make check` en verde y los enlaces relativos del README apuntan a archivos existentes.
- [ ] **Paso 5:** commit `docs: README, bitácora y registro de decisiones`.

### Task 7: Revisión cruzada y paso a GitHub

- [ ] **Paso 1:** revisión independiente de la rama con Codex (`gpt-6.3-astra`, esfuerzo `ultra`, solo lectura) contra `main`.
- [ ] **Paso 2:** clasificar hallazgos (corregir · descartar con motivo) y aplicar las correcciones en commits `fix(...)`.
- [ ] **Paso 3 (requiere tu permiso):** crear `francode8/radar-contratacion` público, subir `main` y la rama, abrir el PR, esperar CI en verde y fusionar con *squash*. Después: proteger `main`, crear etiquetas y milestones F0–F10.
- [ ] **Paso 4 (solo tú):** token de datos.gov.co en `.env` y como *secret* (`gh secret set SOCRATA_APP_TOKEN`); tablero de GitHub Projects (en la web, o con `gh auth refresh -s project`, porque el token actual no tiene ese permiso); decidir e instalar el entorno de Power BI.
