from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "hello.txt").write_text("sandbox hello", encoding="utf-8")
    return Settings(
        jwt_secret="test-only-secret-that-is-at-least-32-bytes",
        rate_limit_requests=3,
        rate_limit_window_seconds=60,
        sandbox_dir=sandbox,
    )


@pytest.fixture
def client(settings: Settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client
