"""Inbound provider webhooks (unauthenticated, signature-verified) and sandbox simulation."""

import json
import os
import uuid

from flask import current_app, request

from ...models.database import db
from ..errors import Forbidden, NotFound, ValidationFailed
from ..providers.base import ProviderResult
from ..providers.events import process_event, verify_signature
from ..providers.sandbox import SandboxOperation, SandboxProvider
from . import api_v2
from .context import require
from .util import body, required


def _secret(name: str) -> str:
    return current_app.config.get(name) or os.environ.get(name, "")


@api_v2.post("/webhooks/stripe")
def stripe_webhook():
    from ..providers.stripe import parse_event

    payload = request.get_data()
    verify_signature(
        request.headers.get("Stripe-Signature", ""),
        payload,
        _secret("STRIPE_WEBHOOK_SECRET"),
    )
    event = json.loads(payload or b"{}")
    parsed = parse_event(event)
    if parsed is None:
        return {"received": True, "status": "ignored_type"}
    result, payment_hint = parsed
    ev = process_event(
        db.session,
        "stripe",
        event.get("id") or uuid.uuid4().hex,
        event.get("type", ""),
        result,
        payment_hint,
        {"id": event.get("id"), "type": event.get("type")},
    )
    return {"received": True, "status": ev.status}


@api_v2.post("/webhooks/sandbox")
def sandbox_webhook():
    """Sandbox provider notifications, signed with SANDBOX_WEBHOOK_SECRET."""
    payload = request.get_data()
    verify_signature(
        request.headers.get("Flowlet-Signature", ""),
        payload,
        _secret("SANDBOX_WEBHOOK_SECRET"),
    )
    event = json.loads(payload or b"{}")
    data = event.get("data") or {}
    if data.get("status") not in ("succeeded", "failed", "pending"):
        raise ValidationFailed("data.status must be succeeded, failed or pending")
    op = db.session.get(SandboxOperation, data.get("external_ref") or "")
    result = ProviderResult(
        status=data["status"],
        external_ref=data.get("external_ref"),
        amount_minor=op.amount_minor if op else None,
    )
    ev = process_event(
        db.session,
        "sandbox",
        event.get("id") or uuid.uuid4().hex,
        event.get("type", "operation.updated"),
        result,
        op.payment_id if op else None,
        {"id": event.get("id"), "data": data},
    )
    return {"received": True, "status": ev.status}


@api_v2.post("/sandbox/settle")
@require("payments:create")
def sandbox_settle(ctx):
    """Simulate the sandbox provider finishing a pending operation (sandbox only)."""
    if ctx.environment != "sandbox":
        raise Forbidden("Simulation is only available in the sandbox environment")
    data = body()
    required(data, "payment_id", "status")
    if data["status"] not in ("succeeded", "failed"):
        raise ValidationFailed("status must be succeeded or failed")
    from ..payments.service import PaymentService

    payment = PaymentService(db.session).get(ctx, data["payment_id"])
    if not payment.external_ref:
        raise NotFound("This payment has no sandbox operation")
    op = SandboxProvider.settle(db.session, payment.external_ref, data["status"])
    if op is None:
        raise NotFound("Sandbox operation not found")
    db.session.commit()
    ev = process_event(
        db.session,
        "sandbox",
        f"evt_sim_{uuid.uuid4().hex[:16]}",
        "operation.updated",
        op.result(),
        payment.id,
        {"simulated": True},
    )
    return {
        "payment": PaymentService(db.session).get(ctx, payment.id).to_dict(),
        "event": ev.to_dict(),
    }
