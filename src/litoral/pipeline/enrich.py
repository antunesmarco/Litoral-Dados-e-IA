"""Enriquecimento do catálogo com LLM: extrai atributos estruturados da descrição do fornecedor.

- Saída validada por esquema (Pydantic): o que não valida volta ao LLM uma vez com o erro, e depois
  vai para quarentena.
- Cache por SKU, hash da descrição e versão do prompt: só chama o LLM para o que é novo ou mudou.
- Tolerância a falhas: abaixo do limite de falhas o pipeline segue; acima, para.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Literal

import duckdb
from pydantic import BaseModel, Field, ValidationError, field_validator

from litoral.llm.base import TrackedLLM
from litoral.llm.registry import Prompt
from litoral.observability.logging import get_logger, log_event
from litoral.observability.metrics import METRICS

log = get_logger("enrich")

Categoria = Literal["MEDICAMENTO", "SUPLEMENTO", "DERMOCOSMETICO", "HIGIENE", "INFANTIL"]


class ProdutoAtributos(BaseModel):
    produto: str = Field(min_length=2, max_length=120)
    marca: str = Field(min_length=2, max_length=60)
    concentracao: str | None = None
    forma: str | None = None
    quantidade: int | None = Field(default=None, ge=1, le=100000)
    unidade: Literal["un", "ml", "g"] | None = None
    categoria: Categoria

    @field_validator("produto", "marca")
    @classmethod
    def _strip(cls, v: str) -> str:
        return " ".join(v.split())


class EnrichmentError(RuntimeError):
    pass


def _parse_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)  # tolera texto ou cercas de código em volta do JSON
    if not m:
        raise ValueError("resposta sem JSON")
    return json.loads(m.group(0))


class AtributosExtractor:
    def __init__(self, llm: TrackedLLM, prompt: Prompt):
        self.llm, self.prompt = llm, prompt

    def extrair(self, descricao: str) -> ProdutoAtributos:
        messages = [{"role": "user", "content": f'Descrição: "{descricao}"'}]
        for tentativa in (1, 2):
            resp = self.llm.complete(self.prompt.system, messages, prompt_name=self.prompt.name,
                                     prompt_version=self.prompt.version, max_tokens=300)
            try:
                return ProdutoAtributos.model_validate(_parse_json(resp.text))
            except (ValueError, ValidationError) as exc:
                METRICS.inc("enrich.respostas_invalidas")
                if tentativa == 2:
                    raise EnrichmentError(str(exc)[:300]) from exc
                messages += [{"role": "assistant", "content": resp.text},
                             {"role": "user", "content": f"A resposta não passou na validação: {str(exc)[:300]}. "
                                                         "Responda de novo somente com o JSON correto."}]
        raise AssertionError("inalcançável")


def run(con: duckdb.DuckDBPyConnection, extractor: AtributosExtractor, max_falhas_pct: float) -> dict:
    con.execute("""CREATE TABLE IF NOT EXISTS silver.produtos_atributos (
        sku VARCHAR, descricao_hash VARCHAR, produto VARCHAR, marca VARCHAR, concentracao VARCHAR,
        forma VARCHAR, quantidade INTEGER, unidade VARCHAR, categoria VARCHAR,
        prompt_version VARCHAR, modelo VARCHAR, extraido_em TIMESTAMP)""")
    con.execute("""CREATE TABLE IF NOT EXISTS silver.quarentena_produtos (
        sku VARCHAR, descricao VARCHAR, erro VARCHAR, prompt_version VARCHAR, registrado_em TIMESTAMP)""")
    produtos = con.execute("SELECT sku, descricao FROM silver.produtos ORDER BY sku").fetchall()
    pv = extractor.prompt.version
    novos = falhas = 0
    for sku, descricao in produtos:
        h = hashlib.sha256(descricao.encode()).hexdigest()[:16]
        ja = con.execute("SELECT count(*) FROM silver.produtos_atributos WHERE sku = ? AND descricao_hash = ? "
                         "AND prompt_version = ?", [sku, h, pv]).fetchone()[0]
        if ja:
            continue
        try:
            a = extractor.extrair(descricao)
        except EnrichmentError as exc:
            falhas += 1
            con.execute("INSERT INTO silver.quarentena_produtos VALUES (?, ?, ?, ?, ?)",
                        [sku, descricao, str(exc), pv, datetime.now(timezone.utc)])
            log_event(log, "enrich.quarentena", 30, sku=sku, erro=str(exc)[:200])
            continue
        con.execute("DELETE FROM silver.produtos_atributos WHERE sku = ?", [sku])
        con.execute("INSERT INTO silver.produtos_atributos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [sku, h, a.produto, a.marca, a.concentracao, a.forma, a.quantidade, a.unidade, a.categoria,
                     pv, extractor.llm.model, datetime.now(timezone.utc)])
        novos += 1
    total = len(produtos)
    pct = 100 * falhas / total if total else 0
    METRICS.inc("enrich.novos", novos)
    METRICS.inc("enrich.falhas", falhas)
    if pct > max_falhas_pct:
        raise EnrichmentError(f"{pct:.1f}% de falhas no enriquecimento (limite {max_falhas_pct}%)")
    return {"produtos": total, "enriquecidos_agora": novos, "falhas": falhas, "prompt_version": pv}
