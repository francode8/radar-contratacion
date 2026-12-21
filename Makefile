# Atajos del proyecto. Ejecuta `make` (o `make help`) para ver la lista.
.DEFAULT_GOAL := help
.PHONY: help setup lint format test hooks check muestra perfil clean

# Si existe .env, uv lo carga (ahí va SOCRATA_APP_TOKEN); si no, se trabaja sin token.
ENV_FILE := $(if $(wildcard .env),--env-file .env)

help: ## Muestra esta ayuda
	@grep -E '^[a-z_-]+:.*## ' Makefile | awk 'BEGIN {FS = ":.*## "}; {printf "  %-8s %s\n", $$1, $$2}'

setup: ## Instala dependencias (uv sync --locked) y activa los hooks de git
	uv sync --locked
	uv run --locked pre-commit install

lint: ## Revisa el código con ruff, sin modificar nada
	uv run --locked ruff check .
	uv run --locked ruff format --check .

format: ## Corrige y formatea el código con ruff
	uv run --locked ruff check --fix .
	uv run --locked ruff format .

test: ## Corre las pruebas
	uv run --locked pytest

hooks: ## Corre todos los hooks de pre-commit sobre el repo
	uv run --locked pre-commit run --all-files --show-diff-on-failure

check: hooks test ## Lo mismo que el CI: hooks + pruebas

muestra: ## Descarga la muestra de la F1 (Atlántico, 2025) a data/exploracion/
	uv run --locked $(ENV_FILE) python -m radar.exploracion.muestra

perfil: ## Corre sql/exploracion/ sobre la muestra (resultados en data/exploracion/resultados/)
	uv run --locked python -m radar.exploracion.consultas sql/exploracion/*.sql

clean: ## Borra cachés locales (no toca data/ ni .venv/)
	rm -rf .pytest_cache .ruff_cache
	find src tests -type d -name __pycache__ -prune -exec rm -rf {} +
