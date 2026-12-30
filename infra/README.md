# Infraestrutura como código

- `terraform-aws/`: buckets bronze, silver e gold (criptografados, versionados, sem acesso público), catálogo
  no Glue, papel do pipeline com acesso mínimo, leitura da gold via Lake Formation, permissão de chamar o
  Bedrock e alerta de orçamento. Aplicar com `terraform init -backend-config=... && terraform plan`.
- `databricks/unity_catalog.sql`: as mesmas camadas e regras no Unity Catalog, com máscara de coluna para PII.

Nenhum dos dois foi aplicado nesta demonstração; o lakehouse roda localmente em DuckDB para caber numa máquina.
