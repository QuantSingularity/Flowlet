"""The org-scoped platform API: /api/v2."""

import hashlib
import time
import uuid

from flask import Blueprint, g, jsonify, request

from ..errors import DomainError

api_v2 = Blueprint("api_v2", __name__, url_prefix="/api/v2")


@api_v2.before_request
def _start():
    g.request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex
    g.started = time.perf_counter()


@api_v2.after_request
def _finish(resp):
    resp.headers["X-Request-Id"] = g.get("request_id", "")
    try:
        from .observability import record_request

        record_request(resp.status_code)
    except ImportError:
        pass
    return resp


@api_v2.errorhandler(429)
def _rate_limited(exc):
    body = {
        "error": {
            "code": "RATE_LIMITED",
            "message": "Too many requests. Slow down and retry.",
            "request_id": g.get("request_id"),
        }
    }
    return jsonify(body), 429


@api_v2.errorhandler(DomainError)
def _domain_error(exc: DomainError):
    from ...models.database import db

    db.session.rollback()
    body = exc.to_dict()
    body["error"]["request_id"] = g.get("request_id")
    return jsonify(body), exc.status


MONEY_ENDPOINTS = (
    "create_payment",
    "refund_payment",
    "reverse_payment",
    "approve_payment",
    "block_payment",
    "fraud_decide",
)


def credential_key() -> str:
    """Rate-limit bucket: the caller's credential and org, never just the IP."""
    cred = request.headers.get("Authorization", "")
    digest = (
        hashlib.sha256(cred.encode()).hexdigest()[:24]
        if cred
        else request.remote_addr or "anon"
    )
    return f"{digest}:{request.headers.get('X-Flowlet-Org', '-')}"


def _register_with_limits(app) -> None:
    from flask_limiter import ExemptionScope

    limiter = app.extensions.get("flowlet_limiter")
    if limiter is None:
        app.register_blueprint(api_v2)
        return
    # Operators share office IPs: v2 is limited per credential, not by the global per-IP default.
    limiter.exempt(api_v2, flags=ExemptionScope.DEFAULT | ExemptionScope.APPLICATION)
    limiter.limit(
        app.config.get("V2_RATE_LIMIT", "3000 per hour"), key_func=credential_key
    )(api_v2)
    app.register_blueprint(api_v2)
    money = limiter.limit(
        app.config.get("V2_MONEY_RATE_LIMIT", "60 per minute"),
        key_func=credential_key,
        override_defaults=False,
    )
    for name in MONEY_ENDPOINTS:
        endpoint = f"{api_v2.name}.{name}"
        app.view_functions[endpoint] = money(app.view_functions[endpoint])


def register_api(app) -> None:
    from . import ledger, payments, wallets  # noqa: F401  (route modules)

    for name in (
        "tenancy",
        "reconciliation",
        "webhooks",
        "fraud",
        "compliance",
        "workflows",
        "developers",
        "system",
        "insights",
    ):
        try:
            __import__(f"{__name__}.{name}")
        except ModuleNotFoundError as exc:
            if exc.name != f"{__name__}.{name}":
                raise
    _register_with_limits(app)
    # Domain errors raised outside the blueprint (e.g. 404 in nested calls)
    app.register_error_handler(DomainError, _domain_error)
