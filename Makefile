# Atalhos. Todos rodam offline com o LLM simulado (LLM_PROVIDER=fake) se nenhuma variável for definida.
# Usa o ambiente virtual .venv, criado pelo make setup com o python3 da máquina.
VENV ?= .venv
PY ?= $(VENV)/bin/python
DATA_DATE ?= 2026-12-29

setup:            ## cria o .venv e instala o projeto e as ferramentas de desenvolvimento
	test -x $(PY) || python3 -m venv $(VENV)
	$(PY) -m pip install -e ".[dev]"

data:             ## gera os arquivos de origem fictícios em data/landing
	$(PY) -m litoral.data.generate

pipeline: data    ## roda bronze -> silver -> enriquecimento LLM -> gold com qualidade, linhagem e SLA
	$(PY) -m litoral.pipeline.orchestrator --data-date $(DATA_DATE)

test:             ## testes unitários, de dados e de guardrails
	$(PY) -m pytest -q

evals:            ## evals do LLM (extração e agente); falha se ficar abaixo de evals/thresholds.yaml
	$(PY) -m evals.run_evals

ask:              ## pergunta ao assistente: make ask Q="Quais os 5 produtos mais vendidos em dezembro de 2026?"
	$(PY) -m litoral.agent.agent "$(Q)"

catalog:          ## gera docs/03-operacao/catalogo.md a partir dos contratos
	$(PY) -m litoral.governance.catalog

lint:
	$(PY) -m ruff check src tests evals && $(PY) -m bandit -q -c pyproject.toml -r src

.PHONY: setup data pipeline test evals ask catalog lint

demo-hitl:        ## roteiro: ação automática, ações que exigem aprovação humana e ação recusada
	$(PY) -m litoral.agent.demo_hitl

aprovacoes:       ## tela web para aprovar ou recusar os pedidos do assistente (http://localhost:8765)
	$(PY) -m litoral.agent.aprovacoes web

demo: pipeline demo-hitl   ## pipeline completo e o roteiro de aprovação humana

.PHONY: demo-hitl aprovacoes demo

# --- Docker -------------------------------------------------------------------------------------------
docker-build:     ## constrói a imagem litoral-dados-ia
	docker compose build

docker-up:        ## roda o pipeline e o roteiro, e deixa a tela de aprovações em http://localhost:8765
	docker compose up -d aprovacoes && docker compose logs preparar

docker-down:      ## para os contêineres (os dados ficam no volume; use docker compose down -v para apagar)
	docker compose down

.PHONY: docker-build docker-up docker-down
