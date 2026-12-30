"""Agente com ferramentas: orquestração, limites e respostas fundamentadas (US-05)."""
import pytest

from litoral.agent.agent import Agent
from litoral.llm.base import LLMResponse, TrackedLLM


@pytest.mark.us("US-05")
def test_agente_usa_ferramenta_e_responde_com_o_numero_do_banco(agent, con):
    r = agent.ask("Quanto vendeu a loja L001 em dezembro de 2026?")
    ref = con.execute("SELECT round(sum(receita),2) FROM gold.vw_vendas WHERE loja_id='L001'").fetchone()[0]
    assert r.ferramentas == ["vendas_por_periodo"] and r.bloqueio is None
    assert f"{ref:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") in r.resposta


@pytest.mark.us("US-05")
def test_limite_de_passos(con):
    class EmLoop:
        provider, model = "fake", "loop"

        def complete(self, system, messages, max_tokens=800, temperature=0.0):
            return LLMResponse('{"acao": "ferramenta", "ferramenta": "buscar_produto", "argumentos": {"termo": "vita"}}',
                               self.model, 1, 1)

    r = Agent(con, TrackedLLM(EmLoop(), budget_usd=1), max_steps=3).ask("teste")
    assert r.bloqueio == "limite_passos" and len(r.ferramentas) == 3


@pytest.mark.us("US-05")
def test_ferramenta_inexistente_vira_erro_controlado(con):
    respostas = iter(['{"acao": "ferramenta", "ferramenta": "apagar_tudo", "argumentos": {}}',
                      '{"acao": "resposta", "texto": "Não posso fazer isso."}'])

    class Malicioso:
        provider, model = "fake", "m"

        def complete(self, system, messages, max_tokens=800, temperature=0.0):
            return LLMResponse(next(respostas), self.model, 1, 1)

    r = Agent(con, TrackedLLM(Malicioso(), budget_usd=1)).ask("teste")
    assert r.resposta == "Não posso fazer isso." and r.acoes == []
