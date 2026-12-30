"""Gera o catálogo de dados (docs/03-operacao/catalogo.md) a partir dos contratos e da linhagem.

Uso: python -m litoral.governance.catalog
"""
from __future__ import annotations

from litoral.config import ROOT, get_settings
from litoral.pipeline.contracts import load_contracts


def render() -> str:
    linhas = ["# Catálogo de dados", "", "Gerado a partir de contracts/*.yaml. Não edite à mão.", ""]
    for table, spec in load_contracts().items():
        linhas += [f"## {table}", "", spec["description"], "", f"Dono: {spec['owner']}", "",
                   "| Coluna | Tipo | Obrigatória | Única | Dado pessoal | Regras |", "|---|---|---|---|---|---|"]
        for col, s in spec["columns"].items():
            regras = []
            if "accepted_values" in s:
                regras.append("valores: " + ", ".join(s["accepted_values"]))
            if "min" in s:
                regras.append(f"mínimo {s['min']}")
            if "references" in s:
                regras.append(f"chave para {s['references']}")
            linhas.append(f"| {col} | {s['type']} | {'sim' if s.get('nullable') is False else 'não'} | "
                          f"{'sim' if s.get('unique') else 'não'} | {s.get('pii') or 'não'} | {'; '.join(regras)} |")
        if v := spec.get("volume"):
            linhas += ["", f"Volumetria esperada: de {v['min_rows']} a {v['max_rows']} linhas."]
        if f := spec.get("freshness"):
            linhas += ["", f"Atraso máximo: {f['max_delay_days']} dia(s) em {f['column']}."]
        linhas.append("")
    mmd = get_settings().data_dir / "lineage.mmd"
    if mmd.exists():
        linhas += ["## Linhagem (última execução)", "", "```mermaid", mmd.read_text(encoding="utf-8").strip(),
                   "```", ""]
    return "\n".join(linhas)


if __name__ == "__main__":
    out = ROOT / "docs" / "03-operacao" / "catalogo.md"
    out.write_text(render(), encoding="utf-8")
    print(f"Catálogo gerado em {out}")
