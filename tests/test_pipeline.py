"""Testes do pipeline de dados: camadas, quarentena, idempotência, linhagem e SLA (US-01 a US-04)."""
from datetime import date

import pytest


@pytest.mark.us("US-01")
def test_camadas_medallion_populadas(lakehouse, con):
    r = lakehouse["report"]["resultados"]
    assert r["ingestao_bronze"]["bronze.vendas"] > 1000
    assert r["transformacao_silver"]["silver.vendas"] < r["ingestao_bronze"]["bronze.vendas"]
    assert con.execute("SELECT count(*) FROM gold.fato_vendas").fetchone()[0] == r["transformacao_silver"]["silver.vendas"]


@pytest.mark.us("US-01")
def test_linhas_invalidas_vao_para_quarentena_com_motivo(con):
    motivos = {m for (m,) in con.execute("SELECT DISTINCT motivo FROM silver.quarentena_vendas").fetchall()}
    assert {"quantidade inválida", "sku inexistente no cadastro"} <= motivos


@pytest.mark.us("US-01")
def test_silver_nao_guarda_cpf_em_texto(con):
    cols = {c for (c,) in con.execute("SELECT column_name FROM information_schema.columns "
                                       "WHERE table_schema='silver' AND table_name='vendas'").fetchall()}
    assert "cpf_cliente" not in cols and "cliente_hash" in cols


@pytest.mark.us("US-02")
def test_reprocessar_nao_duplica(lakehouse, con):
    from litoral.pipeline.orchestrator import run_pipeline

    antes = con.execute("SELECT count(*) FROM bronze.vendas").fetchone()[0]
    con.close()
    rep = run_pipeline(date(2026, 12, 29))
    assert rep["status"] == "sucesso"
    assert rep["resultados"]["ingestao_bronze"]["bronze.vendas"] == 0          # nada novo ingerido
    assert rep["resultados"]["enriquecimento_llm"]["enriquecidos_agora"] == 0  # cache: nenhuma chamada ao LLM
    from litoral.config import get_settings
    from litoral.pipeline.db import connect

    c = connect(get_settings().warehouse_path)
    assert c.execute("SELECT count(*) FROM bronze.vendas").fetchone()[0] == antes
    c.close()


@pytest.mark.us("US-03")
def test_linhagem_e_execucao_registradas(lakehouse, con):
    edges = con.execute("SELECT entrada, saida FROM ops.lineage").fetchall()
    assert ("silver.produtos", "silver.produtos_atributos") in edges
    assert ("silver.vendas", "gold.fato_vendas") in edges
    assert ("silver.produtos_atributos", "gold.dim_loja") not in edges  # linhagem por tabela, sem ruído
    run = con.execute("SELECT status, sla_ok FROM ops.pipeline_runs ORDER BY finalizado_em DESC LIMIT 1").fetchone()
    assert run == ("sucesso", True)
    assert (lakehouse["dir"] / "lineage.json").exists()


@pytest.mark.us("US-03")
def test_todas_as_regras_de_qualidade_passaram(con):
    falhas = con.execute("SELECT tabela, regra FROM ops.quality_results WHERE NOT aprovado").fetchall()
    assert falhas == []
