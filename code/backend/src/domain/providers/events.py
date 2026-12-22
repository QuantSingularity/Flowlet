"""Inbound provider events (webhooks), stored once and applied idempotently.

``provider_events`` is unique on (provider, event_id): a duplicate delivery
is a no-op. Events that arrive for an unknown payment are kept as
``unmatched`` and picked up by reconciliation. Out-of-order events (e.g.
``failed`` after ``succeeded``) are recorded on the payment as ``ignored``
by the state machine instead of being applied.
"""

import hashlib
import hmac
import time
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Column, DateTime, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError

from ...models.database import Base
from .. import new_id
from ..errors import Unauthorized
from .base import ProviderResult


def utcnow():
    return datetime.now(timezone.utc)


class ProviderEvent(Base):
    __tablename__ = "provider_events"

    id = Column(String(40), primary_key=True, default=lambda: new_id("pve"))
    provider = Column(String(20), nullable=False)
    event_id = Column(String(120), nullable=False)
    event_type = Column(String(80), nullable=False)
    organization_id = Column(String(40), nullable=True, index=True)
    environment = Column(String(10), nullable=True)
    payment_id = Column(String(40), nullable=True, index=True)
    external_ref = Column(String(120), nullable=True, index=True)
    status = Column(
        String(20), nullable=False, default="received"
    )  # applied|ignored|unmatched
    outcome = Column(String(20), nullable=True)  # succeeded|failed|pending
    detail = Column(String(500), nullable=True)
    payload = Column(JSON, nullable=True)
    received_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_provider_event"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "provider": self.provider,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "payment_id": self.payment_id,
            "external_ref": self.external_ref,
            "status": self.status,
            "outcome": self.outcome,
            "detail": self.detail,
            "received_at": self.received_at.isoformat() if self.received_at else None,
        }


def events_for_payment(session, ctx, payment_id: str):
    return list(
        session.execute(
            select(ProviderEvent)
            .where(
                ProviderEvent.organization_id == ctx.org_id,
                ProviderEvent.environment == ctx.environment,
                ProviderEvent.payment_id == payment_id,
            )
            .order_by(ProviderEvent.received_at)
        ).scalars()
    )


def verify_signature(
    header: str,
    payload: bytes,
    secret: str,
    tolerance: int = 300,
    now: Optional[int] = None,
) -> None:
    """Verify a ``t=<unix>,v1=<hex hmac-sha256(secret, f"{t}.{payload}")>`` header.

    Same scheme as Stripe and as Flowlet's own outbound webhooks.
    """
    if not secret:
        raise Unauthorized(
            "Webhook secret is not configured", code="WEBHOOK_NOT_CONFIGURED"
        )
    try:
        parts = dict(item.split("=", 1) for item in header.split(","))
        ts = int(parts["t"])
        sig = parts["v1"]
    except Exception:
        raise Unauthorized("Malformed signature header", code="BAD_SIGNATURE")
    now = int(time.time()) if now is None else now
    if abs(now - ts) > tolerance:
        raise Unauthorized(
            "Signature timestamp outside tolerance", code="BAD_SIGNATURE"
        )
    expected = hmac.new(
        secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise Unauthorized("Signature does not match", code="BAD_SIGNATURE")


def process_event(
    session,
    provider: str,
    event_id: str,
    event_type: str,
    result: ProviderResult,
    payment_id_hint: Optional[str],
    payload: dict,
) -> ProviderEvent:
    """Store an event once and apply it to its payment."""
    from ..payments.models import Payment
    from ..payments.service import PaymentService
    from ..tenancy.context import RequestContext

    existing = session.execute(
        select(ProviderEvent).where(
            ProviderEvent.provider == provider, ProviderEvent.event_id == event_id
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    payment = session.get(Payment, payment_id_hint) if payment_id_hint else None
    if payment is None and result.external_ref:
        payment = (
            session.execute(
                select(Payment).where(
                    Payment.provider == provider,
                    Payment.external_ref == result.external_ref,
                )
            )
            .scalars()
            .first()
        )
    ev = ProviderEvent(
        provider=provider,
        event_id=event_id,
        event_type=event_type,
        external_ref=result.external_ref,
        outcome=result.status,
        payload=payload,
    )
    if payment is not None:
        ev.organization_id, ev.environment, ev.payment_id = (
            payment.organization_id,
            payment.environment,
            payment.id,
        )
    session.add(ev)
    try:
        session.commit()
    except IntegrityError:  # concurrent duplicate delivery
        session.rollback()
        return session.execute(
            select(ProviderEvent).where(
                ProviderEvent.provider == provider, ProviderEvent.event_id == event_id
            )
        ).scalar_one()
    if payment is None:
        ev.status = "unmatched"
        ev.detail = "No payment matches this event yet; reconciliation will retry"
        session.commit()
        return ev
    ctx = RequestContext(
        org_id=payment.organization_id,
        environment=payment.environment,
        actor_type="system",
        actor_id=f"webhook:{provider}",
    )
    before = payment.status
    if result.external_ref and not payment.external_ref:
        payment.external_ref = result.external_ref
    PaymentService(session).apply_provider_result(
        ctx, payment, result, source=f"{provider} webhook"
    )
    ev = session.get(ProviderEvent, ev.id)
    ev.status = "applied" if payment.status != before else "ignored"
    if ev.status == "ignored":
        ev.detail = f"Payment already {payment.status}"
    session.commit()
    return ev
