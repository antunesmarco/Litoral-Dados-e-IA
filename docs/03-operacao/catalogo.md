# Catálogo de dados

Gerado a partir de contracts/*.yaml. Não edite à mão.

## gold.dim_loja

Dimensão de lojas.

Dono: time-dados@litoral.example

| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |
|---|---|---|---|---|---|
| loja_key | INTEGER | sim | sim | não |  |
| loja_id | VARCHAR | sim | sim | não |  |
| nome | VARCHAR | sim | não | não |  |
| cidade | VARCHAR | sim | não | não |  |
| regiao | VARCHAR | sim | não | não |  |

Volumetria esperada: de 1 a 1000 linhas.

## gold.dim_produto

Dimensão de produtos com os atributos enriquecidos.

Dono: time-dados@litoral.example

| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |
|---|---|---|---|---|---|
| produto_key | INTEGER | sim | sim | não |  |
| sku | VARCHAR | sim | sim | não |  |
| produto | VARCHAR | sim | não | não |  |
| marca | VARCHAR | sim | não | não |  |
| categoria | VARCHAR | sim | não | não |  |

Volumetria esperada: de 1 a 100000 linhas.

## gold.dim_data

Dimensão de calendário.

Dono: time-dados@litoral.example

| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |
|---|---|---|---|---|---|
| data_key | INTEGER | sim | sim | não |  |
| data | DATE | sim | sim | não |  |

Volumetria esperada: de 1 a 100000 linhas.

## gold.fato_vendas

Fato de vendas no grão de item vendido, sem dados pessoais.

Dono: time-dados@litoral.example

| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |
|---|---|---|---|---|---|
| venda_id | VARCHAR | sim | sim | não |  |
| data_key | INTEGER | sim | não | não | chave para gold.dim_data.data_key |
| loja_key | INTEGER | sim | não | não | chave para gold.dim_loja.loja_key |
| produto_key | INTEGER | sim | não | não | chave para gold.dim_produto.produto_key |
| quantidade | INTEGER | sim | não | não | mínimo 1 |
| receita | DOUBLE | sim | não | não | mínimo 0 |

Volumetria esperada: de 100 a 5000000 linhas.

## silver.lojas

Cadastro de lojas padronizado.

Dono: time-dados@litoral.example

| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |
|---|---|---|---|---|---|
| loja_id | VARCHAR | sim | sim | não |  |
| nome | VARCHAR | sim | não | não |  |
| cidade | VARCHAR | sim | não | não |  |
| uf | VARCHAR | sim | não | não | valores: SC, PR, RS |
| regiao | VARCHAR | sim | não | não |  |
| gerente_email | VARCHAR | não | não | True |  |

Volumetria esperada: de 1 a 1000 linhas.

## silver.produtos

Cadastro de produtos deduplicado por SKU, com descrição limpa.

Dono: time-dados@litoral.example

| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |
|---|---|---|---|---|---|
| sku | VARCHAR | sim | sim | não |  |
| descricao | VARCHAR | sim | não | não |  |
| preco | DOUBLE | não | não | não | mínimo 0 |
| fornecedor | VARCHAR | sim | não | não |  |

Volumetria esperada: de 1 a 100000 linhas.

## silver.produtos_atributos

Atributos extraídos da descrição por LLM, validados pelo esquema ProdutoAtributos.

Dono: time-dados@litoral.example

| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |
|---|---|---|---|---|---|
| sku | VARCHAR | sim | sim | não |  |
| produto | VARCHAR | sim | não | não |  |
| marca | VARCHAR | sim | não | não |  |
| categoria | VARCHAR | sim | não | não | valores: MEDICAMENTO, SUPLEMENTO, DERMOCOSMETICO, HIGIENE, INFANTIL |
| prompt_version | VARCHAR | sim | não | não |  |

Volumetria esperada: de 1 a 100000 linhas.

## silver.vendas

Vendas do PDV tipadas e deduplicadas; CPF pseudonimizado com hash e sal.

Dono: time-dados@litoral.example

| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |
|---|---|---|---|---|---|
| venda_id | VARCHAR | sim | sim | não |  |
| data_hora | TIMESTAMP | sim | não | não |  |
| loja_id | VARCHAR | sim | não | não |  |
| sku | VARCHAR | sim | não | não |  |
| quantidade | INTEGER | sim | não | não | mínimo 1 |
| valor_unitario | DOUBLE | sim | não | não | mínimo 0 |
| cliente_hash | VARCHAR | não | não | pseudonimizado |  |

Volumetria esperada: de 100 a 5000000 linhas.

Atraso máximo: 1 dia(s) em data_hora.

## Linhagem (última execução)

```mermaid
flowchart LR
  bronze_lojas["bronze.lojas"] --> silver_lojas["silver.lojas"]
  bronze_produtos["bronze.produtos"] --> silver_produtos["silver.produtos"]
  bronze_vendas["bronze.vendas"] --> silver_quarentena_vendas["silver.quarentena_vendas"]
  bronze_vendas["bronze.vendas"] --> silver_vendas["silver.vendas"]
  gold_dim_data["gold.dim_data"] --> gold_fato_vendas["gold.fato_vendas"]
  gold_dim_loja["gold.dim_loja"] --> gold_fato_vendas["gold.fato_vendas"]
  gold_dim_loja["gold.dim_loja"] --> ops_quality_results["ops.quality_results"]
  gold_dim_produto["gold.dim_produto"] --> gold_fato_vendas["gold.fato_vendas"]
  gold_dim_produto["gold.dim_produto"] --> ops_quality_results["ops.quality_results"]
  gold_fato_vendas["gold.fato_vendas"] --> ops_quality_results["ops.quality_results"]
  landing_lojas_csv["landing/lojas.csv"] --> bronze_lojas["bronze.lojas"]
  landing_produtos_jsonl["landing/produtos.jsonl"] --> bronze_produtos["bronze.produtos"]
  landing_vendas___csv["landing/vendas/*.csv"] --> bronze_vendas["bronze.vendas"]
  silver_lojas["silver.lojas"] --> gold_dim_loja["gold.dim_loja"]
  silver_lojas["silver.lojas"] --> ops_quality_results["ops.quality_results"]
  silver_lojas["silver.lojas"] --> silver_vendas["silver.vendas"]
  silver_produtos["silver.produtos"] --> gold_dim_produto["gold.dim_produto"]
  silver_produtos["silver.produtos"] --> ops_quality_results["ops.quality_results"]
  silver_produtos["silver.produtos"] --> silver_produtos_atributos["silver.produtos_atributos"]
  silver_produtos["silver.produtos"] --> silver_quarentena_produtos["silver.quarentena_produtos"]
  silver_produtos["silver.produtos"] --> silver_vendas["silver.vendas"]
  silver_produtos_atributos["silver.produtos_atributos"] --> gold_dim_produto["gold.dim_produto"]
  silver_produtos_atributos["silver.produtos_atributos"] --> ops_quality_results["ops.quality_results"]
  silver_vendas["silver.vendas"] --> gold_dim_data["gold.dim_data"]
  silver_vendas["silver.vendas"] --> gold_fato_vendas["gold.fato_vendas"]
  silver_vendas["silver.vendas"] --> ops_quality_results["ops.quality_results"]
```
