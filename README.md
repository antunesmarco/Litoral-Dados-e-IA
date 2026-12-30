# Litoral Dados e IA

Projeto de demonstração: lakehouse de vendas e catálogo da **Rede Farmácias Litoral** (cliente, marcas e dados
fictícios), com enriquecimento do catálogo por LLM e um assistente para gerentes de loja que consulta vendas e
lança promoções, com aprovação humana quando uma regra de negócio exige.

Roda inteiro numa máquina, sem nuvem e sem chave de API: o provedor `fake` é uma linha de base por regras que
fala o mesmo protocolo dos LLMs. Com uma chave, o mesmo código usa Bedrock, Azure OpenAI, OpenAI ou Anthropic.

## Como rodar

```bash
python -m venv .venv && source .venv/bin/activate
make setup          # instala
make pipeline       # gera dados fictícios e roda bronze -> silver -> LLM -> gold
make test           # 51 testes: dados, qualidade, LLM, guardrails, acesso, human in the loop
make evals          # evals do LLM com gate (sai com erro abaixo dos limites)
make ask Q="Quais os 5 produtos mais vendidos em dezembro de 2026?"
make demo-hitl      # ação automática, ações que pedem aprovação e ação recusada
make aprovacoes     # tela web para aprovar: http://localhost:8765
```

Para usar um LLM de verdade, copie `.env.example` para `.env`, defina `LLM_PROVIDER`, `LLM_MODEL` e a chave, e
instale o extra do provedor (`pip install -e ".[anthropic]"`, `".[openai]"` ou `".[bedrock]"`).
Para receber o pedido de aprovação no celular, defina `NTFY_TOPIC` e assine o mesmo tópico no app ntfy.

## Mapa do repositório

| Pasta | O que tem |
|---|---|
| `docs/01-requisitos` | backlog refinado com critérios técnicos, DoR, DoD, proposta técnica |
| `docs/02-arquitetura` | especificação com diagramas de contexto, componentes, sequência, classes, estados, ER e implantação; ADRs |
| `docs/03-operacao` | SLOs, runbook, catálogo gerado |
| `docs/04-devops` | uso do Azure DevOps (Boards, Repos, Pipelines, Test Plans, Dashboards) |
| `contracts/` | contratos de dados: esquema, regras, dono, PII |
| `config/` | SLA, papéis de acesso, regras de aprovação, preços de LLM |
| `src/litoral/pipeline` | bronze, silver, enriquecimento LLM, gold, qualidade, linhagem, orquestração |
| `src/litoral/llm` | contrato de LLM, provedores, custo e orçamento, prompts versionados, linha de base |
| `src/litoral/agent` | agente com ferramentas, guardrails, política de ações, aprovação humana |
| `src/litoral/governance` | controle de acesso por papel, catálogo |
| `src/litoral/observability` | logs JSON com trace_id e spans, métricas |
| `skills/` | skills do agente (SKILL.md): orientações de guardrail versionadas, ligadas às regras em código |
| `evals/` | conjuntos rotulados, limites e o executor das evals |
| `infra/` | Terraform AWS e Unity Catalog (Databricks) |
| `azure-pipelines.yml` | CI, DataOps, Evals, Publicar |

`docs/mapa-requisitos.md` liga cada requisito da vaga ao arquivo que o atende.
