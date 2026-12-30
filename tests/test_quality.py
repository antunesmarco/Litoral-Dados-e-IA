"""As regras de qualidade pegam dado ruim (US-03, Definition of Done de dados)."""
import duckdb
import pytest

from litoral.pipeline.quality import DataQualityError, checks_for, run_checks


@pytest.mark.us("US-03")
def test_regras_detectam_violacoes():
    con = duckdb.connect()
    con.execute("CREATE SCHEMA gold")
    con.execute("CREATE TABLE gold.t AS SELECT * FROM (VALUES (1, 'A', 5), (1, NULL, -1), (2, 'X', 3)) v(id, cat, qtd)")
    spec = {"columns": {"id": {"nullable": False, "unique": True}, "cat": {"nullable": False, "accepted_values": ["A"]},
                        "qtd": {"min": 0}}, "volume": {"min_rows": 10, "max_rows": 100}}
    resultado = {c.name: con.execute(c.sql).fetchone()[0] for c in checks_for("gold.t", spec)}
    assert resultado == {"not_null:id": 0, "unique:id": 1, "not_null:cat": 1, "accepted_values:cat": 1,
                         "min:qtd": 1, "volume": 1}


@pytest.mark.us("US-03")
def test_falha_de_qualidade_interrompe(monkeypatch):
    con = duckdb.connect()
    for s in ("gold", "ops"):
        con.execute(f"CREATE SCHEMA {s}")
    con.execute("CREATE TABLE gold.dim_loja AS SELECT 1 AS loja_key, NULL::VARCHAR AS loja_id, 'x' AS nome, "
                "'y' AS cidade, 'z' AS regiao")
    monkeypatch.setattr("litoral.pipeline.quality.load_contracts", lambda: {
        "gold.dim_loja": {"columns": {"loja_id": {"nullable": False}}}})
    with pytest.raises(DataQualityError):
        run_checks(con, "gold", "teste")
