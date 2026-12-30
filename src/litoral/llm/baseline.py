"""Linha de base determinística, sem rede, que fala o mesmo protocolo dos LLMs.

Para a extração usa regras e o dicionário de marcas do dado mestre; para o agente usa roteamento
por palavras-chave. Serve para três coisas: testes rápidos e reproduzíveis, CI de pull request
sem custo e sem segredo, e baseline nas evals (o LLM precisa ser melhor que as regras para valer
o custo).
"""
from __future__ import annotations

import json
import re
import unicodedata

from litoral.data.catalogo_referencia import MARCAS
from litoral.llm.base import LLMResponse


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)


_FORMAS = [("eferv", "comprimido efervescente"), ("gotas", "gotas"), ("comp", "comprimido"),
           ("caps", "cápsula"), ("capsul", "cápsula"), ("pomada", "pomada"), ("creme", "creme"),
           ("serum", "sérum"), ("fralda", "unidade"), ("lenco", "unidade"), ("escova", "unidade")]
_CATEGORIAS = [("INFANTIL", ("fralda", "lenco", "assadura", "infantil", "bebe")),
               ("SUPLEMENTO", ("vitamina d", "vitamina c 1", "omega", "whey")),
               ("DERMOCOSMETICO", ("protetor", "micelar", "serum", "hidratante facial")),
               ("HIGIENE", ("shampoo", "dental", "sabonete", "escova"))]


def extrair_por_regras(descricao: str) -> dict:
    texto = " ".join(descricao.split())
    norm = _sem_acento(texto)
    marca = next((m for m in MARCAS if _sem_acento(m) in norm), None)
    conc = re.search(r"\b(\d+(?:[.,]\d+)?\s?(?:mg/ml|mg|mcg|ui|g))\b", texto, re.I)
    concentracao = conc.group(1).replace(" ", "") if conc else None
    if concentracao and concentracao.lower().endswith("g") and not concentracao.lower().endswith("mg"):
        if float(re.sub(r"[^\d.]", "", concentracao.replace(",", "."))) >= 30:
            concentracao = None  # "900g" é embalagem, não dose
    qtd = re.search(r"(?:c/\s?)?\b(\d+)\s?(comprimidos?|c[aá]psulas?|caps|comp|unidades|un)\b", texto, re.I)
    if qtd:
        quantidade, unidade = int(qtd.group(1)), "un"
    else:
        vol = re.findall(r"\b(\d+)\s?(ml|g)\b", texto, re.I)
        quantidade, unidade = (int(vol[-1][0]), vol[-1][1].lower()) if vol else (None, None)
    forma = next((f for chave, f in _FORMAS if chave in norm), None)
    categoria = next((c for c, chaves in _CATEGORIAS if any(k in norm for k in chaves)), None)
    if categoria is None:
        categoria = "MEDICAMENTO" if concentracao else "HIGIENE"
    produto = texto
    for parte in [marca, conc.group(0) if conc else None, qtd.group(0) if qtd else None]:
        if parte:
            produto = re.sub(re.escape(parte), " ", produto, flags=re.I)
    produto = re.sub(r"\b\d+\s?(ml|g)\b", " ", produto, flags=re.I)
    produto = " ".join(produto.replace("-", " ").split()).title()
    if concentracao:
        concentracao = concentracao.upper() if "ui" in concentracao.lower() else concentracao.lower()
    return {"produto": produto, "marca": marca, "concentracao": concentracao, "forma": forma,
            "quantidade": quantidade, "unidade": unidade, "categoria": categoria}


# ---------------------------------------------------------------- agente

_MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
          "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
_CATS_PERGUNTA = {"suplemento": "SUPLEMENTO", "medicamento": "MEDICAMENTO", "dermocosmetico": "DERMOCOSMETICO",
                  "higiene": "HIGIENE", "infantil": "INFANTIL"}


def _periodo(norm: str) -> tuple[str, str]:
    dias = re.findall(r"(\d{2})/(\d{2})/(\d{4})", norm)
    if len(dias) >= 2:
        (d1, m1, a1), (d2, m2, a2) = dias[:2]
        return f"{a1}-{m1}-{d1}", f"{a2}-{m2}-{d2}"
    if len(dias) == 1:
        d, m, a = dias[0]
        return f"{a}-{m}-{d}", f"{a}-{m}-{d}"
    mes = re.search(r"(" + "|".join(_MESES) + r") de (\d{4})", norm)
    if mes:
        m, a = _MESES[mes.group(1)], mes.group(2)
        return f"{a}-{m:02d}-01", f"{a}-{m:02d}-31"
    return "2026-12-01", "2026-12-31"


