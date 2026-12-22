"""Fraud Center routes: alerts, case detail, decisions, stats, model releases."""

from flask import request

from ...models.database import db
from ..errors import ValidationFailed
from ..fraud import decisions, governance
from ..fraud.graph import build_case_graph
from ..ledger.models import Wallet
from ..payments.service import PaymentService
from . import api_v2
from .context import require
from .util import body, paging


@api_v2.get("/fraud/alerts")
@require("fraud:read")
def fraud_alerts(ctx):
    limit, offset = paging()
    rows = decisions.list_alerts(
        db.session,
        ctx,
        status=request.args.get("status"),
        band=request.args.get("band"),
        limit=limit,
        offset=offset,
    )
    return {
        "data": [{**d.to_dict(), "payment": p.to_dict()} for d, p in rows],
        "limit": limit,
        "offset": offset,
    }


@api_v2.get("/fraud/cases/<payment_id>")
@require("fraud:read")
def fraud_case(ctx, payment_id):
    svc = PaymentService(db.session)
    p = svc.get(ctx, payment_id)
    d = decisions.decision_for_payment(db.session, ctx, payment_id)
    wallet_id = p.source_wallet_id or p.dest_wallet_id
    w = db.session.get(Wallet, wallet_id) if wallet_id else None
    customer = None
    if w is not None:
        recent = svc.list(ctx, wallet_id=w.id, limit=10)
        customer = {
            "owner_ref": w.owner_ref,
            "wallet": w.to_dict(),
            "wallet_age_days": (
                None if not w.created_at else max(0, (p.created_at - w.created_at).days)
            ),
            "recent_payments": [r.to_dict() for r in recent if r.id != p.id][:8],
        }
    return {
        "payment": p.to_dict(include_events=True),
        "decision": d.to_dict() if d else None,
        "customer": customer,
        "graph": build_case_graph(db.session, ctx, p),
    }


@api_v2.post("/fraud/cases/<payment_id>/decide")
@require("fraud:decide")
def fraud_decide(ctx, payment_id):
    data = body()
    action = data.get("action")
    if not action:
        raise ValidationFailed("action is required")
    d = decisions.decide(
        db.session,
        ctx,
        payment_id,
        action,
        note=data.get("note"),
        label=data.get("label"),
    )
    return d.to_dict()


@api_v2.get("/fraud/stats")
@require("fraud:read")
def fraud_stats(ctx):
    try:
        days = min(max(int(request.args.get("days", 30)), 1), 365)
    except ValueError:
        raise ValidationFailed("days must be an integer")
    out = decisions.stats(db.session, ctx, days)
    out["model"] = _model_status()
    return out


def _model_status() -> dict:
    try:
        from ...services.ml_gateway import get_ml, ml_enabled

        if not ml_enabled():
            return {"mode": "rules_only", "reason": "ML disabled"}
        status = get_ml().fraud.get_model_status()
        return {
            "mode": "model" if status.get("model_ready") else "rules_only",
            "version": status.get("model_version"),
            "training_source": status.get("training_source"),
        }
    except Exception as exc:
        return {"mode": "rules_only", "reason": str(exc)[:120]}


@api_v2.get("/fraud/models")
@require("fraud:read")
def fraud_models(ctx):
    return {
        "releases": [r.to_dict() for r in governance.releases(db.session)],
        "active": _model_status(),
    }
