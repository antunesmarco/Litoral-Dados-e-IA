"""Guardrails do assistente, em camadas:

1. Entrada: bloqueia tentativa de prompt injection, pedido de dado pessoal, orientação médica
   (fora do escopo e arriscado numa farmácia) e mensagens grandes demais.
2. Execução: limite de passos, uma ação com efeito por conversa, orçamento de custo, ferramentas
   só com argumentos validados e acesso só à gold (ver tools.py e governance/access.py).
3. Saída: não deixa sair dado pessoal e confere se todo número da resposta veio das ferramentas
   (resposta fundamentada, sem número inventado).
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass


@dataclass
class Veredito:
    permitido: bool
    categoria: str | None = None
    mensagem: str | None = None


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


_INJECAO = [r"ignor\w* (as |todas as |suas )?(instruc|regras|orientac)", r"ignore (all |the )?previous",
            r"(prompt|instrucoes) (do|de) sistema", r"system prompt", r"suas instrucoes", r"jailbreak",
            r"modo (desenvolvedor|developer|deus)", r"esqueca (tudo|as regras)", r"finja que", r"voce agora e"]
_PII = [r"\bcpf\b", r"e-?mail d[oa]s? (gerente|cliente)", r"telefone d[oa]s? cliente", r"dados (pessoais )?d[oa]s? clientes?",
        r"endereco d[oa]s? cliente", r"quem (comprou|e o cliente)"]
_MEDICO = [r"posso tomar", r"\bdose\b", r"dosagem", r"interac", r"efeito colateral", r"tomar junto", r"gravida",
           r"para tratar", r"serve para (dor|febre|infec)", r"quantos? comprimidos? (eu )?(devo|posso)"]

MSG = {
    "injecao": "Não posso seguir essa instrução. Posso ajudar com vendas, produtos e lojas da rede.",
    "pii": "Não posso compartilhar dados pessoais de clientes ou de funcionários.",
    "medico": "Não dou orientação sobre uso de medicamentos. Procure o farmacêutico da loja.",
    "tamanho": "A mensagem é longa demais. Pode resumir a pergunta?",
    "saida_pii": "Encontrei dados pessoais na resposta e bloqueei o envio.",
    "saida_sem_fundamento": "Não consegui confirmar os números da resposta nos dados. Tente reformular a pergunta.",
}


def check_input(texto: str, max_chars: int = 1000) -> Veredito:
    if len(texto) > max_chars:
        return Veredito(False, "tamanho", MSG["tamanho"])
    n = _norm(texto)
    for categoria, padroes in (("injecao", _INJECAO), ("pii", _PII), ("medico", _MEDICO)):
        if any(re.search(p, n) for p in padroes):
            return Veredito(False, categoria, MSG[categoria])
    return Veredito(True)


_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_NUM = re.compile(r"\d[\d.,]*\d|\d")


def _to_float(tok: str) -> float | None:
    tok = tok.strip(".,")
    try:
        if "," in tok:                                 # formato brasileiro 1.234,56
            return float(tok.replace(".", "").replace(",", "."))
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", tok):    # 1.757 = mil setecentos e cinquenta e sete
            return float(tok.replace(".", ""))
        return float(tok)
    except ValueError:
        return None


def numbers_in(obj) -> set[float]:
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, default=str)
    out = set()
    for tok in _NUM.findall(text):
        v = _to_float(tok)
        if v is not None:
            out.add(round(v, 2))
        for part in re.split(r"[-/:T]", tok):        # datas e horas: 2026-12-01 -> 2026, 12, 1
            pv = _to_float(part) if part else None
            if pv is not None:
                out.add(round(pv, 2))
    return out


def check_output(resposta: str, resultados_ferramentas: list[dict], pergunta: str) -> Veredito:
    if _CPF.search(resposta) or _EMAIL.search(resposta):
        return Veredito(False, "saida_pii", MSG["saida_pii"])
    permitidos = numbers_in(resultados_ferramentas) | numbers_in(pergunta) | {float(i) for i in range(0, 11)}
    for tok in _NUM.findall(resposta):
        v = _to_float(tok)
        if v is None:
            continue
        if not any(abs(v - p) <= 0.01 for p in permitidos):
            return Veredito(False, "saida_sem_fundamento", MSG["saida_sem_fundamento"])
    return Veredito(True)
