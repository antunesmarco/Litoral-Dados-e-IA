"""Orquestração do pipeline diário: bronze -> silver -> qualidade -> enriquecimento LLM -> gold -> qualidade.

Cada tarefa declara entradas e saídas (linhagem), roda dentro de um span (log com duração e status),
tem retry com espera exponencial e para o pipeline se falhar. No fim, confere o SLA de carga,
grava ops.pipeline_runs e o relatório da execução, e dispara alerta se algo deu errado.

Em produção este DAG vira um job do Databricks Workflows, do Data Factory/Fabric ou do Airflow,
com as mesmas tarefas.

Uso: python -m litoral.pipeline.orchestrator --data-date 2026-12-29
"""
from __future__ import annotations

import argparse
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Callable

import yaml

from litoral.config import ROOT, get_settings
from litoral.llm.base import TrackedLLM
from litoral.llm.providers import get_client
from litoral.llm.registry import load_prompt
from litoral.notify import notify
from litoral.observability.logging import configure_logging, get_logger, log_event, new_trace, span
from litoral.observability.metrics import METRICS
from litoral.pipeline import bronze, enrich, gold, lineage, quality, silver
from litoral.pipeline.db import connect

log = get_logger("orchestrator")


@dataclass
class Task:
    name: str
    fn: Callable[[], dict | list | None]
    linhagem: dict[str, list[str]] = field(default_factory=dict)  # saída -> entradas de que ela depende
    retries: int = 1


def load_pipeline_config() -> dict:
    return yaml.safe_load((ROOT / "config" / "pipeline.yaml").read_text(encoding="utf-8"))


def run_pipeline(data_date: date, llm_provider: str | None = None) -> dict:
    s = get_settings()
    cfg = load_pipeline_config()
    configure_logging(s.log_level, s.logs_dir / "pipeline.jsonl")
    trace_id = new_trace()
    run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:6]}"
    con = connect(s.warehouse_path)
    prompt = load_prompt(cfg["enriquecimento"]["prompt"], cfg["enriquecimento"]["prompt_version"])
    llm = TrackedLLM(get_client(llm_provider or s.llm_provider, s.llm_model), budget_usd=s.llm_budget_usd,
                     retries=cfg["retries"]["tentativas"], backoff_s=cfg["retries"]["espera_inicial_s"])
    extractor = enrich.AtributosExtractor(llm, prompt)

    produtos_in = ["silver.produtos", "silver.produtos_atributos"]
    tasks = [
        Task("ingestao_bronze", lambda: bronze.run(con, s.landing_dir, run_id, cfg["volume_por_arquivo_vendas"]),
             {"bronze.lojas": ["landing/lojas.csv"], "bronze.produtos": ["landing/produtos.jsonl"],
              "bronze.vendas": ["landing/vendas/*.csv"]}, retries=cfg["retries"]["tentativas"]),
        Task("transformacao_silver", lambda: silver.run(con, s.pii_salt),
             {"silver.lojas": ["bronze.lojas"], "silver.produtos": ["bronze.produtos"],
              "silver.vendas": ["bronze.vendas", "silver.produtos", "silver.lojas"],
              "silver.quarentena_vendas": ["bronze.vendas"]}),
        Task("qualidade_silver_cadastros", lambda: _quality_silver_base(con, run_id, data_date),
             {"ops.quality_results": ["silver.lojas", "silver.produtos", "silver.vendas"]}),
        Task("enriquecimento_llm", lambda: enrich.run(con, extractor, cfg["enriquecimento"]["max_falhas_percentual"]),
             {"silver.produtos_atributos": ["silver.produtos"], "silver.quarentena_produtos": ["silver.produtos"]}),
        Task("qualidade_silver", lambda: quality.run_checks(con, "silver", run_id, data_date),
             {"ops.quality_results": ["silver.produtos_atributos"]}),
        Task("modelagem_gold", lambda: gold.run(con),
             {"gold.dim_loja": ["silver.lojas"], "gold.dim_produto": produtos_in, "gold.dim_data": ["silver.vendas"],
              "gold.fato_vendas": ["silver.vendas", "gold.dim_loja", "gold.dim_produto", "gold.dim_data"]}),
        Task("qualidade_gold", lambda: quality.run_checks(con, "gold", run_id, data_date),
             {"ops.quality_results": ["gold.fato_vendas", "gold.dim_produto", "gold.dim_loja"]}),
    ]

    started = time.perf_counter()
    status, erro, resultados = "sucesso", None, {}
    with span(log, "pipeline", run_id=run_id, data_date=data_date.isoformat(), provider=llm.provider):
        for t in tasks:
            try:
                resultados[t.name] = _run_task(t)
                for saida, entradas in t.linhagem.items():
                    lineage.record(con, run_id, t.name, entradas, [saida])
            except Exception as exc:  # noqa: BLE001 - registrar e alertar qualquer falha
                status, erro = "falha", f"{t.name}: {type(exc).__name__}: {exc}"
                break
    duration = time.perf_counter() - started
    sla_ok = duration <= cfg["sla"]["max_duration_seconds"]
    _record_run(con, run_id, trace_id, data_date, status, duration, sla_ok, llm, erro)
    lineage.export(con, run_id, s.data_dir)
    report = {"run_id": run_id, "trace_id": trace_id, "status": status, "erro": erro,
              "duracao_s": round(duration, 2), "sla_ok": sla_ok, "custo_llm_usd": round(llm.spent_usd, 6),
              "resultados": {k: v for k, v in resultados.items() if not isinstance(v, list)},
              "metricas": METRICS.snapshot()}
    METRICS.write(s.logs_dir / f"{run_id}.json")
    if status != "sucesso" or not sla_ok:
        notify(f"Pipeline Litoral {status}", erro or f"SLA estourado: {duration:.0f}s", "alerta",
               {"run_id": run_id, "trace_id": trace_id})
    con.close()
    return report


