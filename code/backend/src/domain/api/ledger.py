"""Ledger routes (read-only, plus integrity check)."""

from flask import request

from ...models.database import db
from ..ledger.service import LedgerService
from ..money import from_minor
from . import api_v2
from .context import require
from .util import paging


@api_v2.get("/ledger/accounts")
@require("ledger:read")
def ledger_accounts(ctx):
    return {"data": [a.to_dict() for a in LedgerService(db.session).accounts(ctx)]}


@api_v2.get("/ledger/entries")
@require("ledger:read")
def ledger_entries(ctx):
    limit, offset = paging()
    rows = LedgerService(db.session).entries(
        ctx,
        limit=limit,
        offset=offset,
        account_id=request.args.get("account_id"),
        payment_id=request.args.get("payment_id"),
    )
    return {"data": [e.to_dict() for e in rows], "limit": limit, "offset": offset}


@api_v2.get("/ledger/entries/<entry_id>")
@require("ledger:read")
def ledger_entry(ctx, entry_id):
    return LedgerService(db.session).entry(ctx, entry_id).to_dict()


@api_v2.get("/ledger/trial-balance")
@require("ledger:read")
def trial_balance(ctx):
    tb = LedgerService(db.session).trial_balance(ctx)
    return {
        "data": [
            {
                "currency": ccy,
                "total_debits": from_minor(v["total_debits_minor"], ccy),
                "total_credits": from_minor(v["total_credits_minor"], ccy),
                "balanced": v["balanced"],
            }
            for ccy, v in sorted(tb.items())
        ]
    }


@api_v2.get("/ledger/verify")
@require("ledger:read")
def ledger_verify(ctx):
    issues = LedgerService(db.session).verify(ctx)
    return {"ok": not issues, "issues": issues}
