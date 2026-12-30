"""Camada gold: modelo dimensional em estrela para BI e para o assistente de IA. Sem dado pessoal."""
from __future__ import annotations

import duckdb


def run(con: duckdb.DuckDBPyConnection) -> dict:
    con.execute("""CREATE OR REPLACE TABLE gold.dim_loja AS
        SELECT row_number() OVER (ORDER BY loja_id)::INTEGER AS loja_key, loja_id, nome, cidade, uf, regiao
        FROM silver.lojas""")
    con.execute("""CREATE OR REPLACE TABLE gold.dim_produto AS
        SELECT row_number() OVER (ORDER BY p.sku)::INTEGER AS produto_key, p.sku, p.descricao,
               coalesce(a.produto, p.descricao) AS produto, coalesce(a.marca, 'DESCONHECIDA') AS marca,
               a.concentracao, a.forma, coalesce(a.categoria, 'NAO_CLASSIFICADO') AS categoria, p.preco
        FROM silver.produtos p LEFT JOIN silver.produtos_atributos a USING (sku)""")
    con.execute("""CREATE OR REPLACE TABLE gold.dim_data AS
        SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER) AS data_key, d::DATE AS data,
               year(d) AS ano, month(d) AS mes, day(d) AS dia, dayname(d) AS dia_semana
        FROM generate_series((SELECT min(data_hora)::DATE FROM silver.vendas),
                             (SELECT max(data_hora)::DATE FROM silver.vendas), INTERVAL 1 DAY) t(d)""")
    con.execute("""CREATE OR REPLACE TABLE gold.fato_vendas AS
        SELECT v.venda_id, CAST(strftime(v.data_hora, '%Y%m%d') AS INTEGER) AS data_key,
               l.loja_key, p.produto_key, v.quantidade,
               round(v.quantidade * v.valor_unitario, 2) AS receita
        FROM silver.vendas v
        JOIN gold.dim_loja l USING (loja_id)
        JOIN gold.dim_produto p USING (sku)""")
    con.execute("""CREATE OR REPLACE VIEW gold.vw_vendas AS
        SELECT f.venda_id, d.data, l.loja_id, l.nome AS loja, l.regiao, p.sku, p.produto, p.marca,
               p.categoria, f.quantidade, f.receita
        FROM gold.fato_vendas f
        JOIN gold.dim_data d USING (data_key) JOIN gold.dim_loja l USING (loja_key)
        JOIN gold.dim_produto p USING (produto_key)""")
    return {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("gold.dim_loja", "gold.dim_produto", "gold.dim_data", "gold.fato_vendas")}
