# ADR-0004 Evals como gate do CI

Status: aceito · Data: 2026-12-30

## Contexto
Mudança de prompt, de modelo ou de ferramenta pode piorar o resultado sem quebrar nenhum teste unitário.

## Decisão
Conjuntos rotulados versionados (`evals/datasets`), métricas de qualidade, segurança, custo e latência, e limites
em `evals/thresholds.yaml`. Em todo PR roda a linha de base (sem custo); na main roda o modelo real e reprova o
build abaixo dos limites. Resultados ficam em `evals/results` com a versão do prompt e o modelo.

## Consequências
- Comparar prompt v1 x v2 ou dois modelos vira um comando.
- Os conjuntos precisam crescer com os erros vistos em produção (cada incidente vira caso de eval).
- Próximo passo: LLM como juiz para respostas abertas e registro dos experimentos no MLflow.
