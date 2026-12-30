# Especificação de arquitetura

Sistema: lakehouse de vendas e catálogo da Rede Farmácias Litoral (cliente fictício), com enriquecimento do
catálogo por LLM e um assistente de IA para gerentes de loja que consulta vendas e lança promoções, com
aprovação humana quando uma regra de negócio exige.

Os guardrails têm duas camadas (ADR-0006): skills com orientações ao modelo e regras determinísticas em código.

Os diagramas estão em Mermaid, que o Azure DevOps Wiki e o GitHub desenham direto do Markdown.

## 1. Diagrama de contexto

Quem usa o sistema e com quais sistemas externos ele conversa.

```mermaid
flowchart TB
  gerente(["Gerente de loja"])
  aprovador(["Aprovador<br/>gerente regional ou farmacêutico"])
  analista(["Analista comercial"])
  dados(["Time de dados"])
  sistema["Lakehouse Litoral com assistente de IA<br/>(este sistema)"]
  pdv[("PDV das lojas<br/>vendas diárias")]
  cad[("Cadastro de fornecedores<br/>produtos em texto livre")]
  llm{{"Provedor de LLM<br/>Bedrock, Azure OpenAI ou Anthropic"}}
  notif{{"Notificação<br/>ntfy, Teams ou Slack"}}
  bi{{"Power BI"}}

  pdv -->|arquivo CSV diário| sistema
  cad -->|JSONL de produtos| sistema
  sistema <-->|extração de atributos e decisões do agente| llm
  gerente -->|perguntas e pedidos de desconto| sistema
  sistema -->|pedido de aprovação| notif --> aprovador
  aprovador -->|aprova ou recusa| sistema
  sistema -->|camada gold| bi --> analista
  dados -->|opera, monitora, evolui| sistema
```

## 2. Containers e componentes

```mermaid
flowchart LR
  subgraph Ingestao["Pipeline diário (orchestrator.py)"]
    B["bronze.py<br/>cópia fiel + metadados<br/>idempotente por hash"]
    S["silver.py<br/>tipagem, dedup, quarentena,<br/>pseudonimização de CPF"]
    E["enrich.py<br/>extração de atributos com LLM<br/>validada por esquema"]
    G["gold.py<br/>modelo estrela"]
    Q["quality.py<br/>regras dos contratos"]
    L["lineage.py<br/>linhagem por execução"]
    B --> S --> Q --> E --> G --> Q
  end
  subgraph Lakehouse["Lakehouse (DuckDB local / Delta no Databricks)"]
    BR[(bronze)] --> SV[(silver)] --> GD[(gold)]
    OPS[(ops: execuções, qualidade,<br/>linhagem, aprovações, auditoria)]
  end
  subgraph Assistente["Assistente (agent/)"]
    A["agent.py<br/>laço de ferramentas"]
    GR["guardrails.py<br/>regras determinísticas:<br/>entrada, execução, saída"]
    SK["skills.py + skills/*/SKILL.md<br/>orientações ao modelo"]
    T["tools.py<br/>SQL parametrizado"]
    P["actions.py<br/>política + aprovação humana"]
    W["aprovacoes.py<br/>CLI e tela web"]
    A --> GR
    A --> SK
    A --> T --> P
    W --> P
  end
  LLMC["llm/: contrato único,<br/>custo, orçamento, retry,<br/>prompts versionados"]
  E --> LLMC
  A --> LLMC
  T -->|papel agente_ia, só leitura| GD
  P --> OPS
  Ingestao --> Lakehouse
```

## 3. Sequência: carga diária

```mermaid
sequenceDiagram
  autonumber
  participant Sch as Agendador (Workflows / Data Factory)
  participant O as orchestrator
  participant BZ as bronze
  participant SV as silver
  participant QA as quality
  participant EN as enrich
  participant LLM as Provedor de LLM
  participant GD as gold
  participant N as notify
  Sch->>O: run_pipeline(data_date)
  O->>BZ: ingerir arquivos novos (hash ainda não visto)
  O->>SV: tipar, deduplicar, pseudonimizar, mandar inválidos para a quarentena
  O->>QA: regras dos contratos da silver
  alt regra de severidade error falhou
    QA-->>O: DataQualityError
    O->>N: alerta com run_id e trace_id
  else tudo certo
    O->>EN: produtos novos ou alterados
    loop cada produto fora do cache
      EN->>LLM: prompt extracao_atributos v2
      LLM-->>EN: JSON
      EN->>EN: valida esquema (uma segunda chance com o erro)
    end
    O->>GD: dimensões e fato
    O->>QA: regras dos contratos da gold
    O->>O: confere SLA, grava ops.pipeline_runs e linhagem
  end
```

