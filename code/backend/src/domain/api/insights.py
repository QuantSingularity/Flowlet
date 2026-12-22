"""Console support: overview metrics, id search (⌘K) and the lookup assistant.

The assistant does not use a language model. It recognises a small set of
questions, answers them by calling the same permission-checked services the
console uses, and returns the lookups it made as ``sources``.
"""

import re
from datetime import datetime, timedelta, timezone

from flask import request
from sqlalchemy import func, or_, select

from ...models.database import db
from ..errors import ValidationFailed
from ..money import from_minor, normalize_currency
from ..tenancy.permissions import role_has
from . import api_v2
from .context import authenticated, require
from .util import body


def _since(days):
    return datetime.now(timezone.utc) - timedelta(days=days)


@api_v2.get("/metrics/overview")
@require("payments:read")
def overview_metrics(ctx):
    """Payment volume and health per currency, plus review queue, fraud and platform signals."""
    from ..developers.usage import latency_summary
    from ..fraud.decisions import stats as fraud_stats
    from ..jobs import stats as job_stats
    from ..payments.models import Payment

    try:
        days = min(max(int(request.args.get("days", 30)), 1), 365)
    except ValueError:
        raise ValidationFailed("days must be an integer")
    scope = (
        Payment.organization_id == ctx.org_id,
        Payment.environment == ctx.environment,
        Payment.created_at >= _since(days),
    )
    currency = request.args.get("currency")
    if currency:
        scope = scope + (Payment.currency == normalize_currency(currency),)
    rows = db.session.execute(
        select(
            Payment.currency,
            Payment.status,
            Payment.type,
            func.count(Payment.id),
            func.sum(Payment.amount_minor),
        )
        .where(*scope)
        .group_by(Payment.currency, Payment.status, Payment.type)
    ).all()
    by_ccy = {}
    for ccy, status, type_, n, total in rows:
        c = by_ccy.setdefault(
            ccy,
            {
                "currency": ccy,
                "count": 0,
                "succeeded": 0,
                "failed": 0,
                "volume_minor": 0,
                "requires_review": 0,
            },
        )
        c["count"] += n
        if status in ("succeeded", "partially_refunded", "refunded"):
            c["succeeded"] += n
            if type_ in ("deposit", "withdrawal", "transfer"):
                c["volume_minor"] += int(total or 0)
        elif status == "failed":
            c["failed"] += n
        elif status == "requires_review":
            c["requires_review"] += n
    currencies = []
    for c in sorted(by_ccy.values(), key=lambda x: -x["count"]):
        settled = c["succeeded"]
        finished = c["succeeded"] + c["failed"]
        currencies.append(
            {
                "currency": c["currency"],
                "payments": c["count"],
                "succeeded": settled,
                "failed": c["failed"],
                "volume": from_minor(c["volume_minor"], c["currency"]),
                "average": (
                    from_minor(c["volume_minor"] // settled, c["currency"])
                    if settled
                    else None
                ),
                "success_rate": round(settled / finished, 4) if finished else None,
                "requires_review": c["requires_review"],
            }
        )
    day = func.date(Payment.created_at)
    series_rows = db.session.execute(
        select(
            day,
            Payment.currency,
            Payment.status,
            func.count(Payment.id),
            func.sum(Payment.amount_minor),
        )
        .where(*scope)
        .group_by(day, Payment.currency, Payment.status)
    ).all()
    series = {}
    for d, ccy, status, n, total in series_rows:
        key = str(d)
        s = series.setdefault(
            key, {"date": key, "payments": 0, "failed": 0, "volume": {}}
        )
        s["payments"] += n
        if status == "failed":
            s["failed"] += n
        if status in ("succeeded", "partially_refunded", "refunded"):
            s["volume"][ccy] = s["volume"].get(ccy, 0) + int(total or 0)
    for s in series.values():
        s["volume"] = {k: from_minor(v, k) for k, v in s["volume"].items()}
    fraud = (
        fraud_stats(db.session, ctx, days) if role_has(ctx.role, "fraud:read") else None
    )
    return {
        "window_days": days,
        "environment": ctx.environment,
        "currencies": currencies,
        "series": sorted(series.values(), key=lambda s: s["date"]),
        "pending_reviews": sum(c["requires_review"] for c in currencies),
        "fraud": (
            None
            if fraud is None
            else {
                k: fraud[k]
                for k in (
                    "open_cases",
                    "false_positive_rate",
                    "screened",
                    "by_band",
                    "decision_latency_ms",
                )
            }
        ),
        "jobs": job_stats(db.session, ctx.org_id),
        "api": latency_summary(),
    }


_PREFIXES = {
    "pay": "payment",
    "wal": "wallet",
    "je": "journal_entry",
    "wf": "workflow",
    "wfr": "workflow_run",
    "cmp": "compliance_case",
    "rcn": "reconciliation_run",
    "fd": "fraud_decision",
}


@api_v2.get("/search")
@authenticated
def search(ctx):
    """Find payments, wallets, workflows and cases by id or wallet owner reference."""
    from ..compliance.cases import ComplianceCase
    from ..ledger.models import JournalEntry, Wallet
    from ..payments.models import Payment
    from ..workflows.models import WorkflowDefinition, WorkflowRun

    q = (request.args.get("q") or "").strip()
    if len(q) < 3:
        return {"data": []}
    like = f"{q}%"
    out = []

    def add(kind, rows, label):
        for r in rows:
            out.append({"type": kind, "id": r.id, "label": label(r)})

    checks = [
        (
            "payments:read",
            "payment",
            Payment,
            Payment.id.like(like),
            lambda p: f"{p.type} {from_minor(p.amount_minor, p.currency)} {p.currency} · {p.status}",
        ),
        (
            "wallets:read",
            "wallet",
            Wallet,
            or_(Wallet.id.like(like), Wallet.owner_ref.like(like)),
            lambda w: f"{w.label or w.owner_ref} · {w.currency} · {w.status}",
        ),
        (
            "ledger:read",
            "journal_entry",
            JournalEntry,
            JournalEntry.id.like(like),
            lambda e: f"{e.kind} entry",
        ),
        (
            "workflows:read",
            "workflow",
            WorkflowDefinition,
            or_(
                WorkflowDefinition.id.like(like),
                WorkflowDefinition.name.ilike(f"%{q}%"),
            ),
            lambda w: w.name,
        ),
        (
            "workflows:read",
            "workflow_run",
            WorkflowRun,
            WorkflowRun.id.like(like),
            lambda r: f"run · {r.status}",
        ),
        (
            "compliance:read",
            "compliance_case",
            ComplianceCase,
            ComplianceCase.id.like(like),
            lambda c: f"{c.subject} · {c.status}",
        ),
    ]
    for perm, kind, model, cond, label in checks:
        if not role_has(ctx.role, perm):
            continue
        rows = db.session.execute(
            select(model)
            .where(
                model.organization_id == ctx.org_id,
                model.environment == ctx.environment,
                cond,
            )
            .limit(5)
        ).scalars()
        add(kind, rows, label)
    return {"data": out[:20]}


# --------------------------------------------------------------------------- assistant

_ID = re.compile(r"\b(pay|wal|wfr|cmp|rcn)_[0-9a-f]{6,24}\b")


def _answer_payment(ctx, pid):
    from ..fraud.decisions import decision_for_payment
    from ..payments.service import PaymentService

    p = PaymentService(db.session).get(ctx, pid)
    d = (
        decision_for_payment(db.session, ctx, pid)
        if role_has(ctx.role, "fraud:read")
        else None
    )
    text = (
        f"Payment {p.id} is a {p.type} of {from_minor(p.amount_minor, p.currency)} {p.currency}, "
        f"currently **{p.status}**."
    )
    if p.failure_message:
        text += f" It failed with {p.failure_code}: {p.failure_message}."
    if d:
        text += f" Fraud score {d.score} ({d.band}): {d.explanation}"
    return text, [
        {"tool": "payments.get", "args": {"id": pid}, "link": f"/app/payments/{pid}"}
    ]


def _answer_review_queue(ctx):
    from ..fraud.decisions import list_alerts

    rows = list_alerts(db.session, ctx, status="open", limit=10)
    if not rows:
        return "There are no open fraud reviews right now.", [
            {"tool": "fraud.alerts", "args": {"status": "open"}}
        ]
    lines = [
        f"- {p.id}: {from_minor(p.amount_minor, p.currency)} {p.currency}, score {d.score}"
        for d, p in rows
    ]
    return (
        f"{len(rows)} open review(s), newest first:\n" + "\n".join(lines),
        [{"tool": "fraud.alerts", "args": {"status": "open"}, "link": "/app/fraud"}],
    )


def _answer_failed(ctx):
    from ..payments.models import Payment

    rows = db.session.execute(
        select(Payment.failure_code, func.count(Payment.id))
        .where(
            Payment.organization_id == ctx.org_id,
            Payment.environment == ctx.environment,
            Payment.status == "failed",
            Payment.created_at >= _since(1),
        )
        .group_by(Payment.failure_code)
    ).all()
    total = sum(n for _, n in rows)
    if not total:
        return "No payments failed in the last 24 hours.", [
            {"tool": "payments.list", "args": {"status": "failed"}}
        ]
    parts = ", ".join(f"{code or 'unknown'} × {n}" for code, n in rows)
    return (
        f"{total} payment(s) failed in the last 24 hours: {parts}.",
        [
            {
                "tool": "payments.list",
                "args": {"status": "failed", "since": "24h"},
                "link": "/app/payments?status=failed",
            }
        ],
    )


def _answer_ledger(ctx):
    from ..ledger.service import LedgerService

    issues = LedgerService(db.session).verify(ctx)
    if not issues:
        return (
            "The ledger verifies: every journal entry balances and every cached balance matches its postings.",
            [{"tool": "ledger.verify", "args": {}, "link": "/app/ledger"}],
        )
    return (
        f"The ledger check found {len(issues)} issue(s). First: {issues[0]}",
        [{"tool": "ledger.verify", "args": {}, "link": "/app/ledger"}],
    )


def _answer_approvals(ctx):
    from ..workflows.models import WorkflowRun

    n = db.session.execute(
        select(func.count(WorkflowRun.id)).where(
            WorkflowRun.organization_id == ctx.org_id,
            WorkflowRun.environment == ctx.environment,
            WorkflowRun.status == "waiting_approval",
        )
    ).scalar()
    return (
        (
            f"{n} workflow run(s) are waiting for approval."
            if n
            else "No workflow runs are waiting for approval."
        ),
        [
            {
                "tool": "workflows.runs",
                "args": {"status": "waiting_approval"},
                "link": "/app/workflows",
            }
        ],
    )


_INTENTS = [
    ("fraud:read", ("review", "alert", "fraud", "flagged"), _answer_review_queue),
    ("payments:read", ("fail", "declin", "error"), _answer_failed),
    (
        "ledger:read",
        ("ledger", "balance", "trial", "reconcil", "integrity"),
        _answer_ledger,
    ),
    (
        "workflows:read",
        ("approval", "approve", "waiting", "workflow"),
        _answer_approvals,
    ),
]
_HELP = (
    "I can look things up for you in this organization. Try: a payment id (pay_…), "
    "“what's in the review queue?”, “why did payments fail today?”, “does the ledger balance?”, "
    "or “which workflows need approval?”."
)


@api_v2.post("/assistant/ask")
@authenticated
def assistant_ask(ctx):
    """Answer a question from direct, permission-checked lookups (no language model)."""
    question = str(body().get("question") or "").strip()[:500]
    if not question:
        raise ValidationFailed("question is required")
    m = _ID.search(question)
    answer, sources = None, []
    if m and m.group(1) == "pay" and role_has(ctx.role, "payments:read"):
        answer, sources = _answer_payment(ctx, m.group(0))
    else:
        lowered = question.lower()
        for perm, words, fn in _INTENTS:
            if any(w in lowered for w in words):
                if not role_has(ctx.role, perm):
                    answer = f"Your role ({ctx.role}) can't see that information."
                else:
                    answer, sources = fn(ctx)
                break
    return {
        "answer": answer or _HELP,
        "sources": sources,
        "engine": "lookup",
        "note": "No language model is configured; answers come from direct lookups.",
    }
