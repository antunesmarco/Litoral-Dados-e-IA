# Como o projeto usa o Azure DevOps

## Boards
- Hierarquia: Épico E-01, Features F-01 a F-03, User Stories US-01 a US-08 (ver `docs/01-requisitos/backlog.md`).
- Template de User Story com os campos: Critérios de aceite do PO, Critérios técnicos de aceite (dados e IA),
  Dependências, Riscos técnicos e checklist da Definition of Ready.
- Regra do board: o card só passa de "Novo" para "Pronto para sprint" com a Definition of Ready marcada.

## Repos
- Branch por história (`feature/US-06-aprovacao-humana`), PR obrigatório com um revisor, link do work item (AB#123)
  e o template `.azuredevops/pull_request_template.md`.
- Política de branch na main: build de validação verde (stages CI e Evals da linha de base).

## Pipelines
`azure-pipelines.yml` com quatro estágios:
1. CI: ruff, bandit, pytest com JUnit e cobertura.
2. DataOps: gera dados, roda o pipeline de ponta a ponta, publica linhagem e logs.
3. Evals: linha de base em todo PR; modelo real só na main, com segredos do variable group ligado ao Key Vault.
4. Publicar: wheel no Azure Artifacts.

## Test Plans
- Cada teste tem o marcador `@pytest.mark.us("US-xx")`. O `PublishTestResults` publica os resultados, e cada
  caso de teste manual do plano é associado ao teste automatizado correspondente ("Associate automation").
- Plano de teste da sprint: um suite por história, com os cenários de human in the loop como testes de aceite.

## Dashboards
- Burndown da sprint, tendência de testes do pipeline, taxa de aprovação das evals (artefato `evals-llm`),
  e um widget de consulta para bugs de dado abertos.
