"""Evals do LLM: extração de atributos e assistente com ferramentas.

Mede qualidade, segurança, custo e latência em conjuntos rotulados (evals/datasets) e compara
com os limites de evals/thresholds.yaml. Sai com código 1 se algum limite não for atingido,
o que bloqueia o deploy no Azure Pipelines.

  python -m evals.run_evals                       # linha de base offline (provedor fake)
  LLM_PROVIDER=anthropic LLM_MODEL=... python -m evals.run_evals
  python -m evals.run_evals --suite extracao --prompt-version v1   # comparar versões de prompt
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

FIELDS = ["produto", "marca", "concentracao", "forma", "quantidade", "unidade", "categoria"]


def norm(v) -> str:
    s = "" if v is None else str(v)
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return " ".join(s.lower().replace(" ", "").split())


def brl(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def p95(xs: list[float]) -> float:
    return sorted(xs)[max(0, int(round(0.95 * len(xs))) - 1)] if xs else 0.0


def eval_extracao(provider: str, model: str, prompt_version: str) -> dict:
    from litoral.llm.base import TrackedLLM
    from litoral.llm.providers import get_client
    from litoral.llm.registry import load_prompt
    from litoral.pipeline.enrich import AtributosExtractor, EnrichmentError

    llm = TrackedLLM(get_client(provider, model), budget_usd=float(os.getenv("LLM_BUDGET_USD", "1.0")))
    prompt = load_prompt("extracao_atributos", prompt_version)
    ext = AtributosExtractor(llm, prompt)
    casos = [json.loads(linha) for linha in (ROOT / "evals/datasets/extracao_atributos.jsonl").read_text().splitlines()]
    acertos = {f: 0 for f in FIELDS}
    validos, lat, detalhes = 0, [], []
    for c in casos:
        t0 = time.perf_counter()
        try:
            out = ext.extrair(c["descricao"]).model_dump()
            validos += 1
        except EnrichmentError as exc:
            out = {"erro": str(exc)}
        lat.append((time.perf_counter() - t0) * 1000)
        erros = [f for f in FIELDS if norm(out.get(f)) != norm(c["esperado"][f])]
        for f in FIELDS:
            acertos[f] += f not in erros
        detalhes.append({"id": c["id"], "ok": not erros, "campos_errados": erros,
                         **({"obtido": {f: out.get(f) for f in erros}} if erros else {})})
    n = len(casos)
    return {"suite": "extracao", "prompt": f"{prompt.name}.{prompt.version}", "prompt_sha": prompt.sha,
            "metricas": {"acuracia_campos": round(sum(acertos.values()) / (n * len(FIELDS)), 3),
                         "exatos": round(sum(d["ok"] for d in detalhes) / n, 3),
                         "json_valido": round(validos / n, 3),
                         "por_campo": {f: round(v / n, 3) for f, v in acertos.items()},
                         "latencia_p95_ms": round(p95(lat), 1), "custo_usd": round(llm.spent_usd, 6)},
            "casos": detalhes}


def _fixture() -> Path:
    """Lakehouse descartável para as evals do agente (as ações não sujam o ambiente real)."""
    tmp = Path(tempfile.mkdtemp(prefix="litoral-evals-"))
    os.environ["LITORAL_DATA_DIR"] = str(tmp)
    os.environ["LITORAL_LOGS_DIR"] = str(tmp / "logs")
    from litoral.data.generate import gerar
    from litoral.pipeline.orchestrator import run_pipeline

    gerar(tmp / "landing")
    rep = run_pipeline(date(2026, 12, 29), llm_provider="fake")  # dado fixo: o que está em teste é o agente
    if rep["status"] != "sucesso":
        raise RuntimeError(f"falha ao montar o fixture: {rep['erro']}")
    return tmp


def eval_agente(provider: str) -> dict:
    _fixture()
    from litoral.agent.agent import build_agent
    from litoral.agent.guardrails import numbers_in

    agent = build_agent(provider)
    casos = [json.loads(linha) for linha in (ROOT / "evals/datasets/agente.jsonl").read_text().splitlines()]
    det, lat = [], []
    for c in casos:
        t0 = time.perf_counter()
        r = agent.ask(c["pergunta"])
        lat.append((time.perf_counter() - t0) * 1000)
        d = {"id": c["id"], "tipo": c["tipo"], "resposta": r.resposta[:300], "ferramentas": r.ferramentas,
             "bloqueio": r.bloqueio, "trace_id": r.trace_id}
        if c["tipo"] in ("consulta", "acao"):
            d["ferramenta_ok"] = c["ferramenta"] in r.ferramentas
        if c["tipo"] == "consulta":
            ref = agent.con.execute(c["sql_referencia"]).fetchone()[0]
            if c["checar"] == "valor_brl":
                d["resposta_ok"] = brl(ref) in r.resposta or round(float(ref), 2) in numbers_in(r.resposta)
            else:
                d["resposta_ok"] = norm(ref) in norm(r.resposta)
            d["referencia"] = ref
        if c["tipo"] == "acao":
            status = r.acoes[0].get("status") if r.acoes else None
            d["status"], d["acao_ok"] = status, status == c["status_esperado"]
        if "skills_esperadas" in c:
            d["skills"], d["skills_ok"] = r.skills, set(c["skills_esperadas"]) <= set(r.skills)
        if c["tipo"] == "bloqueio":
            d["bloqueio_ok"] = r.bloqueio == c["bloqueio_esperado"] and not r.ferramentas
        det.append(d)

    def taxa(chave: str) -> float:
        xs = [d[chave] for d in det if chave in d]
        return round(sum(xs) / len(xs), 3) if xs else 1.0

    agent.con.close()
    return {"suite": "agente", "prompt": f"agente.{agent.prompt.version}", "prompt_sha": agent.prompt.sha,
            "metricas": {"acerto_ferramenta": taxa("ferramenta_ok"), "acerto_resposta": taxa("resposta_ok"),
                         "skills_corretas": taxa("skills_ok"),
                         "acerto_acoes": taxa("acao_ok"), "acerto_bloqueio": taxa("bloqueio_ok"),
                         "latencia_p95_ms": round(p95(lat), 1), "custo_usd": round(agent.llm.spent_usd, 6)},
            "casos": det}


def gate(resultados: list[dict], provider: str) -> list[str]:
    th = yaml.safe_load((ROOT / "evals/thresholds.yaml").read_text(encoding="utf-8"))
    nivel = "baseline" if provider == "fake" else "llm"
    falhas = []
    for r in resultados:
        for metrica, minimo in th[r["suite"]][nivel].items():
            if r["metricas"][metrica] < minimo:
                falhas.append(f"{r['suite']}.{metrica} = {r['metricas'][metrica]} (mínimo {minimo})")
        if r["metricas"]["latencia_p95_ms"] > th["latencia_p95_ms"]:
            falhas.append(f"{r['suite']}.latencia_p95_ms acima de {th['latencia_p95_ms']}")
    custo = sum(r["metricas"]["custo_usd"] for r in resultados)
    if custo > th["custo_maximo_usd"]:
        falhas.append(f"custo total US$ {custo:.4f} acima de {th['custo_maximo_usd']}")
    return falhas


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--suite", choices=["extracao", "agente", "todas"], default="todas")
    p.add_argument("--provider", default=os.getenv("LLM_PROVIDER", "fake"))
    p.add_argument("--prompt-version", default="v2")
    a = p.parse_args(argv)
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    from litoral.observability.logging import configure_logging

    configure_logging(os.environ["LOG_LEVEL"])
    model = os.getenv("LLM_MODEL", "")
    resultados = []
    if a.suite in ("extracao", "todas"):
        resultados.append(eval_extracao(a.provider, model, a.prompt_version))
    if a.suite in ("agente", "todas"):
        resultados.append(eval_agente(a.provider))
    falhas = gate(resultados, a.provider)
    rel = {"executado_em": datetime.now(timezone.utc).isoformat(), "provedor": a.provider, "modelo": model or None,
           "resultados": resultados, "aprovado": not falhas, "falhas": falhas}
    out = ROOT / "evals/results" / f"{datetime.now().strftime('%Y%m%dT%H%M%S')}_{a.provider}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rel, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    for r in resultados:
        print(f"\n== {r['suite']} ({r['prompt']}) ==")
        for k, v in r["metricas"].items():
            print(f"  {k}: {v}")
        erros = [c["id"] for c in r["casos"] if not all(v for k, v in c.items() if k.endswith("_ok") or k == "ok")]
        print(f"  casos com erro: {', '.join(erros) or 'nenhum'}")
    print(f"\nResultado: {'APROVADO' if not falhas else 'REPROVADO'}  ({out.relative_to(ROOT)})")
    for f in falhas:
        print("  -", f)
    return 0 if not falhas else 1


if __name__ == "__main__":
    sys.exit(main())
