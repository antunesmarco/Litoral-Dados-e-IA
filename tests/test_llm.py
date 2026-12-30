"""Custo, orçamento e retry das chamadas de LLM (US-07)."""
import pytest

from litoral.llm.base import BudgetExceeded, LLMResponse, TrackedLLM, TransientLLMError


class Caro:
    provider, model = "anthropic", "qualquer"

    def __init__(self, falhas=0):
        self.falhas = falhas

    def complete(self, system, messages, max_tokens=800, temperature=0.0):
        if self.falhas:
            self.falhas -= 1
            raise TransientLLMError("429")
        return LLMResponse("ok", self.model, 100_000, 10_000)


@pytest.mark.us("US-07")
def test_custo_calculado_pela_tabela_de_precos():
    llm = TrackedLLM(Caro(), budget_usd=10, prices={"anthropic": {"default": {"input": 3.0, "output": 15.0}}})
    r = llm.complete("s", [{"role": "user", "content": "x"}], prompt_name="t", prompt_version="v1")
    assert r.cost_usd == pytest.approx(0.3 + 0.15)


@pytest.mark.us("US-07")
def test_orcamento_esgotado_para_a_execucao():
    llm = TrackedLLM(Caro(), budget_usd=0.4, prices={"anthropic": {"default": {"input": 3.0, "output": 15.0}}})
    llm.complete("s", [{"role": "user", "content": "x"}], prompt_name="t", prompt_version="v1")
    with pytest.raises(BudgetExceeded):
        llm.complete("s", [{"role": "user", "content": "x"}], prompt_name="t", prompt_version="v1")


@pytest.mark.us("US-07")
def test_erro_transitorio_tem_retry():
    llm = TrackedLLM(Caro(falhas=2), budget_usd=10, retries=3, backoff_s=0,
                     prices={"anthropic": {"default": {"input": 0, "output": 0}}})
    assert llm.complete("s", [], prompt_name="t", prompt_version="v1").text == "ok"
