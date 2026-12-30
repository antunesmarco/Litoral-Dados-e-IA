#!/bin/sh
# Comandos do contêiner, os mesmos nomes dos alvos do Makefile:
#   demo | data | pipeline | test | evals | lint | catalog | demo-hitl | aprovacoes | ask "pergunta"
# Qualquer outro comando roda como está (ex.: python -m litoral.agent.aprovacoes listar).
set -e
DATA_DATE="${DATA_DATE:-2026-12-29}"
cmd="${1:-demo}"
[ "$#" -gt 0 ] && shift

case "$cmd" in
  data)       exec python -m litoral.data.generate ;;
  pipeline)   python -m litoral.data.generate
              exec python -m litoral.pipeline.orchestrator --data-date "$DATA_DATE" ;;
  demo)       python -m litoral.data.generate
              python -m litoral.pipeline.orchestrator --data-date "$DATA_DATE"
              exec python -m litoral.agent.demo_hitl ;;
  test)       exec python -m pytest -q "$@" ;;
  evals)      exec python -m evals.run_evals "$@" ;;
  lint)       ruff check src tests evals
              exec bandit -q -c pyproject.toml -r src ;;
  catalog)    exec python -m litoral.governance.catalog ;;
  demo-hitl)  exec python -m litoral.agent.demo_hitl ;;
  aprovacoes) exec python -m litoral.agent.aprovacoes web "$@" ;;
  listar)     exec python -m litoral.agent.aprovacoes listar ;;
  ask)        exec python -m litoral.agent.agent "$*" ;;
  *)          exec "$cmd" "$@" ;;
esac
