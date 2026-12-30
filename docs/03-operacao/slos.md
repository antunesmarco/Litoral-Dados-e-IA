# Níveis de serviço e monitoramento

| Indicador | Meta | Onde medir |
|---|---|---|
| Carga diária concluída | até 06:00, em até 5 minutos | `ops.pipeline_runs.sla_ok`, `config/pipeline.yaml` |
| Atraso dos dados de venda | no máximo 1 dia | regra `freshness` em `contracts/silver.yaml` |
| Regras de qualidade | 100% das regras de severidade error passando | `ops.quality_results` |
| Linhas em quarentena | menos de 2% das vendas do dia | `silver.quarentena_vendas` |
| Falhas no enriquecimento | menos de 10% dos produtos | `silver.quarentena_produtos`, `enrich.max_falhas_percentual` |
| Custo de LLM | até LLM_BUDGET_USD por execução | `custo_llm_usd` no relatório e no log `llm.call.end` |
| Qualidade do assistente | acima de `evals/thresholds.yaml` | evals no Azure Pipelines |
| Latência do assistente | p95 até 8 segundos | evals (`latencia_p95_ms`) e log `agent.ask.end` |
| Pedidos de aprovação | decididos em até 24 horas | `ops.aprovacoes` (status EXPIRADA indica atraso) |

Todo evento de log é JSON com `trace_id`; uma execução do pipeline ou uma conversa do assistente é
reconstituída filtrando por esse campo.
