"""Enriquecimento com LLM: saída validada, retry com o erro e quarentena (US-04)."""
import json

import pytest

from litoral.llm.base import LLMResponse, TrackedLLM
from litoral.llm.registry import load_prompt
from litoral.pipeline.enrich import AtributosExtractor, EnrichmentError


class Roteiro:
    provider, model = "fake", "roteiro"

    def __init__(self, respostas):
        self.respostas, self.chamadas = list(respostas), 0

    def complete(self, system, messages, max_tokens=800, temperature=0.0):
        self.chamadas += 1
        return LLMResponse(self.respostas.pop(0), self.model, 10, 10)


def _ext(respostas):
    cli = Roteiro(respostas)
    return AtributosExtractor(TrackedLLM(cli, budget_usd=1), load_prompt("extracao_atributos", "v2")), cli


@pytest.mark.us("US-04")
def test_resposta_invalida_tem_segunda_chance():
    ok = {"produto": "Paracetamol", "marca": "Genérico Litoral", "categoria": "MEDICAMENTO", "quantidade": 20, "unidade": "un"}
    ext, cli = _ext(["não sei", "```json\n" + json.dumps(ok) + "\n```"])
    assert ext.extrair("Paracetamol 750mg").produto == "Paracetamol"
    assert cli.chamadas == 2


@pytest.mark.us("US-04")
def test_categoria_fora_da_lista_vai_para_quarentena():
    ruim = json.dumps({"produto": "X", "marca": "Y", "categoria": "ALIMENTO"})
    ext, _ = _ext([ruim, ruim])
    with pytest.raises(EnrichmentError):
        ext.extrair("qualquer")


@pytest.mark.us("US-04")
def test_versao_do_prompt_fica_registrada(con):
    versoes = con.execute("SELECT DISTINCT prompt_version FROM silver.produtos_atributos").fetchall()
    assert versoes == [("v2",)]
