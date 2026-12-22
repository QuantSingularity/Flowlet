"""Reconciliation routes."""

from flask import request

from ...models.database import db
from ..reconciliation.service import ReconciliationService
from . import api_v2
from .context import require
from .util import body, paging


def _audit(ctx, action, target_type, target_id, summary):
    try:
        from ..audit import record
    except ImportError:
        return
    record(db.session, ctx, action, target_type, target_id, summary)
    db.session.commit()


@api_v2.get("/reconciliation/runs")
@require("payments:read")
def list_runs(ctx):
    limit, offset = paging()
    return {
        "data": [
            r.to_dict()
            for r in ReconciliationService(db.session).runs(ctx, limit, offset)
        ]
    }


@api_v2.post("/reconciliation/runs")
@require("recon:run")
def start_run(ctx):
    provider = body().get("provider", "sandbox")
    run = ReconciliationService(db.session).run(ctx, provider)
    _audit(ctx, "reconciliation.run", "reconciliation_run", run.id, run.summary or {})
    return run.to_dict(), 201


@api_v2.get("/reconciliation/runs/<run_id>")
@require("payments:read")
def get_run(ctx, run_id):
    """A run and its differences; pass include_matched=true for the matched rows too."""
    include_matched = request.args.get("include_matched", "false").lower() == "true"
    run, items = ReconciliationService(db.session).get_run(
        ctx, run_id, include_matched=include_matched
    )
    return {**run.to_dict(), "items": [i.to_dict() for i in items]}


@api_v2.post("/reconciliation/items/<item_id>/resolve")
@require("recon:run")
def resolve_item(ctx, item_id):
    item = ReconciliationService(db.session).resolve_item(
        ctx, item_id, body().get("note", "")
    )
    _audit(
        ctx,
        "reconciliation.item_resolved",
        "reconciliation_item",
        item.id,
        {"note": item.note},
    )
    return item.to_dict()
