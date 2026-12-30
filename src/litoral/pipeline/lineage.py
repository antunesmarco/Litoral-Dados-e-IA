"""Linhagem de dados no nível de tabela, registrada a cada execução.

Cada tarefa declara entradas e saídas; o orquestrador grava as arestas em ops.lineage e exporta
data/lineage.json (formato próximo ao OpenLineage) e data/lineage.mmd (diagrama Mermaid).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import duckdb


def record(con: duckdb.DuckDBPyConnection, run_id: str, job: str, inputs: list[str], outputs: list[str]) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS ops.lineage (
        run_id VARCHAR, job VARCHAR, entrada VARCHAR, saida VARCHAR, registrado_em TIMESTAMP)""")
    now = datetime.now(timezone.utc)
    for i in inputs:
        for o in outputs:
            con.execute("INSERT INTO ops.lineage VALUES (?, ?, ?, ?, ?)", [run_id, job, i, o, now])


def export(con: duckdb.DuckDBPyConnection, run_id: str, out_dir: Path) -> None:
    rows = con.execute("SELECT job, entrada, saida FROM ops.lineage WHERE run_id = ? ORDER BY 1",
                       [run_id]).fetchall()
    events = {}
    for job, i, o in rows:
        ev = events.setdefault(job, {"eventType": "COMPLETE", "run": {"runId": run_id},
                                     "job": {"namespace": "litoral", "name": job}, "inputs": [], "outputs": []})
        if {"name": i} not in ev["inputs"]:
            ev["inputs"].append({"name": i})
        if {"name": o} not in ev["outputs"]:
            ev["outputs"].append({"name": o})
    (out_dir / "lineage.json").write_text(json.dumps(list(events.values()), indent=2, ensure_ascii=False),
                                          encoding="utf-8")
    edges = sorted({(i, o) for _, i, o in rows})
    nid = lambda n: re.sub(r"[^A-Za-z0-9_]", "_", n)  # noqa: E731
    mmd = ["flowchart LR"] + [f'  {nid(i)}["{i}"] --> {nid(o)}["{o}"]' for i, o in edges]
    (out_dir / "lineage.mmd").write_text("\n".join(mmd) + "\n", encoding="utf-8")
