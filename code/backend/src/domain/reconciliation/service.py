"""Reconciliation: compare provider records with internal payments.

For each provider operation:
* no matching payment                      → ``missing_internally``
* amounts differ                           → ``amount_mismatch`` (never auto-fixed)
* payment stuck ``processing``, provider final → outcome applied, ``resolved_stuck``
* final statuses disagree                  → ``status_mismatch``
* otherwise                                → ``matched``
Internal settled payments the provider has no record of → ``missing_at_provider``.
Unmatched webhook events are retried against payments during the run.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    String,
    Text,
    select,
)

from ...models.database import Base
from .. import new_id
from ..errors import Conflict, NotFound, ValidationFailed
from ..money import from_minor
from ..payments.models import Payment
from ..payments.service import PaymentService


def utcnow():
    return datetime.now(timezone.utc)


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_runs"

    id = Column(String(40), primary_key=True, default=lambda: new_id("rcn"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    provider = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default="running")
    summary = Column(JSON, nullable=True)
    started_by = Column(String(120), nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "provider": self.provider,
            "status": self.status,
            "summary": self.summary or {},
            "started_by": self.started_by,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


class ReconciliationItem(Base):
    __tablename__ = "reconciliation_items"

    id = Column(String(40), primary_key=True, default=lambda: new_id("rci"))
    run_id = Column(
        String(40), ForeignKey("reconciliation_runs.id"), nullable=False, index=True
    )
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    kind = Column(String(30), nullable=False)
    payment_id = Column(String(40), nullable=True, index=True)
    external_ref = Column(String(120), nullable=True)
    internal_amount_minor = Column(BigInteger, nullable=True)
    provider_amount_minor = Column(BigInteger, nullable=True)
    currency = Column(String(3), nullable=True)
    detail = Column(String(500), nullable=True)
    resolution = Column(
        String(20), nullable=False, default="open"
    )  # open | resolved | n/a
    resolved_by = Column(String(120), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    note = Column(Text, nullable=True)

    def to_dict(self) -> dict:
        fmt = lambda v: (
            from_minor(v, self.currency) if v is not None and self.currency else None
        )
        return {
            "id": self.id,
            "run_id": self.run_id,
            "kind": self.kind,
            "payment_id": self.payment_id,
            "external_ref": self.external_ref,
            "internal_amount": fmt(self.internal_amount_minor),
            "provider_amount": fmt(self.provider_amount_minor),
            "currency": self.currency,
            "detail": self.detail,
            "resolution": self.resolution,
            "resolved_by": self.resolved_by,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "note": self.note,
        }


NEEDS_ATTENTION = {
    "missing_internally",
    "missing_at_provider",
    "amount_mismatch",
    "status_mismatch",
}


def items_for_payment(session, ctx, payment_id: str):
    return list(
        session.execute(
            select(ReconciliationItem).where(
                ReconciliationItem.organization_id == ctx.org_id,
                ReconciliationItem.environment == ctx.environment,
                ReconciliationItem.payment_id == payment_id,
            )
        ).scalars()
    )


class ReconciliationService:
    def __init__(self, session, payments: Optional[PaymentService] = None):
        self.session = session
        self.payments = payments or PaymentService(session)

    def run(
        self, ctx, provider_name: str = "sandbox", since: Optional[datetime] = None
    ) -> ReconciliationRun:
        provider = self.payments._provider(provider_name)
        run = ReconciliationRun(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            provider=provider_name,
            started_by=ctx.actor,
        )
        self.session.add(run)
        self.session.commit()
        self._retry_unmatched_events(provider_name)

        payments = list(
            self.session.execute(
                select(Payment).where(
                    Payment.organization_id == ctx.org_id,
                    Payment.environment == ctx.environment,
                    Payment.provider == provider_name,
                )
            ).scalars()
        )
        by_ref = {p.external_ref: p for p in payments if p.external_ref}
        by_id = {p.id: p for p in payments}
        seen = set()
        counts = {}

        def add(kind, payment=None, op=None, detail=None):
            counts[kind] = counts.get(kind, 0) + 1
            self.session.add(
                ReconciliationItem(
                    run_id=run.id,
                    organization_id=ctx.org_id,
                    environment=ctx.environment,
                    kind=kind,
                    payment_id=(
                        payment.id
                        if payment
                        else (op.raw.get("payment_id") if op else None)
                    ),
                    external_ref=(
                        op.external_ref
                        if op
                        else (payment.external_ref if payment else None)
                    ),
                    internal_amount_minor=payment.amount_minor if payment else None,
                    provider_amount_minor=op.amount_minor if op else None,
                    currency=(
                        payment.currency if payment else (op.currency if op else None)
                    ),
                    detail=detail,
                    resolution="open" if kind in NEEDS_ATTENTION else "n/a",
                )
            )

        for op in provider.list_since(self.session, ctx, since):
            p = by_ref.get(op.external_ref) or by_id.get(op.raw.get("payment_id"))
            if p is None:
                add(
                    "missing_internally",
                    op=op,
                    detail="Provider has an operation Flowlet has no payment for",
                )
                continue
            seen.add(p.id)
            if not p.external_ref and op.external_ref:
                p.external_ref = op.external_ref
            if op.amount_minor is not None and op.amount_minor != p.amount_minor:
                add(
                    "amount_mismatch",
                    p,
                    op,
                    f"Flowlet {from_minor(p.amount_minor, p.currency)} vs provider "
                    f"{from_minor(op.amount_minor, p.currency)} {p.currency}",
                )
                continue
            if p.status == "processing" and op.status in ("succeeded", "failed"):
                self.payments.apply_provider_result(ctx, p, op, source="reconciliation")
                add("resolved_stuck", p, op, f"Applied provider outcome '{op.status}'")
                continue
            settled = p.status in (
                "succeeded",
                "partially_refunded",
                "refunded",
                "reversed",
            )
            if (op.status == "succeeded" and p.status == "failed") or (
                op.status == "failed" and settled
            ):
                add(
                    "status_mismatch",
                    p,
                    op,
                    f"Flowlet {p.status} vs provider {op.status}",
                )
                continue
            add("matched", p, op)

        for p in payments:
            if p.id in seen:
                continue
            if p.status in ("succeeded", "partially_refunded", "refunded"):
                add(
                    "missing_at_provider",
                    p,
                    detail="Settled in Flowlet but the provider has no record",
                )
            elif p.status == "processing":
                add(
                    "stuck_no_provider_record",
                    p,
                    detail="Processing with no provider record yet",
                )

        run.status = "completed"
        run.finished_at = utcnow()
        run.summary = {
            "counts": counts,
            "needs_attention": sum(
                v for k, v in counts.items() if k in NEEDS_ATTENTION
            ),
        }
        self.session.commit()
        try:
            from .. import events

            events.emit(
                self.session, ctx, "reconciliation.completed", {"run": run.to_dict()}
            )
            self.session.commit()
        except Exception:
            self.session.rollback()
        return run

    def _retry_unmatched_events(self, provider_name: str):
        from ..providers.base import ProviderResult
        from ..providers.events import ProviderEvent

        for ev in (
            self.session.execute(
                select(ProviderEvent).where(
                    ProviderEvent.provider == provider_name,
                    ProviderEvent.status == "unmatched",
                )
            )
            .scalars()
            .all()
        ):
            p = (
                self.session.execute(
                    select(Payment).where(
                        Payment.provider == provider_name,
                        Payment.external_ref == ev.external_ref,
                    )
                )
                .scalars()
                .first()
            )
            if p is None:
                continue
            from ..tenancy.context import RequestContext

            ctx = RequestContext(
                org_id=p.organization_id,
                environment=p.environment,
                actor_type="system",
                actor_id="reconciliation",
            )
            ev.organization_id, ev.environment, ev.payment_id = (
                p.organization_id,
                p.environment,
                p.id,
            )
            before = p.status
            self.payments.apply_provider_result(
                ctx,
                p,
                ProviderResult(status=ev.outcome, external_ref=ev.external_ref),
                source="reconciliation (late webhook)",
            )
            ev.status = "applied" if p.status != before else "ignored"
            self.session.commit()

    def runs(self, ctx, limit=20, offset=0):
        return list(
            self.session.execute(
                select(ReconciliationRun)
                .where(
                    ReconciliationRun.organization_id == ctx.org_id,
                    ReconciliationRun.environment == ctx.environment,
                )
                .order_by(ReconciliationRun.started_at.desc())
                .limit(limit)
                .offset(offset)
            ).scalars()
        )

    def get_run(self, ctx, run_id, include_matched: bool = True):
        r = self.session.get(ReconciliationRun, run_id)
        if (
            r is None
            or r.organization_id != ctx.org_id
            or r.environment != ctx.environment
        ):
            raise NotFound("Reconciliation run not found")
        stmt = select(ReconciliationItem).where(ReconciliationItem.run_id == r.id)
        if not include_matched:
            stmt = stmt.where(ReconciliationItem.kind != "matched")
        return r, list(self.session.execute(stmt).scalars())

    def resolve_item(self, ctx, item_id: str, note: str):
        if not note or not note.strip():
            raise ValidationFailed("A resolution note is required")
        item = self.session.get(ReconciliationItem, item_id)
        if (
            item is None
            or item.organization_id != ctx.org_id
            or item.environment != ctx.environment
        ):
            raise NotFound("Reconciliation item not found")
        if item.resolution != "open":
            raise Conflict("Item does not need resolution")
        item.resolution = "resolved"
        item.resolved_by = ctx.actor
        item.resolved_at = utcnow()
        item.note = note.strip()
        self.session.commit()
        return item
