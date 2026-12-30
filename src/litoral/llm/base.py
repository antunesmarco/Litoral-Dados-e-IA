"""Contrato comum para qualquer provedor de LLM e o invólucro que mede, limita e registra cada chamada."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import yaml

from litoral.config import ROOT
from litoral.observability.logging import get_logger, span
from litoral.observability.metrics import METRICS

log = get_logger("llm")


@dataclass
class LLMResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: float = 0.0
    cost_usd: float = 0.0


class LLMClient(Protocol):
    provider: str
    model: str

    def complete(self, system: str, messages: list[dict], max_tokens: int = 800,
                 temperature: float = 0.0) -> LLMResponse: ...


class BudgetExceeded(RuntimeError):
    """Guardrail de custo: a execução parou porque o orçamento acabou."""


class TransientLLMError(RuntimeError):
    """Erro que vale tentar de novo (timeout, 429, 5xx)."""


def load_prices(path: Path = ROOT / "config" / "precos_llm.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class TrackedLLM:
    """Envolve um provedor: retries, custo por chamada, orçamento, logs e métricas."""

    def __init__(self, client: LLMClient, budget_usd: float = 1.0, prices: dict | None = None,
                 retries: int = 3, backoff_s: float = 0.5):
        self.client = client
        self.budget_usd = budget_usd
        self.spent_usd = 0.0
        self.retries = retries
        self.backoff_s = backoff_s
        table = (prices or load_prices()).get(client.provider, {})
        self.price = table.get(client.model) or table.get("default") or {"input": 0.0, "output": 0.0}

    @property
    def provider(self) -> str:
        return self.client.provider

    @property
    def model(self) -> str:
        return self.client.model

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.price["input"] + output_tokens * self.price["output"]) / 1_000_000

    def complete(self, system: str, messages: list[dict], *, prompt_name: str, prompt_version: str,
                 max_tokens: int = 800, temperature: float = 0.0) -> LLMResponse:
        if self.spent_usd >= self.budget_usd:
            raise BudgetExceeded(f"orçamento de US$ {self.budget_usd:.2f} esgotado")
        attempt = 0
        with span(log, "llm.call", provider=self.provider, model=self.model,
                  prompt=prompt_name, prompt_version=prompt_version) as s:
            while True:
                attempt += 1
                start = time.perf_counter()
                try:
                    resp = self.client.complete(system, messages, max_tokens=max_tokens, temperature=temperature)
                    break
                except TransientLLMError:
                    if attempt >= self.retries:
                        raise
                    log.log(logging.WARNING, "llm.retry", extra={"fields": {"attempt": attempt}})
                    time.sleep(self.backoff_s * 2 ** (attempt - 1))
            resp.latency_ms = round((time.perf_counter() - start) * 1000, 1)
            resp.cost_usd = self.cost(resp.input_tokens, resp.output_tokens)
            self.spent_usd += resp.cost_usd
            s.update(input_tokens=resp.input_tokens, output_tokens=resp.output_tokens,
                     cost_usd=round(resp.cost_usd, 6), latency_ms=resp.latency_ms, attempts=attempt)
        METRICS.inc("llm.calls")
        METRICS.inc("llm.input_tokens", resp.input_tokens)
        METRICS.inc("llm.output_tokens", resp.output_tokens)
        METRICS.inc("llm.cost_usd", resp.cost_usd)
        return resp
