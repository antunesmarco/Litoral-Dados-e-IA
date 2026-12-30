# Litoral Dados e IA

Projeto de demonstração: lakehouse de vendas e catálogo da **Rede Farmácias Litoral** (cliente, marcas e dados
fictícios), com enriquecimento do catálogo por LLM e um assistente para gerentes de loja que consulta vendas e
lança promoções, com aprovação humana quando uma regra de negócio exige.

Roda inteiro numa máquina, sem nuvem e sem chave de API: o provedor `fake` é uma linha de base por regras que
fala o mesmo protocolo dos LLMs. Com uma chave, o mesmo código usa Bedrock, Azure OpenAI, OpenAI ou Anthropic.

## Como rodar

```bash
make setup          # cria o .venv com python3 e instala (no Ubuntu: sudo apt install python3-venv make)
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

## Rodar com Docker

Precisa só do Docker (com o Compose). Tudo roda offline, com o LLM simulado.

```bash
docker compose up -d --build aprovacoes   # gera os dados, roda o pipeline e o roteiro, e abre a tela
docker compose logs preparar              # mostra o roteiro: ação automática, duas pendentes e uma recusada
```

A tela de aprovações fica em http://localhost:8765. Outros comandos rodam num contêiner avulso:

```bash
docker compose run --rm app test     # 51 testes
docker compose run --rm app evals    # evals com os limites de evals/thresholds.yaml
docker compose run --rm app lint     # ruff e bandit
docker compose run --rm app listar   # pedidos de aprovação
docker compose run --rm app ask "Quais os 5 produtos mais vendidos em dezembro de 2026?"
docker compose down -v               # para tudo e apaga os volumes de dados e logs
```

Para um modelo real, crie o `.env` a partir do `.env.example` com `LLM_PROVIDER`, `LLM_MODEL` e a chave, e
construa com o SDK do provedor: `EXTRAS=dev,anthropic docker compose build` (ou `openai`, `bedrock`).
A chave entra pelo `.env` na hora de rodar e nunca fica na imagem.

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
| `Dockerfile`, `docker-compose.yml`, `docker/` | imagem e serviços: preparar (pipeline e roteiro), aprovacoes (tela web) e app (comandos) |
| `skills/` | skills do agente (SKILL.md): orientações de guardrail versionadas, ligadas às regras em código |
| `evals/` | conjuntos rotulados, limites e o executor das evals |
| `infra/` | Terraform AWS e Unity Catalog (Databricks) |
| `azure-pipelines.yml` | CI, DataOps, Evals, Publicar |

`docs/mapa-requisitos.md` liga cada requisito da vaga ao arquivo que o atende.
