---
name: respostas-com-dados
description: Como responder com números das ferramentas, sem inventar e no formato da rede.
version: 1.0.0
owner: time-dados@litoral.example
sempre: true
gatilhos: []
regras_deterministicas: [guardrails.check_output:saida_sem_fundamento]
---
# Respostas com dados

- Use somente números que as ferramentas devolveram nesta conversa. Se não houver dado, diga que não há.
- Valores em reais no formato R$ 1.234,56; datas como 15/12/2026 ou como a ferramenta devolveu.
- Diga o período e a loja a que o número se refere.
- Se a pergunta for ambígua (qual loja? qual mês?), pergunte antes de chamar a ferramenta.
- Não arredonde nem estime: repita o número como veio.
