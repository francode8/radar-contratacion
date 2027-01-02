# Atajos del proyecto. Ejecuta `make` (o `make help`) para ver la lista.
.DEFAULT_GOAL := help
.PHONY: help setup lint format test hooks check muestra perfil sal extract unspsc frescura build umbrales build-sintetico datos-tablero cifras-tablero tablero docs-sintetico calidad validacion resumen export novedades docs pipeline clean

# Si existe .env, uv lo carga: ahí van SOCRATA_APP_TOKEN, que es opcional, y SAL_SEUDONIMOS, sin la
# que dbt no construye nada.
ENV_FILE := $(if $(wildcard .env),--env-file .env)

# Sin ANIO, `make pipeline` baja la foto completa y trabaja en data/. Con ANIO=2025 baja solo los
# contratos firmados ese año, como prueba, y los tres pasos trabajan aparte, en data/prueba/: dbt
# lee la fecha más reciente, y una prueba en la misma carpeta taparía la foto completa.
ANIO ?=
DATOS := $(if $(ANIO),data/prueba,data)
# Todos los pasos reciben las mismas carpetas. Si RADAR_WAREHOUSE solo estuviera en .env, dbt la
# usaría y make export no: saldría otra base.
RAW := $(or $(if $(ANIO),,$(RADAR_RAW)),$(DATOS)/raw)
WAREHOUSE := $(or $(if $(ANIO),,$(RADAR_WAREHOUSE)),$(DATOS)/warehouse/radar.duckdb)
EXPORT := $(or $(if $(ANIO),,$(RADAR_EXPORT)),$(DATOS)/export)
CARPETAS := RADAR_RAW="$(RAW)" RADAR_WAREHOUSE="$(WAREHOUSE)" RADAR_EXPORT="$(EXPORT)"
CREA_CARPETA := @mkdir -p "$$(dirname "$(WAREHOUSE)")"
# make build deja esta marca junto a la base solo si dbt termina bien, y make export y make docs la
# exigen: así no se publica nada que las pruebas rechazaron.
APROBADO := $(WAREHOUSE).aprobada
define EXIGE_BUILD
@test -f "$(APROBADO)" || { \
	echo "Error: el último make build no terminó bien o no se ha corrido." >&2; \
	exit 1; \
}
endef

help: ## Muestra esta ayuda
	@grep -E '^[a-z_-]+:.*## ' Makefile | awk 'BEGIN {FS = ":.*## "}; {printf "  %-15s %s\n", $$1, $$2}'

setup: ## Instala dependencias (uv sync --locked) y activa los hooks de git
	uv sync --locked
	uv run --locked pre-commit install

lint: ## Revisa el código con ruff, sin modificar nada
	uv run --locked ruff check .
	uv run --locked ruff format --check .

format: ## Corrige y formatea el código con ruff
	uv run --locked ruff check --fix .
	uv run --locked ruff format .

# Una tras otra, en GitHub tardan más de nueve minutos, y el CI tiene quince.
# Cada archivo va entero a un proceso, para no armar dos veces lo que sus pruebas comparten.
test: ## Corre las pruebas, repartidas en cuatro procesos
	uv run --locked pytest -n 4 --dist loadscope

hooks: ## Corre todos los hooks de pre-commit sobre el repo
	uv run --locked pre-commit run --all-files --show-diff-on-failure

check: hooks test build-sintetico ## Lo mismo que el CI: hooks, pruebas y dbt sobre datos inventados

muestra: ## Descarga la muestra de la F1 (Atlántico, 2025) a data/exploracion/
	uv run --locked $(ENV_FILE) python -m radar.exploracion.muestra

