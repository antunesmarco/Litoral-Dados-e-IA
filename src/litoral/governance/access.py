"""Controle de acesso por papel na hora da consulta.

Regras: só leitura (SELECT/WITH, um comando por vez), só os schemas liberados para o papel,
nenhuma coluna PII para papéis sem permissão e nenhuma função que leia arquivos do disco.
Em produção a mesma política vira GRANT e máscara de coluna no Unity Catalog / Purview / Lake
Formation (infra/); aqui ela fica testável no CI.
"""
from __future__ import annotations

import re
from functools import lru_cache

import duckdb
import yaml

from litoral.config import ROOT
from litoral.observability.logging import get_logger, log_event
from litoral.pipeline.contracts import pii_columns

log = get_logger("access")

_FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|detach|copy|pragma|install|load|"
                        r"export|import|call|set|grant|revoke)\b", re.I)
_FILE_FUNCS = re.compile(r"\b(read_csv|read_json|read_parquet|read_text|read_blob|glob|httpfs)\w*\s*\(", re.I)
_SCHEMA_REF = re.compile(r"\b(bronze|silver|gold|ops|main|information_schema)\.", re.I)


class AccessDenied(PermissionError):
    pass


@lru_cache
def load_roles() -> dict:
    return yaml.safe_load((ROOT / "config" / "access.yaml").read_text(encoding="utf-8"))["roles"]


def authorize(role: str, sql: str) -> None:
    roles = load_roles()
    if role not in roles:
        raise AccessDenied(f"papel desconhecido: {role}")
    stmt = sql.strip().rstrip(";")
    if ";" in stmt:
        raise AccessDenied("só um comando por consulta")
    if not re.match(r"^\s*(select|with)\b", stmt, re.I) or _FORBIDDEN.search(stmt):
        raise AccessDenied("só consultas de leitura são permitidas")
    if _FILE_FUNCS.search(stmt):
        raise AccessDenied("leitura direta de arquivos não é permitida")
    allowed = set(roles[role]["schemas"])
    for schema in {m.lower() for m in _SCHEMA_REF.findall(stmt)}:
        if schema not in allowed:
            raise AccessDenied(f"papel {role} não tem acesso ao schema {schema}")
    if not roles[role].get("pii"):
        for table, cols in pii_columns().items():
            for col in cols:
                if re.search(rf"\b{col}\b", stmt, re.I):
                    raise AccessDenied(f"papel {role} não pode ler a coluna pessoal {table}.{col}")


def query(con: duckdb.DuckDBPyConnection, role: str, sql: str, params: list | None = None) -> list[dict]:
    try:
        authorize(role, sql)
    except AccessDenied as exc:
        log_event(log, "access.negado", 30, papel=role, motivo=str(exc))
        raise
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]
