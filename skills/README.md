# Skills do assistente

Cada pasta é uma skill no formato de Agent Skills: um `SKILL.md` com cabeçalho YAML (`name`, `description`,
`version`, `owner`, `gatilhos`, `sempre`) e, no corpo, as orientações que o modelo deve seguir.

Como o agente usa (src/litoral/agent/skills.py):
- As skills com `sempre: true` entram em toda conversa.
- As outras entram quando a pergunta tem uma das palavras de `gatilhos`.
- O catálogo com nome e descrição de todas fica no prompt, e o modelo pode pedir uma skill inteira
  com a ferramenta `ler_skill` (divulgação progressiva).

Skill é orientação, não garantia: ela melhora o comportamento do modelo, mas o que não pode acontecer de jeito
nenhum é barrado por regra determinística em código (guardrails.py, access.py, actions.py), com teste.
Toda mudança de skill passa por PR e pelas evals, como um prompt.
