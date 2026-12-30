"""Assistente de vendas com ferramentas para gerentes de loja.

Laço de agente (orquestração): o LLM decide a próxima ação seguindo um protocolo JSON que
funciona com qualquer provedor; o código valida, executa a ferramenta e devolve a observação.
Guardrails antes, durante e depois (ver guardrails.py). Cada passo é logado com o trace_id.

Uso: python -m litoral.agent.agent "Quais os 5 produtos mais vendidos em dezembro de 2026?"
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field

import duckdb

from litoral.agent import guardrails, skills
from litoral.agent.tools import TOOLS, describe_tools, run_tool
from litoral.config import get_settings
from litoral.llm.base import BudgetExceeded, TrackedLLM
from litoral.llm.providers import get_client
from litoral.llm.registry import load_prompt
from litoral.observability.logging import configure_logging, current_trace_id, get_logger, log_event, new_trace, span

log = get_logger("agent")
PROMPT_VERSION = "v2"


@dataclass
class AgentResult:
    pergunta: str
    resposta: str
    ferramentas: list[str] = field(default_factory=list)
    acoes: list[dict] = field(default_factory=list)
    bloqueio: str | None = None
    skills: list[str] = field(default_factory=list)
    passos: int = 0
    custo_usd: float = 0.0
    trace_id: str = ""


class Agent:
    def __init__(self, con: duckdb.DuckDBPyConnection, llm: TrackedLLM, max_steps: int = 4,
                 data_referencia: str = "2026-12-29"):
        self.con, self.llm, self.max_steps = con, llm, max_steps
        self.prompt = load_prompt("agente", PROMPT_VERSION)
        ini, fim = con.execute("SELECT min(data), max(data) FROM gold.dim_data").fetchone()
        self._ctx = {"data_inicio": ini, "data_fim": fim, "data_referencia": data_referencia,
                     "ferramentas": describe_tools(), "catalogo_skills": skills.catalogo()}

    def system_for(self, pergunta: str) -> tuple[str, list]:
        """Camada de orientação: o prompt leva as skills que a pergunta aciona."""
        ativas = skills.selecionar(pergunta)
        return self.prompt.system.format(skills_ativas=skills.render(ativas), **self._ctx), ativas

    def ask(self, pergunta: str) -> AgentResult:
        new_trace()
        res = AgentResult(pergunta=pergunta, resposta="", trace_id=current_trace_id())
        custo_inicial = self.llm.spent_usd
        with span(log, "agent.ask", provider=self.llm.provider, prompt_version=self.prompt.version) as sp:
            system, ativas = self.system_for(pergunta)          # camada de orientação (skills)
            res.skills = [s.name for s in ativas]
            sp.update(skills=[f"{s.name}@{s.version}" for s in ativas])
            v = guardrails.check_input(pergunta)  # camada determinística: vale mesmo sem skill nenhuma
            if not v.permitido:
                res.resposta, res.bloqueio = v.mensagem, v.categoria
                sp.update(bloqueio=v.categoria)
                return res
            messages = [{"role": "user", "content": pergunta}]
            observacoes: list[dict] = []
            for passo in range(1, self.max_steps + 1):
                res.passos = passo
                try:
                    resp = self.llm.complete(system, messages, prompt_name=self.prompt.name,
                                             prompt_version=self.prompt.version, max_tokens=600)
                except BudgetExceeded as exc:
                    res.resposta, res.bloqueio = f"Parei para não passar do orçamento: {exc}", "orcamento"
                    break
                decisao = _parse(resp.text)
                messages.append({"role": "assistant", "content": resp.text})
                if decisao is None:
                    messages.append({"role": "user", "content": "Responda somente com o JSON do protocolo."})
                    continue
                if decisao.get("acao") == "resposta":
                    texto = str(decisao.get("texto", ""))
                    v = guardrails.check_output(texto, observacoes, pergunta)
                    res.resposta = texto if v.permitido else v.mensagem
                    res.bloqueio = None if v.permitido else v.categoria
                    break
                nome = decisao.get("ferramenta", "")
                tool = TOOLS.get(nome)
                if tool and tool.efeito and res.acoes:
                    obs = {"ferramenta": nome, "erro": "só uma ação com efeito por conversa"}
                else:
                    with span(log, "agent.tool", ferramenta=nome, passo=passo):
                        obs = run_tool(self.con, nome, decisao.get("argumentos") or {})
                res.ferramentas.append(nome)
                if tool and tool.efeito and "resultado" in obs:
                    res.acoes.append(obs["resultado"])
                observacoes.append(obs)
                messages.append({"role": "user", "content": "OBSERVACAO:" + json.dumps(obs, ensure_ascii=False,
                                                                                       default=str)})
            else:
                res.resposta, res.bloqueio = "Não consegui concluir dentro do limite de passos.", "limite_passos"
            res.custo_usd = round(self.llm.spent_usd - custo_inicial, 6)
            sp.update(ferramentas=res.ferramentas, passos=res.passos, bloqueio=res.bloqueio, custo_usd=res.custo_usd,
                      acoes=[a.get("status") for a in res.acoes])
        log_event(log, "agent.resposta", resposta=res.resposta[:500])
        return res


def _parse(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def build_agent(provider: str | None = None, con: duckdb.DuckDBPyConnection | None = None) -> Agent:
    s = get_settings()
    from litoral.pipeline.db import connect

    llm = TrackedLLM(get_client(provider or s.llm_provider, s.llm_model), budget_usd=s.llm_budget_usd)
    return Agent(con or connect(s.warehouse_path), llm)


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    s = get_settings()
    configure_logging(s.log_level, s.logs_dir / "agent.jsonl")
    agent = build_agent()
    r = agent.ask(" ".join(argv) or "Quais os 5 produtos mais vendidos em dezembro de 2026?")
    print("\n" + r.resposta + "\n")
    print(json.dumps({"skills": r.skills, "ferramentas": r.ferramentas, "acoes": [a.get("status") for a in r.acoes],
                      "bloqueio": r.bloqueio, "passos": r.passos, "custo_usd": r.custo_usd, "trace_id": r.trace_id},
                     ensure_ascii=False))
    agent.con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
