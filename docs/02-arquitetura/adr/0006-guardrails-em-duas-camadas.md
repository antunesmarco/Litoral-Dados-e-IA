# ADR-0006 Guardrails em duas camadas: regras determinísticas e skills do agente

Status: aceito · Data: 2026-12-30

## Contexto
Regra em código é previsível e testável, mas não cobre nuance (pedir o dado que falta, explicar uma alçada,
não sugerir dividir um desconto). Orientação em prompt cobre nuance, mas o modelo pode errar ou ser enganado.

## Decisão
Duas camadas que se complementam:
1. **Skills** (`skills/*/SKILL.md`, formato Agent Skills): orientações versionadas, com dono, carregadas conforme a
   pergunta (`agent/skills.py`); as sempre ativas entram em toda conversa e o modelo pode ler outras com a
   ferramenta `ler_skill`. São quatro: segurança e privacidade, limites farmacêuticos, política de descontos e
   respostas com dados.
2. **Regras determinísticas** em código: `guardrails.py` (entrada e saída), `access.py` (dados), `actions.py`
   (alçada de ação) e limites do laço do agente.

Cada skill declara em `regras_deterministicas` quais regras de código a garantem, e `tests/test_skills.py` confere
que elas existem e que a regra vale mesmo sem skill nenhuma.

## Consequências
- Mudar uma orientação é editar Markdown revisado em PR, medido nas evals (`skills_corretas`).
- O que não pode acontecer nunca depende só do modelo seguir a skill.
- A linha de base por regras não lê skills; o efeito delas sobre o comportamento é medido com o modelo real.
