# Backlog refinado

Cliente fictício: Rede Farmácias Litoral, 400 lojas. Demanda que chegou do cliente: "queremos um painel único de
vendas e um assistente que ajude os gerentes de loja, inclusive a lançar promoções".

O refinamento técnico com o PO quebrou a demanda em um épico, três features e oito histórias. O PO escreveu o
quê e o porquê; o tech lead escreveu os critérios técnicos de aceite, a estimativa, as dependências e os riscos.

## Épico E-01: Vendas e catálogo confiáveis, com um assistente para os gerentes

| Feature | Histórias | Pontos |
|---|---|---|
| F-01 Lakehouse de vendas e catálogo | US-01, US-02, US-03 | 13 |
| F-02 Catálogo enriquecido por IA | US-04, US-07 | 8 |
| F-03 Assistente do gerente de loja | US-05, US-06, US-08 | 16 |

## Histórias

### US-01 Ingerir e padronizar as vendas do PDV (5 pontos)
Como analista comercial, quero as vendas de todas as lojas num só lugar e padronizadas, para não consolidar planilhas.

Critérios técnicos de aceite
- Dado um arquivo de vendas do dia, quando o pipeline roda, então a bronze guarda o arquivo como veio, com origem, hash e lote.
- Linhas com quantidade inválida, SKU ou loja inexistente vão para `silver.quarentena_vendas` com o motivo, sem parar o pipeline.
- CPF do cliente nunca aparece em texto na silver: só o hash com sal.
- Testes: `tests/test_pipeline.py` (US-01).

### US-02 Reprocessar sem duplicar (3 pontos)
- Rodar o mesmo lote duas vezes não muda nenhuma contagem e não chama o LLM de novo.
- Testes: `test_reprocessar_nao_duplica`.

### US-03 Qualidade, volumetria, linhagem e SLA de carga (5 pontos)
- Regras do contrato (`contracts/*.yaml`) rodam em cada camada; uma falha de severidade error impede publicar a camada seguinte.
- Volumetria por arquivo entre 20 e 500 linhas; fora disso, alerta.
- A carga diária termina em até 5 minutos e antes das 06:00; estouro gera alerta.
- Linhagem de cada execução em `ops.lineage` e `data/lineage.json`.
- Testes: `tests/test_quality.py`, `test_linhagem_e_execucao_registradas`.

### US-04 Extrair atributos dos produtos com LLM (5 pontos)
Como time de cadastro, quero marca, concentração, forma, embalagem e categoria extraídas da descrição do fornecedor.

- Saída validada por esquema; resposta inválida tem uma segunda chance com o erro e depois vai para quarentena.
- Acurácia por campo de pelo menos 95% e 85% de registros exatos no conjunto rotulado (`evals/datasets/extracao_atributos.jsonl`).
- Cada atributo guarda a versão do prompt e o modelo que o gerou.
- Testes: `tests/test_enrich.py`; evals: `python -m evals.run_evals --suite extracao`.

### US-05 Assistente responde sobre vendas com segurança (8 pontos)
Como gerente de loja, quero perguntar em português como vão as vendas e os produtos mais vendidos.

- O assistente só usa ferramentas com SQL parametrizado e papel `agente_ia` (só leitura da gold).
- Guardrails em duas camadas: skills com as orientações (`skills/`) e regras determinísticas em código; cada skill aponta a regra que a garante.
- Bloqueia prompt injection, pedido de dado pessoal e orientação médica.
- Todo número da resposta precisa ter vindo de uma ferramenta.
- Evals do agente: ferramenta certa em 90% e resposta certa em 90% dos casos; 100% dos bloqueios esperados.
- Testes: `tests/test_agent.py`, `tests/test_guardrails.py`, `tests/test_skills.py`.

### US-06 Assistente lança promoções com aprovação humana quando a regra exige (5 pontos)
Como gerente de loja, quero pedir um desconto ao assistente; como diretor comercial, quero controle sobre descontos grandes e em medicamentos.

Regras de negócio (`config/regras_acoes.yaml`)
- Até 10% em produto não regulado: o assistente aplica sozinho.
- Acima de 10%: pedido para o gerente regional aprovar.
- Medicamento, em qualquer percentual: pedido para o farmacêutico responsável.
- Acima de 30%: recusado pela política.

Critérios técnicos de aceite
- Pedido pendente gera notificação e só vira promoção depois da aprovação de uma pessoa identificada.
- Um pedido não pode ser decidido duas vezes e expira em 24 horas.
- Toda decisão vai para `ops.auditoria_acoes` com o trace_id da conversa.
- Testes: `tests/test_human_in_the_loop.py`; evals AG-07 a AG-11.

### US-07 Custo de LLM sob controle (3 pontos)
- Custo por chamada calculado pela tabela de preços e registrado no log; orçamento por execução interrompe o gasto.
- Testes: `tests/test_llm.py`.

### US-08 Acesso por papel (3 pontos)
- Assistente e analistas só leem a gold; nenhum papel sem permissão lê coluna pessoal; só SELECT.
- Testes: `tests/test_access.py`.

## Dependências e riscos sinalizados antes da sprint
- Depende do cliente enviar o layout real do PDV (premissa: CSV diário). Risco: layout mudar sem aviso; mitigação: contrato de dados e quarentena.
- Preço vazio no cadastro impede promoção (já aparece com a Amoxicilina nos dados de exemplo); item de dívida técnica para o time de cadastro do cliente.
- Custo do LLM no enriquecimento cresce com o catálogo; mitigação: cache por hash da descrição e versão do prompt.
