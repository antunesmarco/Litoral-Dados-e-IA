# Avaliação técnica da proposta e setup antes do kickoff

## Escopo proposto
Lakehouse de vendas e catálogo (bronze, silver, gold), enriquecimento do catálogo com LLM e assistente para
gerentes de loja com ações sob aprovação. MVP em 3 sprints de duas semanas.

## Premissas
- O cliente fornece extração diária do PDV e do cadastro de produtos em arquivo ou API.
- O cliente já tem conta na nuvem (AWS preferencial) e uma plataforma de dados (Databricks, Fabric ou Snowflake).
- Há um conjunto de 200 produtos rotulados pelo time de cadastro para avaliar a extração.
- As alçadas de desconto são definidas pela diretoria comercial e pelo farmacêutico responsável.

## Riscos
| Risco | Impacto | Mitigação |
|---|---|---|
| Layout do PDV muda sem aviso | Carga para | Contrato de dados, quarentena e alerta de volumetria |
| Qualidade do cadastro de origem | Atributos e preços errados | Quarentena, relatório para o time de cadastro |
| Custo do LLM acima do previsto | Orçamento | Cache, orçamento por execução, escolha de modelo por eval |
| Assistente tomar ação indevida | Financeiro e regulatório | Política em código, aprovação humana, auditoria |
| Dado pessoal exposto | LGPD | Pseudonimização na silver, gold sem PII, guardrail de saída |

## Esforço estimado
37 pontos (ver backlog), cerca de 3 sprints para um time de 1 engenharia de dados, 1 ciência de dados/IA e o tech lead.

## Setup técnico antes do kickoff
- [ ] Acesso de leitura às fontes e de escrita nos ambientes dev e hml
- [ ] Projeto no Azure DevOps com board, templates de card, Definition of Ready e repositório
- [ ] Variable group `litoral-llm` ligado ao Key Vault com as chaves do provedor de LLM
- [ ] Infra de dev aplicada (`infra/terraform-aws`) e catálogo criado
- [ ] Conjunto rotulado de produtos recebido
- [ ] Contato técnico do cliente e rito semanal de alinhamento definidos
