"""Fila de aprovação humana: linha de comando e tela web.

  python -m litoral.agent.aprovacoes listar
  python -m litoral.agent.aprovacoes aprovar APR-XXXXXX --por "Antunes" --comentario "ok, campanha de verão"
  python -m litoral.agent.aprovacoes recusar APR-XXXXXX --por "Antunes" --comentario "margem baixa"
  python -m litoral.agent.aprovacoes web        # abre http://localhost:8765
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from litoral.agent import actions
from litoral.config import get_settings
from litoral.observability.logging import configure_logging
from litoral.pipeline.db import connect


def _con():
    return connect(get_settings().warehouse_path)


_PAGE = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta http-equiv="refresh" content="10">
<title>Aprovações · Rede Farmácias Litoral</title><style>
body{{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1f2933}}
h1{{font-size:1.4rem}} table{{width:100%;border-collapse:collapse;margin:1rem 0}}
td,th{{border-bottom:1px solid #e4e7eb;padding:.5rem;text-align:left;font-size:.9rem;vertical-align:top}}
.PENDENTE{{color:#b45309;font-weight:600}} .APROVADA{{color:#047857}} .RECUSADA{{color:#b91c1c}}
button{{padding:.35rem .8rem;margin-right:.3rem;border-radius:6px;border:1px solid #9aa5b1;cursor:pointer}}
.ok{{background:#047857;color:#fff;border-color:#047857}} input{{padding:.3rem;width:9rem}}
.msg{{background:#ecfdf5;padding:.6rem;border-radius:6px}}</style></head><body>
<h1>Pedidos de aprovação do assistente</h1>{msg}
<p>A página se atualiza a cada 10 segundos. Cada decisão fica registrada em ops.auditoria_acoes.</p>
<table><tr><th>Pedido</th><th>Ação</th><th>Regra</th><th>Aprovador</th><th>Status</th><th>Decisão</th></tr>{linhas}</table>
</body></html>"""


def _linha(a: dict) -> str:
    p = json.loads(a["parametros"])
    onde = f"loja {p['loja_id']}" if p.get("loja_id") else "rede toda"
    acao = f"{p['percentual']:g}% de desconto em {html.escape(p['produto'])} ({onde})"
    if a["status"] == "PENDENTE":
        dec = (f"<form method='post' action='/decidir'><input type='hidden' name='id' value='{a['aprovacao_id']}'>"
               "<input name='por' placeholder='seu nome' required> <input name='comentario' placeholder='comentário'>"
               "<br><button class='ok' name='decisao' value='aprovar'>Aprovar</button>"
               "<button name='decisao' value='recusar'>Recusar</button></form>")
    else:
        dec = html.escape(f"{a['decidido_por'] or ''} {a['comentario'] or ''}")
    return (f"<tr><td>{a['aprovacao_id']}</td><td>{acao}</td><td>{html.escape(a['regra'])}</td>"
            f"<td>{html.escape(a['aprovador_necessario'])}</td><td class='{a['status']}'>{a['status']}</td><td>{dec}</td></tr>")


class Handler(BaseHTTPRequestHandler):
    def _render(self, msg: str = "") -> None:
        con = _con()
        try:
            corpo = _PAGE.format(msg=msg, linhas="".join(_linha(a) for a in actions.listar(con)))
        finally:
            con.close()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(corpo.encode())

    def do_GET(self):  # noqa: N802
        self._render()

    def do_POST(self):  # noqa: N802
        form = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
        get = lambda k: form.get(k, [""])[0]  # noqa: E731
        con = _con()
        try:
            r = actions.decidir(con, get("id"), get("decisao") == "aprovar", get("por"), get("comentario"))
            extra = f" Promoção {r['promocao_id']} criada: novo preço R$ {r['preco_promocional']:.2f}." \
                if r["status"] == "APROVADA" else ""
            msg = f"<p class='msg'>Pedido {r['aprovacao_id']} {r['status'].lower()}.{extra}</p>"
        except actions.AprovacaoInvalida as exc:
            msg = f"<p class='msg'>{html.escape(str(exc))}</p>"
        finally:
            con.close()
        self._render(msg)

    def log_message(self, *args):  # silencia o log padrão do http.server
        pass


def main(argv: list[str] | None = None) -> int:
    configure_logging(get_settings().log_level, get_settings().logs_dir / "aprovacoes.jsonl")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("listar")
    for nome in ("aprovar", "recusar"):
        sp = sub.add_parser(nome)
        sp.add_argument("id")
        sp.add_argument("--por", required=True)
        sp.add_argument("--comentario", default="")
    w = sub.add_parser("web")
    w.add_argument("--porta", type=int, default=int(os.getenv("LITORAL_PORT", "8765")))
    w.add_argument("--host", default=os.getenv("LITORAL_HOST", "127.0.0.1"),
                   help="127.0.0.1 na máquina; 0.0.0.0 dentro do contêiner, para a porta publicada funcionar")
    a = p.parse_args(argv)
    if a.cmd == "web":
        print(f"Tela de aprovações em http://localhost:{a.porta} (Ctrl+C para sair)")
        HTTPServer((a.host, a.porta), Handler).serve_forever()
        return 0
    con = _con()
    try:
        if a.cmd == "listar":
            for r in actions.listar(con):
                prm = json.loads(r["parametros"])
                print(f"{r['aprovacao_id']}  {r['status']:<9}  {prm['percentual']:g}% em {prm['produto']}"
                      f"  ({r['regra']}; aprovador: {r['aprovador_necessario']})")
            return 0
        r = actions.decidir(con, a.id, a.cmd == "aprovar", a.por, a.comentario)
        print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
        return 0
    except actions.AprovacaoInvalida as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
