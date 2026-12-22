import pytest

from src.config.settings import ProductionConfig

STRONG = "x" * 48


@pytest.mark.parametrize(
    "jwt", ["", "dev-jwt-secret-change-in-production", "short", "test-" + "y" * 40]
)
def test_production_rejects_weak_jwt_secret(monkeypatch, jwt):
    monkeypatch.setenv("SECRET_KEY", STRONG)
    monkeypatch.setenv("JWT_SECRET_KEY", jwt)
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        ProductionConfig.validate_config()


def test_production_accepts_strong_secrets(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", STRONG)
    monkeypatch.setenv("JWT_SECRET_KEY", "z" * 48)
    assert ProductionConfig.validate_config() is True
