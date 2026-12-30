# Runbook

## A carga falhou por qualidade (DataQualityError)
1. Abra o alerta: ele traz `run_id` e `trace_id`.
2. `SELECT * FROM ops.quality_results WHERE run_id = '<run_id>' AND NOT aprovado` mostra a regra e a tabela.
3. Se o problema é na origem (layout mudou, arquivo truncado), avise o contato técnico do cliente e reprocesse
   depois: a bronze não duplica arquivos já ingeridos.
4. Se a regra estava errada, corrija o contrato em PR, com teste.

## O enriquecimento passou do limite de falhas
1. `SELECT erro, count(*) FROM silver.quarentena_produtos GROUP BY 1`.
2. Respostas fora do esquema costumam indicar troca de modelo ou de prompt: rode
   `python -m evals.run_evals --suite extracao` com a versão atual e a anterior.
3. Volte a versão do prompt em `config/pipeline.yaml` se a nova estiver pior.

## O custo do LLM subiu
1. Some `cost_usd` dos eventos `llm.call.end` por `prompt` e `model`.
2. Confira se o cache está funcionando (`enriquecidos_agora` deve ser perto de zero em dias sem produtos novos).

## Pedido de aprovação parado
1. `python -m litoral.agent.aprovacoes listar`.
2. Pedidos com mais de 24 horas viram EXPIRADA na próxima tentativa de decisão; o gerente precisa pedir de novo.

## Incidente de segurança no assistente (resposta indevida)
1. Pegue o `trace_id` da conversa e recupere todos os eventos em `logs/agent.jsonl`.
2. Transforme a pergunta em caso de eval em `evals/datasets/agente.jsonl` antes de corrigir.
