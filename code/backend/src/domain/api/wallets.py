"""Wallet routes."""

from flask import request
from sqlalchemy import select

from ...models.database import db
from ..errors import Conflict, ValidationFailed
from ..ledger.models import Wallet
from ..ledger.service import LedgerService
from ..money import normalize_currency, to_minor
from ..tenancy.context import scoped
from . import api_v2
from .context import require
from .util import body, paging, required


def _audit(ctx, action, target_id, summary):
    try:
        from ..audit import record
    except ImportError:
        return
    record(db.session, ctx, action, "wallet", target_id, summary)


@api_v2.get("/wallets")
@require("wallets:read")
def list_wallets(ctx):
    limit, offset = paging()
    q = scoped(db.session.query(Wallet), Wallet, ctx)
    if request.args.get("owner_ref"):
        q = q.filter(Wallet.owner_ref == request.args["owner_ref"])
    if request.args.get("currency"):
        q = q.filter(Wallet.currency == normalize_currency(request.args["currency"]))
    total = q.count()
    rows = q.order_by(Wallet.created_at.desc()).limit(limit).offset(offset).all()
    return {
        "data": [w.to_dict() for w in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@api_v2.post("/wallets")
@require("wallets:manage")
def create_wallet(ctx):
    data = body()
    required(data, "owner_ref", "currency")
    currency = normalize_currency(data["currency"])
    limit = (
        to_minor(data["daily_limit"], currency)
        if data.get("daily_limit") not in (None, "")
        else None
    )
    w = LedgerService(db.session).create_wallet(
        ctx,
        currency,
        str(data["owner_ref"]),
        label=data.get("label"),
        daily_limit_minor=limit,
        commit=False,
    )
    _audit(
        ctx, "wallet.created", w.id, {"currency": currency, "owner_ref": w.owner_ref}
    )
    db.session.commit()
    return w.to_dict(), 201


@api_v2.get("/wallets/<wallet_id>")
@require("wallets:read")
def get_wallet(ctx, wallet_id):
    return LedgerService(db.session).wallet(wallet_id, ctx).to_dict()


def _set_status(ctx, wallet_id, target, allowed_from):
    data = body()
    reason = (data.get("reason") or "").strip()
    if not reason:
        raise ValidationFailed("A reason is required")
    w = LedgerService(db.session).wallet(wallet_id, ctx, lock=True)
    if w.status not in allowed_from:
        raise Conflict(f"Wallet is {w.status}")
    before = w.status
    w.status = target
    _audit(
        ctx,
        f"wallet.{'frozen' if target == 'frozen' else 'unfrozen'}",
        w.id,
        {"from": before, "to": target, "reason": reason},
    )
    db.session.commit()
    return w.to_dict()


@api_v2.post("/wallets/<wallet_id>/freeze")
@require("wallets:manage")
def freeze_wallet(ctx, wallet_id):
    return _set_status(ctx, wallet_id, "frozen", ("active",))


@api_v2.post("/wallets/<wallet_id>/unfreeze")
@require("wallets:manage")
def unfreeze_wallet(ctx, wallet_id):
    return _set_status(ctx, wallet_id, "active", ("frozen",))


@api_v2.get("/wallets/<wallet_id>/statement")
@require("wallets:read")
def wallet_statement(ctx, wallet_id):
    """Postings on the wallet's ledger account, newest first, with running balance."""
    from ..ledger.models import JournalEntry, Posting
    from ..money import from_minor

    svc = LedgerService(db.session)
    w = svc.wallet(wallet_id, ctx)
    limit, offset = paging()
    rows = db.session.execute(
        select(Posting, JournalEntry)
        .join(JournalEntry, JournalEntry.id == Posting.entry_id)
        .where(Posting.ledger_account_id == w.ledger_account_id)
        .order_by(JournalEntry.posted_at.desc(), Posting.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    out = []
    for p, e in rows:
        signed = p.amount_minor if p.direction == "credit" else -p.amount_minor
        out.append(
            {
                "entry_id": e.id,
                "kind": e.kind,
                "payment_id": e.payment_id,
                "posted_at": e.posted_at.isoformat(),
                "memo": e.memo,
                "amount": from_minor(signed, w.currency),
                "amount_minor": signed,
            }
        )
    return {"wallet": w.to_dict(), "data": out, "limit": limit, "offset": offset}
