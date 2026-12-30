"""Logs estruturados em JSON com trace_id e spans.

Cada linha é um evento JSON (pronto para Azure Monitor, CloudWatch, Datadog ou Grafana Loki).
O `span` mede duração e status de cada etapa, no mesmo espírito do OpenTelemetry:
trace_id liga todos os eventos de uma execução, span_id e parent_id formam a árvore.
"""
from __future__ import annotations

import contextvars
import json
import logging
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

_trace_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace_id", default=None)
_span_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("span_id", default=None)

_SENSITIVE_KEYS = {"api_key", "password", "senha", "token", "cpf", "cpf_cliente", "gerente_email"}


def new_trace() -> str:
    trace = uuid.uuid4().hex
    _trace_id.set(trace)
    _span_id.set(None)
    return trace


def current_trace_id() -> str:
    return _trace_id.get() or new_trace()


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: ("***" if k.lower() in _SENSITIVE_KEYS else _redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "trace_id": _trace_id.get(),
            "span_id": _span_id.get(),
        }
        extra = getattr(record, "fields", None)
        if extra:
            payload.update(_redact(extra))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


_configured = False


def configure_logging(level: str = "INFO", log_file: Path | None = None) -> None:
    global _configured
    root = logging.getLogger("litoral")
    root.setLevel(level)
    root.handlers.clear()
    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(JsonFormatter())
    root.addHandler(stream)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(JsonFormatter())
        root.addHandler(fh)
    root.propagate = False
    _configured = True


def get_logger(name: str) -> logging.Logger:
    if not _configured:
        configure_logging()
    return logging.getLogger(f"litoral.{name}")


def log_event(logger: logging.Logger, event: str, level: int = logging.INFO, **fields: Any) -> None:
    logger.log(level, event, extra={"fields": fields})


@contextmanager
def span(logger: logging.Logger, name: str, **attrs: Any) -> Iterator[dict[str, Any]]:
    """Mede uma etapa. O dicionário devolvido aceita atributos extras (ex.: linhas, custo)."""
    current_trace_id()
    parent = _span_id.get()
    sid = uuid.uuid4().hex[:16]
    token = _span_id.set(sid)
    result: dict[str, Any] = {}
    start = time.perf_counter()
    log_event(logger, f"{name}.start", span=name, parent_id=parent, **attrs)
    try:
        yield result
    except Exception as exc:
        log_event(logger, f"{name}.error", logging.ERROR, span=name, parent_id=parent,
                  duration_ms=round((time.perf_counter() - start) * 1000, 1),
                  status="error", error=type(exc).__name__, message=str(exc), **attrs, **result)
        raise
    else:
        log_event(logger, f"{name}.end", span=name, parent_id=parent,
                  duration_ms=round((time.perf_counter() - start) * 1000, 1), status="ok", **attrs, **result)
    finally:
        _span_id.reset(token)
