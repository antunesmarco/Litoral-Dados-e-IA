"""Roteiro da demonstração de human in the loop (make demo-hitl).

1. Um desconto pequeno em produto de higiene: o assistente aplica sozinho.
2. Um desconto acima da alçada: vira pedido de aprovação e você recebe a notificação.
3. Um desconto em medicamento: regra de produto regulado, também vai para aprovação.
4. Um desconto acima do máximo: a política recusa, nem pede aprovação.
Depois, aprove ou recuse os pedidos na tela web ou pela linha de comando e rode
`python -m litoral.agent.aprovacoes listar` para ver a promoção efetivada.
"""
from __future__ import annotations

from litoral.agent.agent import build_agent
from litoral.config import get_settings
from litoral.observability.logging import configure_logging

PEDIDOS = [
    "Aplique 5% de desconto no Shampoo Anticaspa na loja L001",
    "Aplique 20% de desconto no Protetor Solar na loja L002",
    "Aplique 8% de desconto na Dipirona na loja L003",
    "Aplique 40% de desconto no Creme Dental",
]


def main() -> None:
    s = get_settings()
    configure_logging("WARNING", s.logs_dir / "agent.jsonl")
    agent = build_agent()
    for i, pedido in enumerate(PEDIDOS, 1):
        r = agent.ask(pedido)
        status = r.acoes[0]["status"] if r.acoes else r.bloqueio
        print(f"\n[{i}] Gerente: {pedido}\n    Assistente: {r.resposta}\n    Decisão da política: {status}")
    print("\nNotificações em", s.data_dir / "notificacoes")
    print("Aprove ou recuse em http://localhost:8765 (make aprovacoes) ou com:")
    print("  python -m litoral.agent.aprovacoes listar")
    print('  python -m litoral.agent.aprovacoes aprovar <APR-...> --por "Seu nome"')
    agent.con.close()


if __name__ == "__main__":
    main()
