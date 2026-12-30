"""Testes de qualidade de dados gerados a partir dos contratos.

Cada regra do contrato vira uma consulta que conta violações: nulos, duplicidade, valores aceitos,
mínimos, integridade referencial, volumetria e atraso (freshness). O resultado fica em
ops.quality_results, e uma falha de severidade "error" interrompe o pipeline antes de a camada
seguinte ser publicada (Definition of Done de dados).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

import duckdb

from litoral.observability.logging import get_logger, log_event
from litoral.pipeline.contracts import load_contracts

log = get_logger("quality")


class DataQualityError(RuntimeError):
    pass


@dataclass
class Check:
    table: str
    name: str
    sql: str               # devolve a quantidade de violações
    severity: str = "error"


def checks_for(table: str, spec: dict, data_date: date | None = None) -> list[Check]:
    out: list[Check] = []
    for col, s in spec["columns"].items():
        if s.get("nullable") is False:
            out.append(Check(table, f"not_null:{col}", f"SELECT count(*) FROM {table} WHERE {col} IS NULL"))
        if s.get("unique"):
            out.append(Check(table, f"unique:{col}",
                             f"SELECT count(*) FROM (SELECT {col} FROM {table} GROUP BY {col} HAVING count(*) > 1)"))
        if "accepted_values" in s:
            vals = ", ".join(f"'{v}'" for v in s["accepted_values"])
            out.append(Check(table, f"accepted_values:{col}",
                             f"SELECT count(*) FROM {table} WHERE {col} IS NOT NULL AND {col} NOT IN ({vals})"))
        if "min" in s:
            out.append(Check(table, f"min:{col}", f"SELECT count(*) FROM {table} WHERE {col} < {s['min']}"))
        if "references" in s:
            ref_table, ref_col = s["references"].rsplit(".", 1)
            out.append(Check(table, f"references:{col}",
                             f"SELECT count(*) FROM {table} t WHERE NOT EXISTS "
                             f"(SELECT 1 FROM {ref_table} r WHERE r.{ref_col} = t.{col})"))
    vol = spec.get("volume")
    if vol:
        out.append(Check(table, "volume",
                         f"SELECT CASE WHEN count(*) BETWEEN {vol['min_rows']} AND {vol['max_rows']} "
                         f"THEN 0 ELSE 1 END FROM {table}"))
    fresh = spec.get("freshness")
    if fresh and data_date:
        out.append(Check(table, "freshness",
                         f"SELECT CASE WHEN max({fresh['column']})::DATE >= DATE '{data_date.isoformat()}' "
                         f"- INTERVAL {fresh['max_delay_days']} DAY THEN 0 ELSE 1 END FROM {table}"))
    return out


def run_checks(con: duckdb.DuckDBPyConnection, layer: str, run_id: str, data_date: date | None = None,
               raise_on_error: bool = True) -> list[dict]:
    con.execute("""CREATE TABLE IF NOT EXISTS ops.quality_results (
        run_id VARCHAR, tabela VARCHAR, regra VARCHAR, violacoes BIGINT, severidade VARCHAR,
        aprovado BOOLEAN, executado_em TIMESTAMP)""")
    results = []
    for table, spec in load_contracts().items():
        if not table.startswith(f"{layer}."):
            continue
        for chk in checks_for(table, spec, data_date):
            violations = con.execute(chk.sql).fetchone()[0]
            ok = violations == 0
            results.append({"tabela": table, "regra": chk.name, "violacoes": violations,
                            "severidade": chk.severity, "aprovado": ok})
            con.execute("INSERT INTO ops.quality_results VALUES (?, ?, ?, ?, ?, ?, ?)",
                        [run_id, table, chk.name, violations, chk.severity, ok, datetime.now(timezone.utc)])
    failed = [r for r in results if not r["aprovado"]]
    log_event(log, "quality.summary", camada=layer, regras=len(results), falhas=len(failed),
              detalhes=failed[:10])
    if raise_on_error and any(r["severidade"] == "error" for r in failed):
        raise DataQualityError(f"{len(failed)} regra(s) de qualidade falharam na camada {layer}: {failed[:5]}")
    return results