def _quality_silver_base(con, run_id: str, data_date: date) -> list[dict]:
    """Qualidade dos cadastros e vendas antes de gastar com LLM (a tabela de atributos ainda pode não existir)."""
    from litoral.pipeline.contracts import load_contracts

    results = []
    for table, spec in load_contracts().items():
        if table in ("silver.lojas", "silver.produtos", "silver.vendas"):
            for chk in quality.checks_for(table, spec, data_date):
                v = con.execute(chk.sql).fetchone()[0]
                results.append({"tabela": table, "regra": chk.name, "violacoes": v})
    falhas = [r for r in results if r["violacoes"]]
    log_event(log, "quality.summary", camada="silver_base", regras=len(results), falhas=len(falhas), detalhes=falhas)
    if falhas:
        raise quality.DataQualityError(f"falhas de qualidade antes do enriquecimento: {falhas}")
    return results


def _run_task(t: Task):
    attempt = 0
    while True:
        attempt += 1
        try:
            with span(log, f"task.{t.name}", attempt=attempt) as sp:
                out = t.fn()
                if isinstance(out, dict):
                    sp.update(resultado=out)
                return out
        except quality.DataQualityError:
            raise  # dado ruim não melhora com retry
        except Exception:
            if attempt >= t.retries:
                raise
            time.sleep(0.5 * 2 ** (attempt - 1))


def _record_run(con, run_id, trace_id, data_date, status, duration, sla_ok, llm, erro) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
        run_id VARCHAR, trace_id VARCHAR, data_referencia DATE, status VARCHAR, duracao_s DOUBLE,
        sla_ok BOOLEAN, provedor_llm VARCHAR, modelo_llm VARCHAR, custo_llm_usd DOUBLE, erro VARCHAR,
        finalizado_em TIMESTAMP)""")
    con.execute("INSERT INTO ops.pipeline_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [run_id, trace_id, data_date, status, round(duration, 3), sla_ok, llm.provider, llm.model,
                 llm.spent_usd, erro, datetime.now(timezone.utc)])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-date", type=date.fromisoformat, default=date.today())
    p.add_argument("--provider", default=None)
    args = p.parse_args(argv)
    report = run_pipeline(args.data_date, args.provider)
    import json

    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    return 0 if report["status"] == "sucesso" else 1


if __name__ == "__main__":
    sys.exit(main())
