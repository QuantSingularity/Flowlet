"""System status and the machine-readable API description."""

import inspect
import re

from flask import current_app
from sqlalchemy import func, select, text

from ...models.database import db
from .. import jobs
from ..developers.usage import latency_summary
from . import api_v2
from .context import require


@api_v2.get("/system/health")
def system_health():
    """Liveness and database reachability. Public; reveals no tenant data."""
    try:
        db.session.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        db.session.rollback()
        database = "unavailable"
    return {"status": "ok" if database == "ok" else "degraded", "database": database}, (
        200 if database == "ok" else 503
    )


@api_v2.get("/system/status")
@require("audit:read")
def system_status(ctx):
    """Operational detail for the org: job queue, webhook delivery health, ledger check, API latency."""
    from ..developers.webhooks import WebhookDelivery
    from ..ledger.service import LedgerService

    deliveries = dict(
        db.session.execute(
            select(WebhookDelivery.status, func.count(WebhookDelivery.id))
            .where(
                WebhookDelivery.organization_id == ctx.org_id,
                WebhookDelivery.environment == ctx.environment,
            )
            .group_by(WebhookDelivery.status)
        ).all()
    )
    issues = LedgerService(db.session).verify(ctx)
    ledger = {"ok": not issues, "issues": issues[:20]}
    from .fraud import _model_status

    providers = {}
    from ..payments.service import default_providers

    for name, p in default_providers().items():
        providers[name] = {
            "available": bool(getattr(p, "available", True)),
            "simulated": name == "sandbox",
        }
    return {
        "jobs": jobs.stats(db.session, ctx.org_id),
        "webhook_deliveries": {
            s: deliveries.get(s, 0) for s in ("pending", "succeeded", "failed", "dead")
        },
        "ledger": ledger,
        "fraud_model": _model_status(),
        "providers": providers,
        "api": latency_summary(),
        "screening_provider": {"name": "simulated", "simulated": True},
    }


_PARAM = re.compile(r"<(?:[^:>]+:)?([^>]+)>")


@api_v2.get("/openapi.json")
def openapi():
    """OpenAPI 3.1 description generated from the registered /api/v2 routes."""
    paths = {}
    for rule in current_app.url_map.iter_rules():
        if not rule.rule.startswith("/api/v2") or rule.endpoint == "api_v2.openapi":
            continue
        view = current_app.view_functions[rule.endpoint]
        path = _PARAM.sub(r"{\1}", rule.rule[len("/api/v2") :])
        doc = inspect.getdoc(view) or ""
        perm = getattr(view, "required_permission", None)
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            op = {
                "operationId": rule.endpoint.split(".", 1)[1]
                + ("" if method == "GET" else f"_{method.lower()}"),
                "summary": (
                    doc.splitlines()[0]
                    if doc
                    else rule.endpoint.split(".", 1)[1].replace("_", " ")
                ),
                "parameters": [
                    {
                        "name": p,
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                    for p in _PARAM.findall(rule.rule)
                ],
                "responses": {
                    "default": {
                        "description": "JSON response; errors use {error: {code, message}}"
                    }
                },
            }
            if perm:
                op["x-flowlet-permission"] = perm
                op["security"] = [{"bearer": []}]
            if (
                method == "POST"
                and path.startswith("/payments")
                and path.count("/") <= 3
            ):
                op["parameters"].append(
                    {
                        "name": "Idempotency-Key",
                        "in": "header",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                )
            paths.setdefault(path, {})[method.lower()] = op
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Flowlet API",
            "version": "2.0.0",
            "description": "Org-scoped embedded-finance API. Money is a decimal string plus an ISO-4217 "
            "currency. Use X-Flowlet-Environment: sandbox|live with user tokens; API keys "
            "are bound to one environment.",
        },
        "servers": [{"url": "/api/v2"}],
        "components": {
            "securitySchemes": {
                "bearer": {
                    "type": "http",
                    "scheme": "bearer",
                    "description": "User JWT or fl_test_/fl_live_ API key",
                }
            }
        },
        "paths": dict(sorted(paths.items())),
    }
