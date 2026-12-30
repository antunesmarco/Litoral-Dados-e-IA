# Definition of Done

## Para toda entrega
- Critérios de aceite atendidos e demonstrados ao PO.
- Código revisado por outra pessoa, com testes no mesmo PR, CI verde (lint, bandit, pytest).
- Documentação, runbook e ADR (se houve decisão de arquitetura) atualizados.

## Para entregas de dados
- Contrato de dados atualizado e todas as regras de qualidade passando.
- Volumetria dentro do esperado e SLA de carga atendido na execução de homologação.
- Linhagem registrada e catálogo regenerado.
- Nenhum dado pessoal fora das camadas e papéis permitidos.

## Para entregas de IA
- Evals acima de `evals/thresholds.yaml`, com resultado publicado no pipeline.
- Guardrails cobertos por testes, incluindo casos adversariais; skill nova ou alterada aponta a regra de código que a garante.
- Custo por execução estimado e orçamento configurado.
- Versão do prompt registrada e changelog preenchido.
- Ações com efeito no negócio passam pela política e têm aprovação humana onde a regra exige.
