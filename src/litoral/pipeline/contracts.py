"""Leitura dos contratos de dados (contracts/*.yaml)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from litoral.config import ROOT

CONTRACTS_DIR = ROOT / "contracts"


@lru_cache
def load_contracts(directory: Path = CONTRACTS_DIR) -> dict[str, dict]:
    tables: dict[str, dict] = {}
    for f in sorted(directory.glob("*.yaml")):
        tables.update(yaml.safe_load(f.read_text(encoding="utf-8"))["tables"])
    return tables


def pii_columns() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for table, spec in load_contracts().items():
        cols = {c for c, s in spec["columns"].items() if s.get("pii") is True}
        if cols:
            out[table] = cols
    return out
