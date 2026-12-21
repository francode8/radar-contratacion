# Atajos del proyecto. Ejecuta `make` (o `make help`) para ver la lista.
.DEFAULT_GOAL := help
.PHONY: help setup lint format test hooks check clean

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

clean: ## Borra cachés locales (no toca data/ ni .venv/)
	rm -rf .pytest_cache .ruff_cache
	find src tests -type d -name __pycache__ -prune -exec rm -rf {} +
