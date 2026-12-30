"""Notificações: alertas de operação e pedidos de aprovação humana.

Canais, em ordem: log estruturado (sempre), caixa de saída em arquivo (data/notificacoes, sempre),
push no celular pelo ntfy.sh (se NTFY_TOPIC estiver definido) e webhook genérico, como Teams ou
Slack (se NOTIFY_WEBHOOK_URL estiver definido). Uma falha de envio nunca derruba a execução.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from litoral.config import get_settings
from litoral.observability.logging import get_logger, log_event

log = get_logger("notify")


def _post(url: str, data: bytes, headers: dict[str, str]) -> None:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=5):  # URL vem da configuração do ambiente  # nosec B310
        pass


def notify(titulo: str, mensagem: str, tipo: str = "alerta", dados: dict | None = None,
           outbox: Path | None = None) -> Path:
    agora = datetime.now(timezone.utc)
    payload = {"tipo": tipo, "titulo": titulo, "mensagem": mensagem, "dados": dados or {},
               "criado_em": agora.isoformat()}
    log_event(log, f"notificacao.{tipo}", 30 if tipo == "alerta" else 20, titulo=titulo, mensagem=mensagem)
    box = outbox or (get_settings().data_dir / "notificacoes")
    box.mkdir(parents=True, exist_ok=True)
    path = box / f"{agora.strftime('%Y%m%dT%H%M%S%f')}_{tipo}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        if topic := os.getenv("NTFY_TOPIC"):
            _post(f"https://ntfy.sh/{topic}", mensagem.encode(),
                  {"Title": titulo.encode("ascii", "ignore").decode(), "Tags": "warning" if tipo == "alerta" else "bell"})
        if url := os.getenv("NOTIFY_WEBHOOK_URL"):
            _post(url, json.dumps({"text": f"*{titulo}*\n{mensagem}"}).encode(), {"Content-Type": "application/json"})
    except Exception as exc:  # noqa: BLE001 - notificação é melhor esforço
        log_event(log, "notificacao.falha_envio", 30, erro=str(exc))
    return path
