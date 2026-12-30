# ADR-0002 Provedor de LLM atrás de um contrato único e protocolo JSON

Status: aceito · Data: 2026-12-30

## Contexto
O cliente pode estar em AWS (Bedrock), Azure (Azure OpenAI) ou usar a Anthropic direto. Preço e qualidade dos
modelos mudam rápido.

## Decisão
Interface `LLMClient` com quatro implementações e uma linha de base por regras (`BaselineLLM`). O agente usa um
protocolo JSON próprio em vez da API de tool calling de cada provedor. Todo uso passa por `TrackedLLM`
(custo, orçamento, retry, logs).

## Consequências
- Trocar de modelo é configuração; a escolha é feita pelas evals, não por preferência.
- O protocolo JSON perde recursos nativos (chamadas paralelas, streaming de ferramenta); aceitável para o volume do caso.
- A linha de base permite CI sem custo e sem segredo, e mostra quanto o LLM ganha sobre regras.