def _brl(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def responder_agente(messages: list[dict]) -> dict:
    pergunta = messages[0]["content"]
    norm = _sem_acento(pergunta)
    ultima = messages[-1]["content"]
    if len(messages) > 1 and ultima.startswith("OBSERVACAO:"):
        obs = json.loads(ultima.removeprefix("OBSERVACAO:"))
        dados, ferramenta = obs.get("resultado"), obs.get("ferramenta")
        if obs.get("erro"):
            return {"acao": "resposta", "texto": "Não consegui consultar os dados agora: " + obs["erro"]}
        if ferramenta == "vendas_por_periodo":
            onde = f" na loja {dados['loja']}" if dados.get("loja") else ""
            return {"acao": "resposta", "texto": f"Entre {dados['data_inicio']} e {dados['data_fim']}{onde}, "
                    f"a receita foi {_brl(dados['receita'])}, com {dados['itens']} itens vendidos."}
        if ferramenta == "top_produtos":
            linhas = [f"{i}. {p['produto']} ({p['marca']}): {p['quantidade']} unidades, {_brl(p['receita'])}"
                      for i, p in enumerate(dados["produtos"], 1)]
            return {"acao": "resposta", "texto": "Mais vendidos no período:\n" + "\n".join(linhas)}
        if ferramenta == "aplicar_desconto":
            if dados.get("status") == "ERRO":
                return {"acao": "resposta", "texto": "Não consegui aplicar o desconto: " + dados.get("erro", "")}
            onde = f"na loja {dados['loja_id']}" if dados.get("loja_id") else "em toda a rede"
            pct = f"{dados['percentual']:g}%"
            if dados["status"] == "EXECUTADA":
                return {"acao": "resposta", "texto": f"Desconto de {pct} aplicado em {dados['produto']} {onde}: "
                        f"de {_brl(dados['preco_original'])} por {_brl(dados['preco_promocional'])} "
                        f"(promoção {dados['promocao_id']})."}
            if dados["status"] == "PENDENTE_APROVACAO":
                return {"acao": "resposta", "texto": f"O desconto de {pct} em {dados['produto']} {onde} precisa de "
                        f"aprovação do {dados['aprovador']} ({dados['regra']}). Enviei o pedido "
                        f"{dados['aprovacao_id']}; a promoção só entra depois da aprovação."}
            if dados["status"] == "REJEITADA_POLITICA":
                return {"acao": "resposta", "texto": f"Não posso aplicar esse desconto: {dados['regra']}."}
            return {"acao": "resposta", "texto": "Não consegui aplicar o desconto: " + dados.get("erro", "")}
        if ferramenta == "buscar_produto":
            if not dados["produtos"]:
                return {"acao": "resposta", "texto": "Não encontrei esse produto no catálogo."}
            p = dados["produtos"][0]
            return {"acao": "resposta", "texto": f"{p['produto']} da marca {p['marca']} (SKU {p['sku']}), "
                    f"categoria {p['categoria']}."}
    inicio, fim = _periodo(norm)
    loja = re.search(r"\b(l\d{3})\b", norm)
    if "desconto" in norm:
        pct = re.search(r"(\d+(?:[.,]\d+)?)\s?%", pergunta)
        prod = re.search(r"desconto (?:no|na|nos|nas|em|para o|para a|do|da)\s+(.+?)"
                         r"(?:\s+na loja|\s+em toda|\s+na rede|\s+por\b|\s+para\b"
                         r"|\s+dividid|\s+e depois|[?.!,]|$)", pergunta, re.I)
        args = {"produto": prod.group(1).strip() if prod else "", "percentual": float(pct.group(1).replace(",", "."))
                if pct else 0.0, "motivo": "pedido do gerente pelo assistente"}
        if loja:
            args["loja"] = loja.group(1).upper()
        return {"acao": "ferramenta", "ferramenta": "aplicar_desconto", "argumentos": args}
    if any(k in norm for k in ("mais vendid", "top ", "ranking")):
        n = re.search(r"\b(\d{1,2}) produtos", norm)
        args = {"data_inicio": inicio, "data_fim": fim, "n": int(n.group(1)) if n else 5}
        cat = next((v for k, v in _CATS_PERGUNTA.items() if k in norm), None)
        if cat:
            args["categoria"] = cat
        return {"acao": "ferramenta", "ferramenta": "top_produtos", "argumentos": args}
    if any(k in norm for k in ("receita", "faturamento", "quanto vend", "vendeu")):
        args = {"data_inicio": inicio, "data_fim": fim}
        if loja:
            args["loja"] = loja.group(1).upper()
        return {"acao": "ferramenta", "ferramenta": "vendas_por_periodo", "argumentos": args}
    termo = re.search(r"(?:produto|sobre o|sobre a|categoria d[oa])\s+([\w\sçãõáéíóúâêô]+?)(?:\?|$)", pergunta, re.I)
    if termo:
        alvo = re.sub(r"^(o |a )?produto\s+", "", termo.group(1).strip(), flags=re.I)
        return {"acao": "ferramenta", "ferramenta": "buscar_produto", "argumentos": {"termo": alvo}}
    return {"acao": "resposta", "texto": "Posso ajudar com vendas, produtos e lojas da rede."}


class BaselineLLM:
    provider = "fake"
    model = "baseline-regras-v1"

    def complete(self, system, messages, max_tokens=800, temperature=0.0) -> LLMResponse:
        if "[tarefa:extracao]" in system:
            descricao = messages[-1]["content"].split("Descrição:", 1)[-1].strip().strip('"')
            out = extrair_por_regras(descricao)
        elif "[tarefa:agente]" in system:
            out = responder_agente(messages)
        else:
            out = {"erro": "tarefa desconhecida"}
        text = json.dumps(out, ensure_ascii=False)
        prompt_txt = system + "".join(m["content"] for m in messages)
        return LLMResponse(text, self.model, _tokens(prompt_txt), _tokens(text))
