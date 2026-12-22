"""Sandbox provider: deterministic, in-database, always labelled simulated.

Outcome is chosen per payment with ``metadata.simulate``:
``succeed`` (default), ``fail``, or ``pending`` (resolved later by a webhook
or reconciliation). ``metadata.simulate_amount_minor`` lets tests make the
provider record a different amount than requested (reconciliation mismatch).
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import BigInteger, Column, DateTime, String, select

from ...models.database import Base
from .. import new_id
from .base import PaymentProvider, ProviderResult


def utcnow():
    return datetime.now(timezone.utc)


class SandboxOperation(Base):
    __tablename__ = "sandbox_operations"

    id = Column(String(40), primary_key=True, default=lambda: new_id("sbx"))
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    kind = Column(String(20), nullable=False)  # charge | payout | refund
    payment_id = Column(String(40), nullable=True, index=True)
    amount_minor = Column(BigInteger, nullable=False)
    currency = Column(String(3), nullable=False)
    status = Column(String(20), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    def result(self) -> ProviderResult:
        return ProviderResult(
            status=self.status,
            external_ref=self.id,
            amount_minor=self.amount_minor,
            currency=self.currency,
            failure_code="sandbox_declined" if self.status == "failed" else None,
            failure_message=(
                "Declined by sandbox simulation" if self.status == "failed" else None
            ),
            raw={"simulated": True, "kind": self.kind, "payment_id": self.payment_id},
        )


class SandboxProvider(PaymentProvider):
    name = "sandbox"
    simulated = True

    def _record(self, session, payment, kind: str) -> ProviderResult:
        meta = payment.meta or {}
        outcome = meta.get("simulate", "succeed")
        status = {"succeed": "succeeded", "fail": "failed", "pending": "pending"}.get(
            outcome, "succeeded"
        )
        op = SandboxOperation(
            organization_id=payment.organization_id,
            environment=payment.environment,
            kind=kind,
            payment_id=payment.id,
            amount_minor=int(meta.get("simulate_amount_minor", payment.amount_minor)),
            currency=payment.currency,
            status=status,
        )
        session.add(op)
        session.flush()
        return op.result()

    def charge(self, session, payment) -> ProviderResult:
        return self._record(session, payment, "charge")

    def payout(self, session, payment) -> ProviderResult:
        return self._record(session, payment, "payout")

    def refund(self, session, payment, original=None) -> ProviderResult:
        return self._record(session, payment, "refund")

    def fetch(self, session, ctx, external_ref: str) -> Optional[ProviderResult]:
        op = session.get(SandboxOperation, external_ref)
        if (
            op is None
            or op.organization_id != ctx.org_id
            or op.environment != ctx.environment
        ):
            return None
        return op.result()

    def list_since(self, session, ctx, since=None) -> list:
        stmt = select(SandboxOperation).where(
            SandboxOperation.organization_id == ctx.org_id,
            SandboxOperation.environment == ctx.environment,
        )
        if since is not None:
            stmt = stmt.where(SandboxOperation.created_at >= since)
        return [op.result() for op in session.execute(stmt).scalars()]

    @staticmethod
    def settle(session, external_ref: str, status: str) -> Optional[SandboxOperation]:
        """Move a pending sandbox operation to a final status (simulates the provider)."""
        op = session.get(SandboxOperation, external_ref)
        if op is not None:
            op.status = status
            session.flush()
        return op