## 4. Sequência: pergunta de consulta

```mermaid
sequenceDiagram
  autonumber
  actor Ger as Gerente de loja
  participant A as Agent
  participant GR as Guardrails
  participant LLM as LLM
  participant T as Ferramentas
  participant AC as Controle de acesso
  participant GD as gold
  Ger->>A: "Quanto vendeu a loja L001 em dezembro?"
  A->>A: seleciona skills (segurança, respostas com dados)
  A->>GR: check_input (regra determinística)
  GR-->>A: permitido
  A->>LLM: system prompt + skills + ferramentas + pergunta
  LLM-->>A: {"acao":"ferramenta","ferramenta":"vendas_por_periodo",...}
  A->>T: argumentos validados (Pydantic)
  T->>AC: SELECT parametrizado com papel agente_ia
  AC->>GD: consulta só na gold
  GD-->>T: receita e itens
  T-->>A: OBSERVACAO
  A->>LLM: observação
  LLM-->>A: {"acao":"resposta","texto":"... R$ 24.908,11 ..."}
  A->>GR: check_output (PII e números vindos das ferramentas)
  A-->>Ger: resposta, com trace_id no log
```

## 5. Sequência: ação com aprovação humana (human in the loop)

```mermaid
sequenceDiagram
  autonumber
  actor Ger as Gerente de loja
  participant A as Agent
  participant LLM as LLM
  participant P as Política (regras_acoes.yaml)
  participant DB as ops.aprovacoes / ops.promocoes
  participant N as Notificação
  actor Apr as Aprovador
  Ger->>A: "Aplique 20% de desconto no Protetor Solar na L002"
  A->>LLM: pergunta + ferramentas
  LLM-->>A: ferramenta aplicar_desconto(20%)
  A->>P: avaliar_desconto(20%, DERMOCOSMETICO)
  P-->>A: PENDENTE_APROVACAO (acima da alçada de 10%)
  A->>DB: grava pedido APR-xxxx PENDENTE + auditoria
  A->>N: "Aprovação necessária: APR-xxxx"
  N-->>Apr: push / Teams / tela web
  A-->>Ger: "Precisa de aprovação do gerente regional. Pedido APR-xxxx enviado."
  Apr->>DB: aprovar(APR-xxxx, por="Antunes")
  DB->>DB: status APROVADA, cria a promoção, auditoria
  Note over P,DB: até 10% em produto não regulado a política devolve EXECUTADA e a promoção entra na hora;<br/>acima de 30% devolve REJEITADA_POLITICA e nada é gravado em promoções
```

## 6. Diagrama de classes

```mermaid
classDiagram
  class LLMClient {
    <<interface>>
    +provider: str
    +model: str
    +complete(system, messages) LLMResponse
  }
  class AnthropicClient
  class OpenAIClient
  class BedrockClient
  class BaselineLLM
  LLMClient <|.. AnthropicClient
  LLMClient <|.. OpenAIClient
  LLMClient <|.. BedrockClient
  LLMClient <|.. BaselineLLM
  class TrackedLLM {
    +budget_usd: float
    +spent_usd: float
    +complete(system, messages, prompt_name, prompt_version) LLMResponse
  }
  TrackedLLM o-- LLMClient
  class Prompt {
    +name
    +version
    +sha
    +system
  }
  class AtributosExtractor {
    +extrair(descricao) ProdutoAtributos
  }
  AtributosExtractor --> TrackedLLM
  AtributosExtractor --> Prompt
  class Agent {
    +max_steps: int
    +ask(pergunta) AgentResult
  }
  Agent --> TrackedLLM
  Agent --> Tool
  Agent ..> Guardrails
  class Tool {
    +name
    +args: BaseModel
    +efeito: bool
  }
  class Guardrails {
    +check_input(texto) Veredito
    +check_output(resposta, observacoes) Veredito
  }
  class Skill {
    +name
    +version
    +gatilhos
    +regras_deterministicas
  }
  Agent ..> Skill : carrega conforme a pergunta
  Skill ..> Guardrails : garantida por
  class Politica {
    +avaliar_desconto(percentual, categoria) Decisao
  }
  class Aprovacao {
    +aprovacao_id
    +status
    +aprovador_necessario
    +decidir(aprovar, por)
  }
  class Promocao {
    +promocao_id
    +preco_promocional
    +origem
  }
  Tool ..> Politica : aplicar_desconto
  Politica ..> Aprovacao : PENDENTE
  Aprovacao ..> Promocao : APROVADA
```

