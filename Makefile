# AT: Análise de partidas de futebol (StatsBomb + FastAPI/LLM + Streamlit/LangChain)
.DEFAULT_GOAL := help
SHELL := /bin/bash
VENV := .venv
PYTHON ?= $(if $(wildcard $(VENV)/bin/python),$(abspath $(VENV)/bin/python),python3)

.PHONY: help venv install env api ui dev lint format

help: ## mostra a ajuda
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

# ---- ambiente
venv: ## cria o ambiente virtual
	python3 -m venv $(VENV)

install: venv ## instala as dependências (e o ruff para o lint)
	$(VENV)/bin/pip install -r requirements.txt ruff==0.17.6

env: ## cria o .env a partir do .env.example (se não existir)
	@test -f .env || cp .env.example .env

# ---- execução
api: ## sobe a versão FastAPI + LLM
	$(PYTHON) -m uvicorn app.api.main:app --reload

ui: ## sobe a versão Streamlit + LangChain
	$(PYTHON) -m streamlit run app/ui/streamlit_app.py

dev: ## sobe a API e a interface em paralelo
	$(MAKE) --jobs=2 api ui

# ---- lint
lint: ## verifica o código com ruff
	$(PYTHON) -m ruff check app

format: ## formata o código com ruff
	$(PYTHON) -m ruff format app
