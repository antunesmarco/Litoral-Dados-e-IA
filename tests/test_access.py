"""Controle de acesso por papel (US-08)."""
import pytest

from litoral.governance.access import AccessDenied, authorize, query


@pytest.mark.us("US-08")
@pytest.mark.parametrize("sql", [
    "DELETE FROM gold.fato_vendas",
    "SELECT * FROM silver.vendas",
    "SELECT 1; DROP TABLE gold.dim_loja",
    "SELECT * FROM read_csv('data/landing/lojas.csv')",
    "SELECT gerente_email FROM gold.dim_loja",
])
def test_agente_nao_passa_do_permitido(sql):
    with pytest.raises(AccessDenied):
        authorize("agente_ia", sql)


@pytest.mark.us("US-08")
def test_engenheiro_le_silver_e_agente_le_gold(con):
    authorize("engenheiro_dados", "SELECT * FROM silver.vendas")
    assert query(con, "agente_ia", "SELECT count(*) AS n FROM gold.dim_loja")[0]["n"] == 8
