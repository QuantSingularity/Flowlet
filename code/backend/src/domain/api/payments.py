"""Payment routes. Every money-moving POST is idempotent."""

from flask import current_app, g, request

from ...models.database import db
from ..errors import ValidationFailed
from ..money import positive_minor
from ..payments.service import PaymentService
from . import api_v2
from .context import require
from .idempotency import idempotent
from .util import amount_and_currency, body, paging, required, signals


def service() -> PaymentService:
    factory = current_app.config.get("PAYMENT_SERVICE_FACTORY")
    return factory(db.session) if factory else PaymentService(db.session)


def _audit(ctx, action, payment, summary=None):
    try:
        from ..audit import record
    except ImportError:
        return
    record(
        db.session,
        ctx,
        action,
        "payment",
        payment.id,
        summary
        or {
            "amount": payment.to_dict()["amount"],
            "currency": payment.currency,
            "status": payment.status,
        },
    )
    db.session.commit()


@api_v2.get("/payments")
@require("payments:read")
def list_payments(ctx):
    limit, offset = paging()
    rows = service().list(
        ctx,
        status=request.args.get("status"),
        type_=request.args.get("type"),
        wallet_id=request.args.get("wallet_id"),
        limit=limit,
        offset=offset,
    )
    return {"data": [p.to_dict() for p in rows], "limit": limit, "offset": offset}


@api_v2.post("/payments")
@require("payments:create")
@idempotent
def create_payment(ctx):
    data = body()
    required(data, "type")
    amount, currency = amount_and_currency(data)
    svc = service()
    common = dict(
        description=data.get("description"),
        metadata=data.get("metadata") or {},
        signals=signals(),
        idempotency_key=g.get("idempotency_key"),
    )
    kind = data["type"]
    if kind == "transfer":
        required(data, "source_wallet_id", "dest_wallet_id")
        p = svc.transfer(
            ctx,
            data["source_wallet_id"],
            data["dest_wallet_id"],
            amount,
            currency,
            **common
        )
    elif kind == "deposit":
        required(data, "wallet_id")
        p = svc.deposit(
            ctx,
            data["wallet_id"],
            amount,
            currency,
            provider=data.get("provider", "sandbox"),
            **common
        )
    elif kind == "withdrawal":
        required(data, "wallet_id")
        p = svc.withdraw(
            ctx,
            data["wallet_id"],
            amount,
            currency,
            provider=data.get("provider", "sandbox"),
            **common
        )
    else:
        raise ValidationFailed("type must be one of deposit, withdrawal, transfer")
    _audit(ctx, "payment.created", p)
    return p.to_dict(), 201


@api_v2.get("/payments/<payment_id>")
@require("payments:read")
def get_payment(ctx, payment_id):
    return service().get(ctx, payment_id).to_dict(include_events=True)


@api_v2.get("/payments/<payment_id>/trace")
@require("payments:read")
def trace_payment(ctx, payment_id):
    trace = service().trace(ctx, payment_id)
    try:
        from ..fraud.decisions import decision_for_payment

        d = decision_for_payment(db.session, ctx, payment_id)
        trace["fraud_decision"] = d.to_dict() if d else None
    except ImportError:
        trace["fraud_decision"] = None
    try:
        from ..providers.events import events_for_payment

        trace["provider_events"] = [
            e.to_dict() for e in events_for_payment(db.session, ctx, payment_id)
        ]
    except ImportError:
        trace["provider_events"] = []
    try:
        from ..reconciliation.service import items_for_payment

        trace["reconciliation"] = [
            i.to_dict() for i in items_for_payment(db.session, ctx, payment_id)
        ]
    except ImportError:
        trace["reconciliation"] = []
    return trace


@api_v2.post("/payments/<payment_id>/refund")
@require("payments:refund")
@idempotent
def refund_payment(ctx, payment_id):
    data = body()
    svc = service()
    original = svc.get(ctx, payment_id)
    amount = (
        positive_minor(data["amount"], original.currency)
        if data.get("amount") not in (None, "")
        else None
    )
    r = svc.refund(
        ctx,
        payment_id,
        amount,
        reason=data.get("reason"),
        idempotency_key=g.get("idempotency_key"),
    )
    _audit(
        ctx,
        "payment.refunded",
        original,
        {"refund_id": r.id, "amount": r.to_dict()["amount"]},
    )
    return r.to_dict(), 201


@api_v2.post("/payments/<payment_id>/reverse")
@require("ledger:reverse")
@idempotent
def reverse_payment(ctx, payment_id):
    data = body()
    p = service().reverse(ctx, payment_id, (data.get("reason") or "").strip())
    _audit(ctx, "payment.reversed", p, {"reason": data.get("reason")})
    return p.to_dict()


@api_v2.post("/payments/<payment_id>/approve")
@require("fraud:decide")
@idempotent
def approve_payment(ctx, payment_id):
    p = service().decide_review(ctx, payment_id, "approve", body().get("reason"))
    _audit(ctx, "payment.review_approved", p)
    return p.to_dict()


@api_v2.post("/payments/<payment_id>/block")
@require("fraud:decide")
@idempotent
def block_payment(ctx, payment_id):
    p = service().decide_review(ctx, payment_id, "block", body().get("reason"))
    _audit(ctx, "payment.review_blocked", p)
    return p.to_dict()
