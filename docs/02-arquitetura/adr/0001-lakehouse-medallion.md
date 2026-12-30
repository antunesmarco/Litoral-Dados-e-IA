# ADR-0001 Lakehouse em camadas medallion, rodando local em DuckDB

Status: aceito · Data: 2026-12-30

## Contexto
Dados de origem chegam com problemas (duplicidade, SKU inexistente, preço vazio) e precisam servir BI e um
assistente de IA. A demonstração tem de rodar numa máquina, sem nuvem.

## Decisão
Três camadas: bronze (cópia fiel, só texto, com metadados), silver (tipado, deduplicado, quarentena, PII
pseudonimizada) e gold (modelo estrela sem PII). Motor local DuckDB; o desenho é o mesmo de Delta no Databricks.

## Consequências
- Reprocessar é seguro: bronze idempotente por hash e silver/gold reconstruídas.
- Reconstruir a silver inteira não escala para bilhões de linhas; em produção vira MERGE incremental por partição de data.
- Trocar DuckDB por Databricks muda conexão e DDL, não as regras (ver arquitetura, seção 10).
