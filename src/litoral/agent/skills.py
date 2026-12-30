"""Skills do agente: orientações em linguagem natural, versionadas em skills/<nome>/SKILL.md.

Os guardrails têm duas camadas que se complementam:
- skills (esta camada): dizem ao modelo como se comportar, explicam o porquê e cobrem nuances que regra
  nenhuma pega (pedir o dado que falta, não dividir desconto, explicar a alçada);
- regras determinísticas (guardrails.py, access.py, actions.py): barram em código o que não pode acontecer
  nem se o modelo errar ou for enganado.
Cada skill declara em `regras_deterministicas` quais regras de código a garantem; um teste confere que elas
existem, então nenhuma orientação crítica fica só no texto.
"""
from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from litoral.config import ROOT

SKILLS_DIR = ROOT / "skills"


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    version: str
    owner: str
    body: str
    sha: str
    sempre: bool = False
    gatilhos: tuple[str, ...] = ()
    regras_deterministicas: tuple[str, ...] = field(default_factory=tuple)


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def parse_skill(path: Path) -> Skill:
    raw = path.read_text(encoding="utf-8")
    _, front, body = raw.split("---", 2)
    meta = yaml.safe_load(front)
    return Skill(name=meta["name"], description=meta["description"], version=str(meta["version"]),
                 owner=meta["owner"], body=body.strip(), sha=hashlib.sha256(raw.encode()).hexdigest()[:12],
                 sempre=bool(meta.get("sempre")), gatilhos=tuple(meta.get("gatilhos") or ()),
                 regras_deterministicas=tuple(meta.get("regras_deterministicas") or ()))


@lru_cache
def load_skills(directory: Path = SKILLS_DIR) -> dict[str, Skill]:
    return {s.name: s for s in (parse_skill(p) for p in sorted(directory.glob("*/SKILL.md")))}


def selecionar(pergunta: str, skills: dict[str, Skill] | None = None) -> list[Skill]:
    """Skills sempre ativas mais as que a pergunta aciona. Seleção determinística e auditável."""
    skills = skills or load_skills()
    n = _norm(pergunta)
    return [s for s in skills.values() if s.sempre or any(_norm(g) in n for g in s.gatilhos)]


def catalogo(skills: dict[str, Skill] | None = None) -> str:
    skills = skills or load_skills()
    return "\n".join(f"- {s.name}: {s.description}" for s in skills.values())


def render(ativas: list[Skill]) -> str:
    return "\n\n".join(f"## Skill: {s.name} (v{s.version})\n{s.body}" for s in ativas)


def ler_skill(nome: str) -> dict:
    """Ferramenta para o modelo carregar uma skill inteira quando precisar (divulgação progressiva)."""
    s = load_skills().get(nome)
    if not s:
        return {"erro": f"skill {nome} não existe", "disponiveis": list(load_skills())}
    return {"skill": s.name, "versao": s.version, "orientacoes": s.body}
