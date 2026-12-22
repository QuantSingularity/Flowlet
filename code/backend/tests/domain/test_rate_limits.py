import pytest

from app import create_app
from src.models.database import db as _db


@pytest.fixture
def limited_app(monkeypatch):
    from src.config.settings import TestingConfig

    monkeypatch.setattr(TestingConfig, "RATELIMIT_ENABLED", True, raising=False)
    monkeypatch.setattr(
        TestingConfig, "RATELIMIT_STORAGE_URI", "memory://", raising=False
    )
    monkeypatch.setattr(
        TestingConfig, "V2_MONEY_RATE_LIMIT", "2 per minute", raising=False
    )
    monkeypatch.setattr(TestingConfig, "V2_RATE_LIMIT", "5 per minute", raising=False)
    app = create_app("testing")
    with app.app_context():
        _db.create_all()
        yield app
        _db.session.remove()
        _db.drop_all()


def test_money_endpoints_are_limited_per_credential(limited_app):
    c = limited_app.test_client()
    headers = {"Authorization": "Bearer a", "Idempotency-Key": "k"}
    codes = [
        c.post("/api/v2/payments", json={}, headers=headers).status_code
        for _ in range(3)
    ]
    assert codes[:2] != [429, 429] and codes[2] == 429
    body = c.post("/api/v2/payments", json={}, headers=headers).get_json()
    assert body["error"]["code"] == "RATE_LIMITED"
    # Another credential has its own bucket.
    assert (
        c.post(
            "/api/v2/payments", json={}, headers={"Authorization": "Bearer b"}
        ).status_code
        != 429
    )


def test_reads_use_the_v2_bucket_not_the_ip_default(limited_app):
    c = limited_app.test_client()
    codes = [
        c.get(
            "/api/v2/system/health", headers={"Authorization": "Bearer r"}
        ).status_code
        for _ in range(6)
    ]
    assert codes[:5] == [200] * 5 and codes[5] == 429
