"""Configuração por variáveis de ambiente (12-factor). Segredos nunca ficam no código."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    """Lê um .env simples sem depender de biblioteca externa. Variáveis já definidas têm prioridade."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("LITORAL_DATA_DIR", ROOT / "data")))
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "fake"))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", ""))
    llm_budget_usd: float = field(default_factory=lambda: float(os.getenv("LLM_BUDGET_USD", "1.0")))
    pii_salt: str = field(default_factory=lambda: os.getenv("PII_SALT", "demo-salt"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    @property
    def landing_dir(self) -> Path:
        return self.data_dir / "landing"

    @property
    def warehouse_path(self) -> Path:
        return self.data_dir / "lakehouse.duckdb"

    @property
    def logs_dir(self) -> Path:
        return Path(os.getenv("LITORAL_LOGS_DIR", ROOT / "logs"))


def get_settings() -> Settings:
    return Settings()
