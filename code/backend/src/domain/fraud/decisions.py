"""Persist screening decisions and run the analyst case workflow."""

import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select

from ..errors import Conflict, NotFound, ValidationFailed
from .models import FraudDecision
from .signals import record_sighting

LABELS = ("confirmed_fraud", "false_positive", "legitimate")
ACTIONS = ("approve", "block", "escalate", "request_info", "label")


def record_screening(session, ctx, payment, screening, signals) -> FraudDecision:
    """PaymentService screening hook: one decision row per payment."""
    status = "open" if screening.band == "review" else "closed"
    outcome = {"allow": "auto_allowed", "block": "auto_blocked"}.get(screening.band)
    d = FraudDecision(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        payment_id=payment.id,
        score=screening.score,
        band=screening.band,
        model_version=screening.model_version,
        mode=screening.mode,
        features=screening.features,
        rules=[r.to_dict() for r in screening.rules],
        explanation=screening.explanation,
        latency_ms=round(screening.latency_ms, 3),
        status=status,
        outcome=outcome,
    )
    session.add(d)
    record_sighting(session, ctx, payment, signals or {})
    return d


def decision_for_payment(session, ctx, payment_id: str) -> Optional[FraudDecision]:
    return session.execute(
        select(FraudDecision).where(
            FraudDecision.organization_id == ctx.org_id,
            FraudDecision.environment == ctx.environment,
            FraudDecision.payment_id == payment_id,
        )
    ).scalar_one_or_none()


def list_alerts(
    session,
    ctx,
    status: Optional[str] = None,
    band: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
):
    from ..payments.models import Payment

    stmt = (
        select(FraudDecision, Payment)
        .join(Payment, Payment.id == FraudDecision.payment_id)
        .where(
            FraudDecision.organization_id == ctx.org_id,
            FraudDecision.environment == ctx.environment,
            FraudDecision.band != "allow",
        )
    )
    if status:
        stmt = stmt.where(FraudDecision.status == status)
    if band:
        stmt = stmt.where(FraudDecision.band == band)
    stmt = stmt.order_by(FraudDecision.created_at.desc()).limit(limit).offset(offset)
    return session.execute(stmt).all()


def decide(
    session,
    ctx,
    payment_id: str,
    action: str,
    note: Optional[str] = None,
    label: Optional[str] = None,
    payment_service=None,
) -> FraudDecision:
    from .. import audit
    from ..payments.service import PaymentService

    if action not in ACTIONS:
        raise ValidationFailed(f"action must be one of {', '.join(ACTIONS)}")
    if label is not None and label not in LABELS:
        raise ValidationFailed(f"label must be one of {', '.join(LABELS)}")
    d = decision_for_payment(session, ctx, payment_id)
    if d is None:
        raise NotFound("No fraud decision for this payment")
    svc = payment_service or PaymentService(session)
    now = datetime.now(timezone.utc)
    if action in ("approve", "block"):
        if d.status not in ("open", "escalated"):
            raise Conflict(
                "This case is already closed; you can still label it",
                code="CASE_CLOSED",
            )
        svc.decide_review(ctx, payment_id, action, note)
        d = decision_for_payment(session, ctx, payment_id)
        d.status, d.outcome = "closed", "approved" if action == "approve" else "blocked"
        d.label = label or (
            "confirmed_fraud" if action == "block" else "false_positive"
        )
        d.decided_by, d.decided_at = ctx.actor, now
    elif action == "escalate":
        if d.status != "open":
            raise Conflict("Only open cases can be escalated", code="CASE_NOT_OPEN")
        d.status = "escalated"
    elif action == "label":
        if label is None:
            raise ValidationFailed("label is required")
        d.label, d.decided_by, d.decided_at = label, ctx.actor, now
    if note:
        d.note = (
            d.note + "\n" if d.note else ""
        ) + f"[{now:%Y-%m-%d %H:%M}] {ctx.actor}: {note}"
    audit.record(
        session,
        ctx,
        f"fraud.case_{action}",
        "payment",
        payment_id,
        {"label": d.label, "note": note, "status": d.status},
    )
    session.commit()
    return d


def _pct(values, q):
    if not values:
        return None
    values = sorted(values)
    idx = min(len(values) - 1, max(0, int(round(q * (len(values) - 1)))))
    return round(values[idx], 2)


def stats(session, ctx, days: int = 30) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = list(
        session.execute(
            select(FraudDecision).where(
                FraudDecision.organization_id == ctx.org_id,
                FraudDecision.environment == ctx.environment,
                FraudDecision.created_at >= since,
            )
        ).scalars()
    )
    bands = Counter(r.band for r in rows)
    labels = Counter(r.label for r in rows if r.label)
    labelled_flags = labels["confirmed_fraud"] + labels["false_positive"]
    resolve_minutes = [
        (r.decided_at - r.created_at).total_seconds() / 60
        for r in rows
        if r.decided_at and r.outcome in ("approved", "blocked")
    ]
    latencies = [r.latency_ms for r in rows if r.latency_ms is not None]
    by_day = {}
    for r in rows:
        day = r.created_at.date().isoformat()
        slot = by_day.setdefault(
            day, {"date": day, "screened": 0, "review": 0, "block": 0}
        )
        slot["screened"] += 1
        if r.band in ("review", "block"):
            slot[r.band] += 1
    reasons = Counter(
        rule["code"] for r in rows if r.band != "allow" for rule in (r.rules or [])
    )
    return {
        "window_days": days,
        "screened": len(rows),
        "by_band": {k: bands.get(k, 0) for k in ("allow", "review", "block")},
        "open_cases": sum(1 for r in rows if r.status in ("open", "escalated")),
        "confirmed_fraud": labels["confirmed_fraud"],
        "false_positives": labels["false_positive"],
        "false_positive_rate": (
            round(labels["false_positive"] / labelled_flags, 4)
            if labelled_flags
            else None
        ),
        "mean_minutes_to_resolve": (
            round(statistics.fmean(resolve_minutes), 1) if resolve_minutes else None
        ),
        "decision_latency_ms": {
            "p50": _pct(latencies, 0.5),
            "p95": _pct(latencies, 0.95),
        },
        "trend": sorted(by_day.values(), key=lambda d: d["date"]),
        "top_reasons": [{"code": c, "count": n} for c, n in reasons.most_common(6)],
        "models_in_use": sorted({r.model_version for r in rows}),
    }
