# ADR-0003 Política em código e aprovação humana para ações do assistente

Status: aceito · Data: 2026-12-30

## Contexto
O assistente pode lançar promoções. Desconto grande mexe com margem; desconto em medicamento tem implicação
regulatória. Um LLM pode ser induzido a pedir algo indevido.

## Decisão
O LLM só pede a ação. Quem decide é `actions.avaliar_desconto`, a partir de `config/regras_acoes.yaml`:
executar, mandar para aprovação humana ou recusar. Pedido pendente notifica o aprovador e só vira promoção
com a decisão de uma pessoa identificada. Uma ação com efeito por conversa, auditoria de toda decisão.
Guardrails de entrada (injeção, PII, orientação médica) e de saída (PII, números sem fundamento).

## Consequências
- Mudar alçada é editar um YAML revisado em PR, não reescrever prompt.
- Os guardrails por expressão regular são uma primeira camada; em produção somam-se um classificador
  (por exemplo, Bedrock Guardrails ou Azure AI Content Safety) e testes adversariais nas evals.

Atualizado pelo ADR-0006: as orientações ao modelo ficam em skills, e as regras deste ADR são a camada determinística.