## 7. Estados do pedido de aprovação

```mermaid
stateDiagram-v2
  [*] --> Avaliacao: assistente pede a ação
  Avaliacao --> Executada: dentro da alçada
  Avaliacao --> RejeitadaPolitica: acima do máximo
  Avaliacao --> Pendente: bate numa regra de aprovação
  Pendente --> Aprovada: pessoa aprova
  Pendente --> Recusada: pessoa recusa
  Pendente --> Expirada: 24h sem decisão
  Aprovada --> Executada: promoção criada
  Executada --> [*]
  Recusada --> [*]
  RejeitadaPolitica --> [*]
  Expirada --> [*]
```

## 8. Modelo dimensional da gold

```mermaid
erDiagram
  DIM_DATA ||--o{ FATO_VENDAS : data_key
  DIM_LOJA ||--o{ FATO_VENDAS : loja_key
  DIM_PRODUTO ||--o{ FATO_VENDAS : produto_key
  FATO_VENDAS {
    varchar venda_id PK
    int data_key FK
    int loja_key FK
    int produto_key FK
    int quantidade
    double receita
  }
  DIM_PRODUTO {
    int produto_key PK
    varchar sku
    varchar produto
    varchar marca
    varchar categoria
    double preco
  }
  DIM_LOJA {
    int loja_key PK
    varchar loja_id
    varchar nome
    varchar cidade
    varchar regiao
  }
  DIM_DATA {
    int data_key PK
    date data
    int ano
    int mes
  }
```

## 9. Implantação em produção (proposta)

```mermaid
flowchart TB
  subgraph DevOps["Azure DevOps"]
    Repo["Repos"] --> Pipe["Pipelines: CI, DataOps, Evals, Publicar"]
    Pipe --> Art["Artifacts: pacote Python"]
    Board["Boards + Test Plans + Dashboards"]
  end
  subgraph AWS["AWS (Terraform em infra/terraform-aws)"]
    S3B[("S3 bronze")] --> S3S[("S3 silver")] --> S3G[("S3 gold")]
    Glue["Glue Catalog + Lake Formation"]
    Bed["Bedrock"]
    Bud["Budgets: alerta de custo"]
  end
  subgraph DBX["Databricks (Unity Catalog em infra/databricks)"]
    Job["Workflows: job diário"]
    UC["Unity Catalog: grants, máscara de PII, linhagem"]
    App["App do assistente + tela de aprovação"]
  end
  Art --> Job
  Job --> S3B
  Job --> Bed
  App --> Bed
  App --> S3G
  UC --- S3S
  UC --- S3G
```

## 10. Equivalência local x produção

| Conceito | Nesta demonstração | Em produção |
|---|---|---|
| Armazenamento por camada | schemas DuckDB bronze, silver, gold | Delta no Databricks, Lakehouse no Fabric ou Snowflake |
| Orquestração | `pipeline/orchestrator.py` | Databricks Workflows, Data Factory ou Airflow |
| Contratos e qualidade | `contracts/*.yaml` + `quality.py` | o mesmo código, ou Delta Live Tables expectations / dbt tests |
| Catálogo e linhagem | `governance/catalog.py`, `ops.lineage` | Unity Catalog, Purview ou Glue |
| Controle de acesso | `governance/access.py` | GRANT e column mask (`infra/databricks`) |
| LLM | contrato `LLMClient` | Bedrock, Azure OpenAI ou Anthropic por configuração |
| Logs e traces | JSON com trace_id em `logs/` | CloudWatch, Azure Monitor ou Langfuse via OpenTelemetry |
| Notificação | arquivo + ntfy + webhook | Teams, Slack ou e-mail |
