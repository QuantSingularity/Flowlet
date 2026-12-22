"""Request parsing helpers for /api/v2 routes."""

from flask import request

from ..errors import ValidationFailed
from ..money import normalize_currency, positive_minor


def body() -> dict:
    data = request.get_json(silent=True)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValidationFailed("Request body must be a JSON object")
    return data


def required(data: dict, *fields):
    missing = [f for f in fields if data.get(f) in (None, "")]
    if missing:
        raise ValidationFailed(f"Missing required field(s): {', '.join(missing)}")


def amount_and_currency(data: dict):
    required(data, "amount", "currency")
    currency = normalize_currency(data["currency"])
    return positive_minor(data["amount"], currency), currency


def paging():
    try:
        limit = min(max(int(request.args.get("limit", 50)), 1), 200)
        offset = max(int(request.args.get("offset", 0)), 0)
    except ValueError:
        raise ValidationFailed("limit and offset must be integers")
    return limit, offset


def signals() -> dict:
    """Device and network signals for fraud screening (sent by the integrator)."""
    data = body()
    sig = data.get("signals") or {}
    if not isinstance(sig, dict):
        raise ValidationFailed("signals must be an object")
    out = {
        k: str(v)[:200]
        for k, v in sig.items()
        if k in ("device_id", "ip", "user_agent", "country")
    }
    out.setdefault(
        "ip", request.headers.get("X-Forwarded-For", request.remote_addr or "")[:64]
    )
    return out
