import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ENV_KEYS = [
    "CONFIDENCE_THRESHOLD", "DRY_RUN", "ENABLE_LINKEDIN_PUBLISHING", "PUBLISH_MODE",
    "SLACK_WEBHOOK_URL", "LLM_PROVIDER", "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL",
    "LINKEDIN_ACCESS_TOKEN", "LINKEDIN_AUTHOR_URN", "LINKEDIN_API_VERSION",
]


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    """Every test gets a clean environment and its own throw-away database/outbox."""
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LOG_DB_PATH", str(tmp_path / "log.db"))
    monkeypatch.setenv("SLACK_OUTBOX_PATH", str(tmp_path / "outbox.jsonl"))
    yield tmp_path


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app)


@pytest.fixture
def payload():
    return {
        "brand_name": "FinEdge Mumbai",
        "industry": "Fintech",
        "brand_voice": "Professional, clear, optimistic and jargon-light",
        "target_audience": "CFOs and finance leaders at Indian SMEs",
        "topic": "Secure digital payments for SMEs",
        "context": ("Digital payments are becoming central to how SMEs get paid. "
                    "Strong authentication and clear audit trails help finance teams reduce operational risk. "
                    "Teams benefit from reviewing their payment workflows regularly."),
        "objective": "Educate the audience and start a discussion",
        "content_constraints": ["avoid: guaranteed returns"],
        "dry_run": True,
    }
