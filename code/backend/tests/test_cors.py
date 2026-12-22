import pytest

from app import create_app, cors_allowlist


class _App:
    def __init__(self, env):
        self.config = {"ENV_NAME": env}


def test_production_requires_explicit_https_origins(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    with pytest.raises(RuntimeError):
        cors_allowlist(_App("production"))
    for bad in ("*", "http://console.example.com", "https://ok.example.com,*"):
        monkeypatch.setenv("CORS_ORIGINS", bad)
        with pytest.raises(RuntimeError):
            cors_allowlist(_App("production"))
    monkeypatch.setenv("CORS_ORIGINS", "https://console.example.com")
    assert cors_allowlist(_App("production")) == ["https://console.example.com"]


def test_only_allowlisted_origins_get_cors_headers(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000")
    c = create_app("testing").test_client()
    ok = c.get("/api/v2/system/health", headers={"Origin": "http://localhost:3000"})
    assert ok.headers.get("Access-Control-Allow-Origin") == "http://localhost:3000"
    bad = c.get("/api/v2/system/health", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in bad.headers
