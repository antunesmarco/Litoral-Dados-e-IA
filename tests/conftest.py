"""Fixture compartilhado: um lakehouse de teste construído uma vez, com dados fictícios e o LLM de linha de base."""
from __future__ import annotations

import os
from datetime import date

import pytest


@pytest.fixture(scope="session")
def lakehouse(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("lakehouse")
    os.environ["LITORAL_DATA_DIR"] = str(tmp)
    os.environ["LITORAL_LOGS_DIR"] = str(tmp / "logs")
    os.environ["LLM_PROVIDER"] = "fake"
    os.environ["LOG_LEVEL"] = "WARNING"
    from litoral.data.generate import gerar
    from litoral.pipeline.orchestrator import run_pipeline

    gerar(tmp / "landing")
    report = run_pipeline(date(2026, 12, 29))
    assert report["status"] == "sucesso", report["erro"]
    return {"dir": tmp, "report": report}


@pytest.fixture
def con(lakehouse):
    from litoral.config import get_settings
    from litoral.pipeline.db import connect

    c = connect(get_settings().warehouse_path)
    yield c
    c.close()


@pytest.fixture
def agent(con):
    from litoral.agent.agent import Agent
    from litoral.llm.base import TrackedLLM
    from litoral.llm.baseline import BaselineLLM

    return Agent(con, TrackedLLM(BaselineLLM(), budget_usd=1.0))
