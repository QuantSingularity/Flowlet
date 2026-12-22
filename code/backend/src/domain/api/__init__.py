"""The org-scoped platform API: /api/v2."""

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


@api_v2.errorhandler(DomainError)
def _domain_error(exc: DomainError):
    from ...models.database import db

    db.session.rollback()
    body = exc.to_dict()
    body["error"]["request_id"] = g.get("request_id")
    return jsonify(body), exc.status


def register_api(app) -> None:
    from . import ledger, payments, wallets  # noqa: F401  (route modules)

    for name in ("tenancy", "reconciliation", "webhooks", "fraud", "compliance",
                 "workflows", "developers", "system", "insights"):
        try:
            __import__(f"{__name__}.{name}")
        except ModuleNotFoundError as exc:
            if exc.name != f"{__name__}.{name}":
                raise
    app.register_blueprint(api_v2)
    # Domain errors raised outside the blueprint (e.g. 404 in nested calls)
    app.register_error_handler(DomainError, _domain_error)
