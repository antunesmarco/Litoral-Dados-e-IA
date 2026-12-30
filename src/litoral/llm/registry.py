"""Registro de prompts versionados. O prompt é artefato de produção: tem versão, dono e hash,
e cada resultado (no lakehouse e nas evals) guarda a versão que o gerou."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml

PROMPTS_DIR = Path(__file__).parent / "prompts"


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    owner: str
    system: str
    sha: str


def load_prompt(name: str, version: str) -> Prompt:
    path = PROMPTS_DIR / f"{name}.{version}.yaml"
    raw = path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    return Prompt(name=name, version=version, owner=data["owner"], system=data["system"].strip(),
                  sha=hashlib.sha256(raw.encode()).hexdigest()[:12])


def list_versions(name: str) -> list[str]:
    return sorted(p.name.split(".")[1] for p in PROMPTS_DIR.glob(f"{name}.*.yaml"))
