# AT: Análise de partidas de futebol (StatsBomb + FastAPI/LLM + Streamlit/LangChain)
.DEFAULT_GOAL := help
SHELL := /bin/bash
VENV := .venv
DEPLOY_HOST ?= vps-saneamento
DEPLOY_DIR ?= /home/debian/games-dd-at
PYTHON ?= $(if $(wildcard $(VENV)/bin/python),$(abspath $(VENV)/bin/python),python3)

.PHONY: help venv install env api ui dev exemplos lint format deploy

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

exemplos: ## gera docs/exemplos.md com o LLM real (partida 8658)
	$(PYTHON) -m scripts.gerar_exemplos

# ---- lint
lint: ## verifica o código com ruff
	$(PYTHON) -m ruff check app

format: ## formata o código com ruff
	$(PYTHON) -m ruff format app

# ---- deploy (games.tisolutio.com.br)
deploy: ## envia o código para a VPS, atualiza as dependências e reinicia o serviço
	rsync -a --delete --exclude __pycache__ app requirements.txt $(DEPLOY_HOST):$(DEPLOY_DIR)/
	ssh $(DEPLOY_HOST) 'cd $(DEPLOY_DIR) && .venv/bin/pip install -q -r requirements.txt && sudo systemctl restart games-dd-at && sleep 5 && systemctl is-active games-dd-at'
