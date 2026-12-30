"""Ações com efeito no negócio e o fluxo de aprovação humana (human in the loop).

O LLM nunca executa uma ação diretamente: ele só pede. A política (config/regras_acoes.yaml)
decide uma de três saídas:
- EXECUTADA: dentro da alçada do assistente, aplicada na hora;
- PENDENTE_APROVACAO: bate numa regra de negócio, vira pedido em ops.aprovacoes, notifica o
  aprovador e só é aplicada quando uma pessoa aprova (CLI ou tela web);
- REJEITADA_POLITICA: fora do permitido, nem com aprovação.
Toda decisão vai para ops.auditoria_acoes com o trace_id da conversa.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import duckdb
import yaml

from litoral.config import ROOT
from litoral.notify import notify
from litoral.observability.logging import current_trace_id, get_logger, log_event

log = get_logger("actions")


@dataclass
class Decisao:
    status: str                    # EXECUTADA | PENDENTE_APROVACAO | REJEITADA_POLITICA
    regra: str
    aprovador: str | None = None


class AprovacaoInvalida(RuntimeError):
    pass


def load_rules() -> dict:
    return yaml.safe_load((ROOT / "config" / "regras_acoes.yaml").read_text(encoding="utf-8"))


def ensure_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS ops.promocoes (
        promocao_id VARCHAR, sku VARCHAR, loja_id VARCHAR, percentual DOUBLE, preco_original DOUBLE,
        preco_promocional DOUBLE, origem VARCHAR, aprovacao_id VARCHAR, aprovado_por VARCHAR,
        executado_em TIMESTAMP)""")
    con.execute("""CREATE TABLE IF NOT EXISTS ops.aprovacoes (
        aprovacao_id VARCHAR, acao VARCHAR, parametros VARCHAR, regra VARCHAR, aprovador_necessario VARCHAR,
        status VARCHAR, solicitado_em TIMESTAMP, expira_em TIMESTAMP, trace_id VARCHAR,
        decidido_por VARCHAR, decidido_em TIMESTAMP, comentario VARCHAR)""")
    con.execute("""CREATE TABLE IF NOT EXISTS ops.auditoria_acoes (
        acao VARCHAR, parametros VARCHAR, decisao VARCHAR, regra VARCHAR, ator VARCHAR, trace_id VARCHAR,
        registrado_em TIMESTAMP)""")


def avaliar_desconto(percentual: float, categoria: str, regras: dict | None = None) -> Decisao:
    r = (regras or load_rules())["aplicar_desconto"]
    if percentual <= 0:
        return Decisao("REJEITADA_POLITICA", "percentual precisa ser maior que zero")
    if percentual > r["limite_maximo_percentual"]:
        return Decisao("REJEITADA_POLITICA", f"desconto acima do máximo de {r['limite_maximo_percentual']}%")
    if categoria in r["categorias_com_aprovacao"]:
        return Decisao("PENDENTE_APROVACAO", f"produto da categoria {categoria} exige aprovação",
                       r["categorias_com_aprovacao"][categoria])
    if percentual > r["limite_automatico_percentual"]:
        return Decisao("PENDENTE_APROVACAO",
                       f"desconto acima da alçada automática de {r['limite_automatico_percentual']}%",
                       r["aprovador_acima_do_limite"])
    return Decisao("EXECUTADA", f"dentro da alçada automática de {r['limite_automatico_percentual']}%")


def _auditar(con, acao: str, params: dict, decisao: str, regra: str, ator: str) -> None:
    con.execute("INSERT INTO ops.auditoria_acoes VALUES (?, ?, ?, ?, ?, ?, ?)",
                [acao, json.dumps(params, ensure_ascii=False), decisao, regra, ator, current_trace_id(),
                 datetime.now(timezone.utc)])
    log_event(log, "acao.decisao", acao=acao, decisao=decisao, regra=regra, ator=ator, parametros=params)


def _executar_desconto(con, p: dict, origem: str, aprovacao_id: str | None, aprovado_por: str | None) -> dict:
    preco_promo = round(p["preco_original"] * (1 - p["percentual"] / 100), 2)
    promo_id = f"PROMO-{uuid.uuid4().hex[:8].upper()}"
    con.execute("INSERT INTO ops.promocoes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [promo_id, p["sku"], p.get("loja_id"), p["percentual"], p["preco_original"], preco_promo,
                 origem, aprovacao_id, aprovado_por, datetime.now(timezone.utc)])
    return {"promocao_id": promo_id, "preco_promocional": preco_promo}


