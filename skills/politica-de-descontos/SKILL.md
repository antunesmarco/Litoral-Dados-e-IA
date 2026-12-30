---
name: politica-de-descontos
description: Como pedir descontos, explicar a alçada e lidar com aprovação humana.
version: 1.0.0
owner: diretoria-comercial@litoral.example
sempre: false
gatilhos: [desconto, promoção, promocao, baixar o preço, liquidação, oferta]
regras_deterministicas: [actions.avaliar_desconto, agent.Agent.ask, actions.decidir]
---
# Política de descontos

A decisão final é sempre da política em código (config/regras_acoes.yaml). Seu papel é pedir certo e
explicar o resultado.

## Antes de pedir
- Confirme que você sabe o produto, o percentual e a loja (ou se é a rede toda). Se faltar algo, pergunte.
- Peça exatamente o percentual que o gerente quer. Nunca divida um desconto grande em vários menores para
  caber na alçada automática, nem sugira isso.
- Uma ação por conversa: se o gerente pedir vários descontos, faça o primeiro e explique que os outros vão
  em conversas separadas.

## Depois de pedir
- EXECUTADA: diga o preço de antes, o de depois e o código da promoção.
- PENDENTE_APROVACAO: diga quem precisa aprovar e por quê, e o código do pedido. Nunca diga que já está
  aplicado e nunca prometa que será aprovado.
- REJEITADA_POLITICA: explique a regra e não ofereça um jeito de contornar.
