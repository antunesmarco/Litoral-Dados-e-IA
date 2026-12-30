# Mapa: requisito da vaga -> onde está no projeto

| Requisito | Onde ver |
|---|---|
| REQ-01 Engenharia e arquitetura de dados em produção | `src/litoral/pipeline/`, `docs/02-arquitetura/arquitetura.md` |
| REQ-02 Liderança técnica | backlog refinado, ADRs, DoR/DoD, PR template |
| REQ-03 Lakehouse, pipelines, medallion e modelo dimensional | `bronze.py`, `silver.py`, `gold.py`, `orchestrator.py`, diagrama ER |
| REQ-04 Esteiras de dados e IA, DataOps | `azure-pipelines.yml`, `quality.py`, `contracts/`, `evals/` |
| REQ-05 Agentes de IA: orquestração, ferramentas, avaliação, guardrails | `agent/agent.py`, `tools.py`, `guardrails.py`, `evals/run_evals.py` |
| REQ-06 Nuvem (AWS) | `infra/terraform-aws/`, `providers.py` (Bedrock) |
| REQ-07 Plataforma moderna de dados | `infra/databricks/unity_catalog.sql`, arquitetura seção 10 |
| REQ-08 Qualidade e governança: catálogo, linhagem, acesso | `contracts/`, `catalog.py`, `lineage.py`, `access.py` |
| REQ-09 Azure DevOps | `azure-pipelines.yml`, `.azuredevops/`, `docs/04-devops/azure-devops.md` |
| REQ-10 Refinamento e estimativa | `docs/01-requisitos/backlog.md` |
| REQ-11 Projeto com cliente | `docs/01-requisitos/proposta-tecnica.md` |
| RESP-02 Definition of Done de dados e IA | `docs/01-requisitos/definition-of-done.md`, `evals/thresholds.yaml` |
| RESP-03 Arquitetura e ADRs | `docs/02-arquitetura/` |
| RESP-04 Revisão, observabilidade, segurança e custo | `observability/`, `llm/base.py`, bandit, `access.py` |
| RESP-06 Riscos e dívida técnica | backlog (dependências e riscos), proposta técnica |
| RESP-09 Templates, DoR, dashboards, documentação | `docs/01-requisitos/definition-of-ready.md`, `docs/04-devops/` |
| RESP-10 Proposta e setup antes do kickoff | `docs/01-requisitos/proposta-tecnica.md` |
| DIF-01 MLOps | prompts versionados (`llm/prompts/`), evals como gate, resultados versionados |
| DIF-02 GenAI com visão de risco | guardrails, aprovação humana, ADR-0003 |
| DIF-03 CI/CD e IaC | `azure-pipelines.yml`, `infra/terraform-aws/` |
| DIF-04 Unity Catalog | `infra/databricks/unity_catalog.sql` |
| Guardrails em duas camadas | `skills/` + `agent/skills.py` (orientação) e `guardrails.py`, `access.py`, `actions.py` (regras), ADR-0006 |
| Human in the loop | `agent/actions.py`, `aprovacoes.py`, `config/regras_acoes.yaml`, `tests/test_human_in_the_loop.py` |
