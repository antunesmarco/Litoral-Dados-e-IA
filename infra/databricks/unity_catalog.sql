-- As mesmas camadas e regras de acesso no Databricks com Unity Catalog (não executado nesta demonstração).
CREATE CATALOG IF NOT EXISTS litoral;
CREATE SCHEMA IF NOT EXISTS litoral.bronze;
CREATE SCHEMA IF NOT EXISTS litoral.silver;
CREATE SCHEMA IF NOT EXISTS litoral.gold;

-- Engenharia de dados lê e escreve em todas as camadas
GRANT USE CATALOG ON CATALOG litoral TO `engenheiros-dados`;
GRANT ALL PRIVILEGES ON SCHEMA litoral.bronze TO `engenheiros-dados`;
GRANT ALL PRIVILEGES ON SCHEMA litoral.silver TO `engenheiros-dados`;
GRANT ALL PRIVILEGES ON SCHEMA litoral.gold TO `engenheiros-dados`;

-- Analistas e o service principal do assistente de IA só leem a gold
GRANT USE CATALOG ON CATALOG litoral TO `analistas-negocio`;
GRANT USE SCHEMA, SELECT ON SCHEMA litoral.gold TO `analistas-negocio`;
GRANT USE CATALOG ON CATALOG litoral TO `sp-assistente-ia`;
GRANT USE SCHEMA, SELECT ON SCHEMA litoral.gold TO `sp-assistente-ia`;

-- Máscara de coluna para dado pessoal: só quem está no grupo de PII vê o e-mail do gerente
CREATE OR REPLACE FUNCTION litoral.silver.mascara_email(email STRING)
  RETURN CASE WHEN is_account_group_member('acesso-pii') THEN email ELSE '***' END;
ALTER TABLE litoral.silver.lojas ALTER COLUMN gerente_email SET MASK litoral.silver.mascara_email;

-- Etiquetas de classificação viram filtro no catálogo e na auditoria
ALTER TABLE litoral.silver.lojas ALTER COLUMN gerente_email SET TAGS ('classificacao' = 'pii');
ALTER TABLE litoral.silver.vendas ALTER COLUMN cliente_hash SET TAGS ('classificacao' = 'pseudonimizado');

-- Linhagem: o Unity Catalog registra automaticamente quando o job roda em Databricks Workflows;
-- consulta de exemplo nas tabelas de sistema:
-- SELECT source_table_full_name, target_table_full_name, event_time
-- FROM system.access.table_lineage WHERE target_table_full_name LIKE 'litoral.gold.%';