perfil: ## Corre sql/exploracion/ sobre la muestra (resultados en data/exploracion/resultados/)
	uv run --locked python -m radar.exploracion.consultas sql/exploracion/*.sql

sal: ## Dice si SAL_SEUDONIMOS está lista, sin mostrarla
	@uv run --locked $(ENV_FILE) python -m radar.sal

extract: ## Baja la foto de las cinco fuentes a data/raw/ (unos 40 minutos; con ANIO=2025, solo ese año)
	$(CARPETAS) uv run --locked $(ENV_FILE) python -m radar.extract $(if $(ANIO),--anio $(ANIO))

unspsc: ## Agrega al seed unspsc los nombres de las clases que falten (después de extract)
	$(CARPETAS) uv run --locked $(ENV_FILE) python -m radar.semillas.unspsc

frescura: ## Avisa si la fuente lleva más de diez días sin datos nuevos (después de extract)
	$(CREA_CARPETA)
	$(CARPETAS) uv run --locked $(ENV_FILE) dbt source freshness --project-dir transform --profiles-dir transform

build: ## Corre dbt (modelos y pruebas) y deja la base en data/warehouse/
	@rm -f "$(APROBADO)"
	$(CREA_CARPETA)
	$(CARPETAS) uv run --locked $(ENV_FILE) dbt build --project-dir transform --profiles-dir transform
	@touch "$(APROBADO)"

# No exige que el build haya terminado bien: si cambió la base del IPC, se detiene justo por estos
# umbrales, y este es el arreglo.
umbrales: ## Copia de la base al seed umbrales_valor con qué compara la regla R08 (después de build)
	@$(CARPETAS) uv run --locked python -m radar.semillas.umbrales

# No lee .env, y dbt tampoco debe hacerlo por su cuenta: la muestra es inventada, y su sal también
# (es la de tests/muestra_sintetica.py).
SAL_INVENTADA := sal inventada para las pruebas, nunca para los datos reales
SINTETICO := PYTHON_DOTENV_DISABLED=1 RADAR_RAW=data/ci/raw RADAR_WAREHOUSE=data/ci/warehouse/radar.duckdb SAL_SEUDONIMOS="$(SAL_INVENTADA)"
build-sintetico: ## Corre dbt sobre la muestra inventada de las pruebas, como en el CI (en data/ci/)
	uv run --locked python tests/muestra_sintetica.py data/ci/raw
	@mkdir -p data/ci/warehouse
	$(SINTETICO) uv run --locked dbt build --project-dir transform --profiles-dir transform

TABLERO := PYTHON_DOTENV_DISABLED=1 RADAR_RAW=data/ci/tablero/raw RADAR_WAREHOUSE=data/ci/tablero/warehouse/radar.duckdb SAL_SEUDONIMOS="$(SAL_INVENTADA)"
datos-tablero: ## Arma los datos inventados para ver el tablero, y revisa que no falte ningún caso (en data/ci/tablero/export/)
	uv run --locked python tests/muestra_tablero.py generar data/ci/tablero/raw
	@mkdir -p data/ci/tablero/warehouse
	$(TABLERO) uv run --locked dbt build --project-dir transform --profiles-dir transform
	uv run --locked python -m radar.export.parquet --base data/ci/tablero/warehouse/radar.duckdb --salida data/ci/tablero/export
	uv run --locked python tests/muestra_tablero.py revisar data/ci/tablero/export

cifras-tablero: ## Calcula aparte las cifras del tablero; con LEIDAS=<archivo.csv>, las compara con las de Power BI
	@$(CARPETAS) uv run --locked python -m radar.tablero $(if $(LEIDAS),--leidas "$(LEIDAS)")

# Pide .NET 10 y Node, así que no va en `make check`. Lo que sí va ahí son las pruebas de
# tests/test_tablero_*.py, que leen los mismos archivos.
HERRAMIENTAS := powerbi/herramientas
CONSULTAS := data/ci/tablero/consultas.json
VALIDADOR := $(HERRAMIENTAS)/node_modules/@microsoft/powerbi-report-authoring-cli/dist/cli.js
tablero: ## Revisa el proyecto de Power BI con los lectores de Microsoft (pide .NET 10 y Node)
	npm ci --prefix $(HERRAMIENTAS) --ignore-scripts --no-audit --no-fund
	DOTNET_NOLOGO=1 DOTNET_CLI_TELEMETRY_OPTOUT=1 dotnet run $(HERRAMIENTAS)/modelo.cs -- powerbi/Radar.SemanticModel/definition $(CONSULTAS)
	node $(HERRAMIENTAS)/consultas.cjs $(CONSULTAS)
	node $(VALIDADOR) validate powerbi/Radar.Report --pretty

docs-sintetico: build-sintetico ## Arma la página de dbt con la muestra inventada, como la publica GitHub (en data/ci/docs/)
	$(SINTETICO) uv run --locked dbt docs generate --static --project-dir transform --profiles-dir transform
	$(SINTETICO) uv run --locked python -m radar.documentacion --destino data/ci/docs/index.html

calidad: ## Muestra cuántos registros toca cada regla de calidad (después de build)
	@$(CARPETAS) uv run --locked python -m radar.calidad

# Ya escrita, la hoja solo se lee: contar las respuestas no necesita la base.
validacion: ## Escribe la hoja para comprobar alertas a mano y, ya empezada, dice cómo va (después de build)
	$(if $(wildcard $(DATOS)/validacion/hoja.csv),,$(EXIGE_BUILD))
	@$(CARPETAS) uv run --locked python -m radar.validacion --carpeta $(DATOS)/validacion

resumen: ## Dice qué pruebas pasaron en el último build y qué hacer con la que lo detuvo
	@$(CARPETAS) uv run --locked python -m radar.resumen

export: ## Exporta los marts publicables a data/export/ (Parquet)
	$(EXIGE_BUILD)
	$(CARPETAS) uv run --locked python -m radar.export.parquet

novedades: ## Compara la foto exportada con la publicada: qué cambió y si se puede publicar
	@$(CARPETAS) uv run --locked python -m radar.publicacion revisar

docs: ## Arma la documentación de dbt en data/docs/index.html (después de build)
	$(EXIGE_BUILD)
	$(CARPETAS) uv run --locked $(ENV_FILE) dbt docs generate --static --project-dir transform --profiles-dir transform
	uv run --locked $(ENV_FILE) python -m radar.documentacion --destino $(DATOS)/docs/index.html

# La sal se mira primero: si falta, se sabe antes de los 40 minutos de descarga.
# Un paso por línea: si uno falla, make no corre los siguientes (también con make -j).
# Con ANIO no se mira la frescura: los contratos de un año pasado son viejos a propósito.
pipeline: ## Todo: extract → frescura → build → export (con ANIO=2025, una prueba rápida en data/prueba/)
	$(MAKE) sal
	$(MAKE) extract
	$(if $(ANIO),,$(MAKE) frescura)
	$(MAKE) build
	$(MAKE) export

clean: ## Borra cachés locales y artefactos de dbt (no toca data/ ni .venv/)
	rm -rf .pytest_cache .ruff_cache transform/target transform/logs
	find src tests -type d -name __pycache__ -prune -exec rm -rf {} +
