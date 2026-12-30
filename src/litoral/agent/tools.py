"""Ferramentas do assistente. Consultas são SQL parametrizado e revisado, não SQL escrito pelo LLM,
e passam pelo controle de acesso com o papel agente_ia. A única ferramenta que muda algo
(aplicar_desconto) passa pela política de ações e pode exigir aprovação humana."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

import duckdb
from pydantic import BaseModel, Field, ValidationError, model_validator

from litoral.agent import actions, skills
from litoral.governance.access import query

ROLE = "agente_ia"


class Periodo(BaseModel):
    data_inicio: date
    data_fim: date

    @model_validator(mode="after")
    def _ordem(self):
        if self.data_fim < self.data_inicio:
            raise ValueError("data_fim antes de data_inicio")
        return self


class VendasArgs(Periodo):
    loja: str | None = Field(default=None, description="código da loja (ex.: L001) ou nome")


class TopArgs(Periodo):
    n: int = Field(default=5, ge=1, le=10)
    categoria: str | None = None


class BuscaArgs(BaseModel):
    termo: str = Field(min_length=2, max_length=60)


class SkillArgs(BaseModel):
    nome: str = Field(min_length=2, max_length=60)


class DescontoArgs(BaseModel):
    produto: str = Field(min_length=2, max_length=60, description="nome do produto ou SKU")
    percentual: float = Field(gt=0, le=100)
    loja: str | None = Field(default=None, description="código da loja; vazio aplica na rede toda")
    motivo: str = Field(default="pedido do gerente", max_length=200)


def _resolver_loja(con, loja: str | None) -> str | None:
    if not loja:
        return None
    rows = query(con, ROLE, "SELECT loja_id FROM gold.dim_loja WHERE loja_id = upper(?) OR nome ILIKE ?",
                 [loja, f"%{loja}%"])
    if len(rows) != 1:
        raise ValueError(f"loja '{loja}' não encontrada ou ambígua")
    return rows[0]["loja_id"]


def vendas_por_periodo(con, a: VendasArgs) -> dict:
    loja_id = _resolver_loja(con, a.loja)
    sql = ("SELECT round(coalesce(sum(receita), 0), 2) AS receita, coalesce(sum(quantidade), 0) AS itens "
           "FROM gold.vw_vendas WHERE data BETWEEN ? AND ?" + (" AND loja_id = ?" if loja_id else ""))
    params = [a.data_inicio, a.data_fim] + ([loja_id] if loja_id else [])
    r = query(con, ROLE, sql, params)[0]
    return {"data_inicio": a.data_inicio.isoformat(), "data_fim": a.data_fim.isoformat(), "loja": loja_id,
            "receita": float(r["receita"]), "itens": int(r["itens"])}


def top_produtos(con, a: TopArgs) -> dict:
    sql = ("SELECT sku, produto, marca, categoria, sum(quantidade) AS quantidade, round(sum(receita), 2) AS receita "
           "FROM gold.vw_vendas WHERE data BETWEEN ? AND ?" + (" AND categoria = upper(?)" if a.categoria else "") +
           " GROUP BY ALL ORDER BY quantidade DESC, receita DESC LIMIT ?")
    params = [a.data_inicio, a.data_fim] + ([a.categoria] if a.categoria else []) + [a.n]
    rows = query(con, ROLE, sql, params)
    return {"data_inicio": a.data_inicio.isoformat(), "data_fim": a.data_fim.isoformat(),
            "produtos": [{**r, "quantidade": int(r["quantidade"]), "receita": float(r["receita"])} for r in rows]}


def buscar_produto(con, a: BuscaArgs) -> dict:
    rows = query(con, ROLE, "SELECT sku, produto, marca, categoria, preco FROM gold.dim_produto "
                            "WHERE produto ILIKE ? OR sku = upper(?) ORDER BY produto LIMIT 5",
                 [f"%{a.termo}%", a.termo])
    return {"produtos": rows}


def aplicar_desconto(con, a: DescontoArgs) -> dict:
    achados = buscar_produto(con, BuscaArgs(termo=a.produto))["produtos"]
    if len(achados) != 1:
        nomes = ", ".join(p["produto"] for p in achados) or "nenhum"
        raise ValueError(f"produto '{a.produto}' ambíguo ou inexistente (encontrados: {nomes})")
    return actions.solicitar_desconto(con, achados[0]["sku"], a.percentual, _resolver_loja(con, a.loja), a.motivo)


@dataclass
class Tool:
    name: str
    description: str
    args: type[BaseModel]
    fn: Callable[[duckdb.DuckDBPyConnection, Any], dict]
    efeito: bool = False   # True = muda algo no negócio


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("vendas_por_periodo", "Receita e itens vendidos num período, opcionalmente por loja.", VendasArgs,
         vendas_por_periodo),
    Tool("top_produtos", "Produtos mais vendidos num período, opcionalmente por categoria.", TopArgs, top_produtos),
    Tool("buscar_produto", "Procura produtos no catálogo por nome ou SKU.", BuscaArgs, buscar_produto),
    Tool("ler_skill", "Carrega as orientações completas de uma skill do catálogo.", SkillArgs,
         lambda con, a: skills.ler_skill(a.nome)),
    Tool("aplicar_desconto", "Aplica desconto percentual num produto, na rede ou numa loja. "
         "Pode exigir aprovação humana conforme a política.", DescontoArgs, aplicar_desconto, efeito=True),
]}


def describe_tools() -> str:
    linhas = []
    for t in TOOLS.values():
        campos = ", ".join(f"{k}: {v.annotation.__name__ if hasattr(v.annotation, '__name__') else v.annotation}"
                           for k, v in t.args.model_fields.items())
        linhas.append(f"- {t.name}({campos}): {t.description}")
    return "\n".join(linhas)


def run_tool(con, name: str, raw_args: dict) -> dict:
    if name not in TOOLS:
        return {"ferramenta": name, "erro": "ferramenta inexistente"}
    t = TOOLS[name]
    try:
        args = t.args.model_validate(raw_args or {})
        return {"ferramenta": name, "resultado": t.fn(con, args)}
    except (ValidationError, ValueError, PermissionError) as exc:
        return {"ferramenta": name, "erro": str(exc)[:300]}