def solicitar_desconto(con: duckdb.DuckDBPyConnection, sku: str, percentual: float, loja_id: str | None,
                       motivo: str, solicitante: str = "assistente_ia") -> dict:
    ensure_tables(con)
    prod = con.execute("SELECT sku, produto, categoria, preco FROM gold.dim_produto WHERE sku = ?",
                       [sku]).fetchone()
    if not prod:
        return {"status": "ERRO", "erro": f"SKU {sku} não existe"}
    _, nome, categoria, preco = prod
    if preco is None:
        return {"status": "ERRO", "erro": f"{nome} está sem preço no cadastro"}
    params = {"sku": sku, "produto": nome, "categoria": categoria, "loja_id": loja_id,
              "percentual": percentual, "preco_original": preco, "motivo": motivo}
    d = avaliar_desconto(percentual, categoria)
    _auditar(con, "aplicar_desconto", params, d.status, d.regra, solicitante)
    if d.status == "EXECUTADA":
        return {"status": d.status, "regra": d.regra, **params,
                **_executar_desconto(con, params, "automatica", None, None)}
    if d.status == "REJEITADA_POLITICA":
        return {"status": d.status, "regra": d.regra, **params}
    aprov_id = f"APR-{uuid.uuid4().hex[:6].upper()}"
    agora = datetime.now(timezone.utc)
    expira = agora + timedelta(hours=load_rules()["aplicar_desconto"]["validade_aprovacao_horas"])
    con.execute("INSERT INTO ops.aprovacoes VALUES (?, ?, ?, ?, ?, 'PENDENTE', ?, ?, ?, NULL, NULL, NULL)",
                [aprov_id, "aplicar_desconto", json.dumps(params, ensure_ascii=False), d.regra, d.aprovador,
                 agora, expira, current_trace_id()])
    onde = f"na loja {loja_id}" if loja_id else "em toda a rede"
    notify(f"Aprovação necessária: {aprov_id}",
           f"O assistente pediu {percentual:g}% de desconto em {nome} {onde}. Regra: {d.regra}. "
           f"Aprovador: {d.aprovador}. Aprove ou recuse em http://localhost:8765 ou com "
           f"'python -m litoral.agent.aprovacoes aprovar {aprov_id} --por <seu nome>'.",
           "aprovacao", {"aprovacao_id": aprov_id, **params})
    return {"status": d.status, "regra": d.regra, "aprovacao_id": aprov_id, "aprovador": d.aprovador, **params}


def listar(con: duckdb.DuckDBPyConnection, status: str | None = None) -> list[dict]:
    ensure_tables(con)
    sql = "SELECT * FROM ops.aprovacoes" + (" WHERE status = ?" if status else "") + " ORDER BY solicitado_em DESC"
    cur = con.execute(sql, [status] if status else [])
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def decidir(con: duckdb.DuckDBPyConnection, aprovacao_id: str, aprovar: bool, por: str,
            comentario: str = "") -> dict:
    ensure_tables(con)
    if not por.strip():
        raise AprovacaoInvalida("informe quem está decidindo")
    row = con.execute("SELECT parametros, status, expira_em FROM ops.aprovacoes WHERE aprovacao_id = ?",
                      [aprovacao_id]).fetchone()
    if not row:
        raise AprovacaoInvalida(f"pedido {aprovacao_id} não existe")
    params, status, expira = json.loads(row[0]), row[1], row[2]
    if status != "PENDENTE":
        raise AprovacaoInvalida(f"pedido {aprovacao_id} já está {status}")
    agora = datetime.now(timezone.utc)
    if expira and agora.replace(tzinfo=None) > expira.replace(tzinfo=None):
        con.execute("UPDATE ops.aprovacoes SET status = 'EXPIRADA' WHERE aprovacao_id = ?", [aprovacao_id])
        raise AprovacaoInvalida(f"pedido {aprovacao_id} expirou")
    novo = "APROVADA" if aprovar else "RECUSADA"
    con.execute("UPDATE ops.aprovacoes SET status = ?, decidido_por = ?, decidido_em = ?, comentario = ? "
                "WHERE aprovacao_id = ?", [novo, por, agora, comentario, aprovacao_id])
    _auditar(con, "aplicar_desconto", params, novo, comentario or "decisão humana", por)
    out = {"aprovacao_id": aprovacao_id, "status": novo, **params}
    if aprovar:
        out.update(_executar_desconto(con, params, "aprovacao_humana", aprovacao_id, por))
    return out
