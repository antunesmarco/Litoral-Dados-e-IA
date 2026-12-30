"""Métricas da execução: volumetria, custo e tokens de LLM, tempo por etapa.

O relatório vai para a tabela ops.pipeline_runs e para logs/run_<id>.json, que alimentam o painel
de operação (Grafana, Power BI ou o dashboard do Azure DevOps).
"""
from __future__ import annotations

import json
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Metrics:
    counters: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    timings_ms: dict[str, float] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def inc(self, name: str, value: float = 1.0) -> None:
        with self._lock:
            self.counters[name] += value

    def timing(self, name: str, ms: float) -> None:
        self.timings_ms[name] = round(ms, 1)

    def snapshot(self) -> dict[str, Any]:
        return {"counters": dict(self.counters), "timings_ms": dict(self.timings_ms)}

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.snapshot(), indent=2, ensure_ascii=False), encoding="utf-8")


METRICS = Metrics()
