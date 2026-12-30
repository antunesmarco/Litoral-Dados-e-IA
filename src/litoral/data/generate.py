"""Gera os arquivos de origem fictícios (zona de pouso) de forma determinística (seed fixa).

Simula três sistemas de origem: cadastro de lojas (CSV), cadastro de produtos vindo de fornecedores
com descrição em texto livre (JSONL) e um arquivo de vendas por dia do PDV (CSV). Os problemas
reais aparecem de propósito: duplicidade, quantidade negativa, SKU inexistente, preço vazio.
"""
from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from litoral.config import get_settings
from litoral.data.catalogo_referencia import PRODUTOS

SEED = 42
INICIO = date(2026, 12, 1)
FIM = date(2026, 12, 29)

LOJAS = [
    ("L001", "Litoral Centro", "Joinville", "SC", "Norte"),
    ("L002", "Litoral Praia", "Balneário Camboriú", "SC", "Norte"),
    ("L003", "Litoral Shopping", "Florianópolis", "SC", "Centro"),
    ("L004", "Litoral Trindade", "Florianópolis", "SC", "Centro"),
    ("L005", "Litoral Itajaí", "Itajaí", "SC", "Norte"),
    ("L006", "Litoral Criciúma", "Criciúma", "SC", "Sul"),
    ("L007", "Litoral Tubarão", "Tubarão", "SC", "Sul"),
    ("L008", "Litoral Curitiba", "Curitiba", "PR", "Paraná"),
]

_FORMA_ABREV = {"comprimido": "comp", "cápsula": "caps", "comprimido efervescente": "comp eferv"}


def descricao_fornecedor(i: int, p: tuple) -> str:
    """Três jeitos diferentes de os fornecedores escreverem o mesmo produto."""
    produto, marca, conc, forma, qtd, unidade, _ = p
    conc_txt = f" {conc}" if conc else ""
    if unidade == "un" and forma not in ("unidade",):
        emb = f"{qtd} {forma}s" if not forma.endswith("s") else f"{qtd} {forma}"
    elif unidade == "un":
        emb = f"{qtd} unidades"
    else:
        emb = f"{qtd}{unidade}"
    modelo = i % 3
    if modelo == 0:
        return f"{produto.upper()}{conc_txt.upper()} {emb.upper()} - {marca.upper()}"
    if modelo == 1:
        abrev = _FORMA_ABREV.get(forma)
        emb2 = f"c/{qtd} {abrev}" if abrev and unidade == "un" else emb
        return f"{marca} {produto}{conc_txt} {emb2}"
    return f"{produto}{conc_txt} {marca} - {emb}"


def gerar(destino: Path | None = None) -> Path:
    rnd = random.Random(SEED)  # dados fictícios, sem uso criptográfico  # nosec B311
    landing = destino or get_settings().landing_dir
    (landing / "vendas").mkdir(parents=True, exist_ok=True)

    with open(landing / "lojas.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["loja_id", "nome", "cidade", "uf", "regiao", "gerente_email"])
        for loja in LOJAS:
            w.writerow([*loja, f"gerente.{loja[0].lower()}@litoral.example"])

    precos = {}
    with open(landing / "produtos.jsonl", "w", encoding="utf-8") as f:
        for i, p in enumerate(PRODUTOS):
            sku = f"SKU{1000 + i}"
            preco = round(rnd.uniform(8, 160), 2)
            precos[sku] = preco
            row = {"sku": sku, "descricao": "  " + descricao_fornecedor(i, p) + " ", "preco": preco,
                   "fornecedor": f"FORN{(i % 4) + 1:02d}"}
            if i == 5:  # preço vazio vindo do fornecedor
                row["preco"] = None
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            if i == 2:  # mesmo SKU reenviado (duplicidade de cadastro)
                f.write(json.dumps({**row, "descricao": row["descricao"].strip()}, ensure_ascii=False) + "\n")

    skus = list(precos)
    venda_seq = 1
    dia = INICIO
    while dia <= FIM:
        linhas = []
        n = rnd.randint(45, 75)
        for _ in range(n):
            sku = rnd.choice(skus)
            hora = datetime(dia.year, dia.month, dia.day, rnd.randint(8, 21), rnd.randint(0, 59))
            cpf = f"{rnd.randint(100, 999)}.{rnd.randint(100, 999)}.{rnd.randint(100, 999)}-{rnd.randint(10, 99)}"
            linhas.append([f"V{venda_seq:06d}", hora.isoformat(), rnd.choice(LOJAS)[0], sku,
                           rnd.choice([1, 1, 1, 2, 2, 3]), precos[sku] or 19.9, cpf])
            venda_seq += 1
        # problemas de qualidade, poucos por dia
        if dia.day % 4 == 0:
            linhas.append(linhas[0][:])                                  # duplicidade
        if dia.day % 5 == 0:
            linhas.append([f"V{venda_seq:06d}", hora.isoformat(), "L001", "SKU9999", 1, 10.0, cpf])  # SKU inexistente
            venda_seq += 1
        if dia.day % 6 == 0:
            linhas.append([f"V{venda_seq:06d}", hora.isoformat(), "L002", skus[0], -2, 10.0, cpf])  # quantidade negativa
            venda_seq += 1
        with open(landing / "vendas" / f"vendas_{dia.isoformat()}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["venda_id", "data_hora", "loja_id", "sku", "quantidade", "valor_unitario", "cpf_cliente"])
            w.writerows(linhas)
        dia += timedelta(days=1)
    return landing


if __name__ == "__main__":
    print(f"Arquivos gerados em {gerar()}")
