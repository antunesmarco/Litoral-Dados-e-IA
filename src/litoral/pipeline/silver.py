"""Camada silver: tipagem, padronização, deduplicação, quarentena e pseudonimização de PII.

Reconstruída a partir da bronze a cada execução (idempotente). Linhas inválidas não somem:
vão para silver.quarentena_vendas com o motivo, para o time de negócio tratar na origem.
"""
from __future__ import annotations

import duckdb


def run(con: duckdb.DuckDBPyConnection, pii_salt: str) -> dict:
    con.execute("""
        CREATE OR REPLACE TABLE silver.lojas AS
        SELECT trim(loja_id) AS loja_id, trim(nome) AS nome, trim(cidade) AS cidade,
               upper(trim(uf)) AS uf, trim(regiao) AS regiao, lower(trim(gerente_email)) AS gerente_email
        FROM bronze.lojas
        QUALIFY row_number() OVER (PARTITION BY trim(loja_id) ORDER BY _ingested_at DESC) = 1""")
    con.execute("""
        CREATE OR REPLACE TABLE silver.produtos AS
        SELECT trim(sku) AS sku,
               regexp_replace(trim(descricao), '\\s+', ' ', 'g') AS descricao,
               TRY_CAST(preco AS DOUBLE) AS preco,
               trim(fornecedor) AS fornecedor
        FROM bronze.produtos
        QUALIFY row_number() OVER (PARTITION BY trim(sku) ORDER BY _ingested_at DESC) = 1""")
    con.execute("""
        CREATE OR REPLACE TEMP TABLE vendas_tipadas AS
        SELECT trim(venda_id) AS venda_id,
               TRY_CAST(data_hora AS TIMESTAMP) AS data_hora,
               trim(loja_id) AS loja_id, trim(sku) AS sku,
               TRY_CAST(quantidade AS INTEGER) AS quantidade,
               TRY_CAST(valor_unitario AS DOUBLE) AS valor_unitario,
               sha256(? || regexp_replace(cpf_cliente, '[^0-9]', '', 'g')) AS cliente_hash,
               _source_file
        FROM bronze.vendas
        QUALIFY row_number() OVER (PARTITION BY trim(venda_id) ORDER BY _ingested_at) = 1""", [pii_salt])
    motivo = """
        CASE WHEN data_hora IS NULL THEN 'data_hora inválida'
             WHEN quantidade IS NULL OR quantidade <= 0 THEN 'quantidade inválida'
             WHEN valor_unitario IS NULL OR valor_unitario < 0 THEN 'valor inválido'
             WHEN sku NOT IN (SELECT sku FROM silver.produtos) THEN 'sku inexistente no cadastro'
             WHEN loja_id NOT IN (SELECT loja_id FROM silver.lojas) THEN 'loja inexistente'
        END"""
    con.execute(f"""CREATE OR REPLACE TABLE silver.quarentena_vendas AS
        SELECT *, {motivo} AS motivo FROM vendas_tipadas WHERE {motivo} IS NOT NULL""")
    con.execute(f"""CREATE OR REPLACE TABLE silver.vendas AS
        SELECT venda_id, data_hora, loja_id, sku, quantidade, valor_unitario, cliente_hash
        FROM vendas_tipadas WHERE {motivo} IS NULL""")
    counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
              for t in ("silver.lojas", "silver.produtos", "silver.vendas", "silver.quarentena_vendas")}
    return counts
