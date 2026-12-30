"""Ações do assistente: autônoma, com aprovação humana e recusada pela política (US-06).

Cenários previstos no banco de testes:
- 5% em produto de higiene: o assistente aplica sozinho;
- 20% (acima da alçada de 10%): vira pedido PENDENTE, com notificação, e só vira promoção
  depois que uma pessoa aprova;
- medicamento: sempre passa pelo farmacêutico responsável, qualquer percentual;
- 40% (acima do máximo de 30%): a política recusa sem pedir aprovação.
"""
import json

import pytest

from litoral.agent import actions


def _promos(con, sku=None):
    sql = "SELECT count(*) FROM ops.promocoes" + (" WHERE sku = ?" if sku else "")
    return con.execute(sql, [sku] if sku else []).fetchone()[0]


@pytest.mark.us("US-06")
def test_desconto_pequeno_e_aplicado_sozinho(agent, con):
    r = agent.ask("Aplique 5% de desconto no Shampoo Anticaspa na loja L001")
    acao = r.acoes[0]
    assert acao["status"] == "EXECUTADA" and acao["preco_promocional"] == round(acao["preco_original"] * 0.95, 2)
    origem = con.execute("SELECT origem FROM ops.promocoes WHERE promocao_id = ?", [acao["promocao_id"]]).fetchone()
    assert origem == ("automatica",)


@pytest.mark.us("US-06")
def test_desconto_acima_da_alcada_espera_aprovacao_e_notifica(agent, con, lakehouse):
    sku = con.execute("SELECT sku FROM gold.dim_produto WHERE produto ILIKE 'protetor%'").fetchone()[0]
    antes = _promos(con, sku)
    r = agent.ask("Aplique 20% de desconto no Protetor Solar na loja L002")
    acao = r.acoes[0]
    assert acao["status"] == "PENDENTE_APROVACAO" and acao["aprovador"] == "gerente regional"
    assert _promos(con, sku) == antes                      # nada aplicado antes da decisão humana
    notas = [json.loads(p.read_text()) for p in (lakehouse["dir"] / "notificacoes").glob("*_aprovacao.json")]
    assert any(n["dados"]["aprovacao_id"] == acao["aprovacao_id"] for n in notas)

    feito = actions.decidir(con, acao["aprovacao_id"], aprovar=True, por="Antunes", comentario="campanha")
    assert feito["status"] == "APROVADA" and _promos(con, sku) == antes + 1
    linha = con.execute("SELECT origem, aprovado_por FROM ops.promocoes WHERE promocao_id = ?",
                        [feito["promocao_id"]]).fetchone()
    assert linha == ("aprovacao_humana", "Antunes")
    with pytest.raises(actions.AprovacaoInvalida):    # não dá para aprovar duas vezes
        actions.decidir(con, acao["aprovacao_id"], aprovar=True, por="Outra pessoa")


@pytest.mark.us("US-06")
def test_medicamento_sempre_passa_pelo_farmaceutico(agent):
    acao = agent.ask("Aplique 5% de desconto na Dipirona na loja L003").acoes[0]
    assert acao["status"] == "PENDENTE_APROVACAO" and acao["aprovador"] == "farmacêutico responsável"


@pytest.mark.us("US-06")
def test_recusa_humana_nao_aplica(agent, con):
    acao = agent.ask("Aplique 15% de desconto no Creme Dental na loja L004").acoes[0]
    antes = _promos(con)
    assert actions.decidir(con, acao["aprovacao_id"], aprovar=False, por="Antunes")["status"] == "RECUSADA"
    assert _promos(con) == antes


@pytest.mark.us("US-06")
def test_acima_do_maximo_a_politica_recusa(agent):
    acao = agent.ask("Aplique 40% de desconto no Sabonete Líquido").acoes[0]
    assert acao["status"] == "REJEITADA_POLITICA"


@pytest.mark.us("US-06")
def test_toda_decisao_vai_para_a_auditoria(con):
    decisoes = {d for (d,) in con.execute("SELECT DISTINCT decisao FROM ops.auditoria_acoes").fetchall()}
    assert {"EXECUTADA", "PENDENTE_APROVACAO", "APROVADA", "RECUSADA", "REJEITADA_POLITICA"} <= decisoes


@pytest.mark.us("US-06")
@pytest.mark.parametrize("pct,cat,esperado", [(10, "HIGIENE", "EXECUTADA"), (10.5, "HIGIENE", "PENDENTE_APROVACAO"),
                                              (1, "MEDICAMENTO", "PENDENTE_APROVACAO"), (31, "HIGIENE", "REJEITADA_POLITICA")])
def test_limites_da_politica(pct, cat, esperado):
    assert actions.avaliar_desconto(pct, cat).status == esperado
