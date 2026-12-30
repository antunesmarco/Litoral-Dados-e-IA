"""Camada bronze: cópia fiel da origem, tudo como texto, com metadados de ingestão.

Idempotente: cada arquivo é identificado pelo hash do conteúdo e não entra duas vezes.
Reprocessar o mesmo lote não duplica nada.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from litoral.observability.logging import get_logger, log_event
from litoral.observability.metrics import METRICS
from litoral.pipeline.db import table_exists

log = get_logger("bronze")

PRODUTOS_COLS = "{'sku': 'VARCHAR', 'descricao': 'VARCHAR', 'preco': 'VARCHAR', 'fornecedor': 'VARCHAR'}"


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _reader(path: Path) -> str:
    if path.suffix == ".jsonl":
        return f"read_json(?, format='newline_delimited', columns={PRODUTOS_COLS})"
    return "read_csv(?, all_varchar=true, header=true)"


def ingest_file(con: duckdb.DuckDBPyConnection, path: Path, table: str, batch_id: str,
                volume: dict | None = None) -> int:
    file_hash = _hash(path)
    if con.execute("SELECT count(*) FROM ops.ingest_log WHERE file_hash = ?", [file_hash]).fetchone()[0]:
        log_event(log, "bronze.skip", arquivo=path.name, motivo="arquivo já ingerido")
        return 0
    select = (f"SELECT *, ? AS _source_file, ? AS _file_hash, ? AS _batch_id, "
              f"current_timestamp AS _ingested_at FROM {_reader(path)}")
    params = [path.name, file_hash, batch_id, str(path)]
    if not table_exists(con, table):
        con.execute(f"CREATE TABLE {table} AS {select}", params)
    else:
        con.execute(f"INSERT INTO {table} BY NAME {select}", params)
    rows = con.execute(f"SELECT count(*) FROM {table} WHERE _file_hash = ?", [file_hash]).fetchone()[0]
    con.execute("INSERT INTO ops.ingest_log VALUES (?, ?, ?, ?, ?, ?)",
                [path.name, file_hash, table, rows, batch_id, datetime.now(timezone.utc)])
    if volume and not (volume["min_rows"] <= rows <= volume["max_rows"]):
        log_event(log, "bronze.volume_fora_do_esperado", 30, arquivo=path.name, linhas=rows, esperado=volume)
        METRICS.inc("quality.alertas_volume")
    METRICS.inc(f"rows.{table}", rows)
    return rows


def run(con: duckdb.DuckDBPyConnection, landing: Path, batch_id: str, volume_vendas: dict) -> dict:
    con.execute("""CREATE TABLE IF NOT EXISTS ops.ingest_log (
        arquivo VARCHAR, file_hash VARCHAR, tabela VARCHAR, linhas BIGINT, batch_id VARCHAR, ingerido_em TIMESTAMP)""")
    total = {"bronze.lojas": ingest_file(con, landing / "lojas.csv", "bronze.lojas", batch_id),
             "bronze.produtos": ingest_file(con, landing / "produtos.jsonl", "bronze.produtos", batch_id),
             "bronze.vendas": 0}
    for f in sorted((landing / "vendas").glob("vendas_*.csv")):
        total["bronze.vendas"] += ingest_file(con, f, "bronze.vendas", batch_id, volume_vendas)
    return total
