"""Payments, their event history, and stored idempotency keys."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from ...models.database import Base
from .. import new_id
from ..money import from_minor


def utcnow():
    return datetime.now(timezone.utc)


PAYMENT_TYPES = ("deposit", "withdrawal", "transfer", "refund")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(String(40), primary_key=True, default=lambda: new_id("pay"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    type = Column(String(20), nullable=False)
    status = Column(String(24), nullable=False, default="created")
    amount_minor = Column(BigInteger, nullable=False)
    currency = Column(String(3), nullable=False)
    source_wallet_id = Column(
        String(40), ForeignKey("wallets.id"), nullable=True, index=True
    )
    dest_wallet_id = Column(
        String(40), ForeignKey("wallets.id"), nullable=True, index=True
    )
    provider = Column(String(20), nullable=False, default="internal")
    external_ref = Column(String(120), nullable=True, index=True)
    original_payment_id = Column(
        String(40), ForeignKey("payments.id"), nullable=True, index=True
    )
    refunded_minor = Column(BigInteger, nullable=False, default=0)
    description = Column(String(500), nullable=True)
    meta = Column("metadata", JSON, nullable=True)
    failure_code = Column(String(60), nullable=True)
    failure_message = Column(String(500), nullable=True)
    risk_score = Column(Integer, nullable=True)
    risk_band = Column(String(10), nullable=True)
    idempotency_key = Column(String(200), nullable=True)
    created_by = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    events = relationship(
        "PaymentEvent",
        lazy="selectin",
        order_by="PaymentEvent.seq",
        back_populates="payment",
    )

    __table_args__ = (
        Index(
            "ix_payment_org_env_created", "organization_id", "environment", "created_at"
        ),
        Index("ix_payment_provider_ref", "provider", "external_ref"),
    )

    @property
    def refundable_minor(self) -> int:
        return self.amount_minor - (self.refunded_minor or 0)

    def to_dict(self, include_events: bool = False) -> dict:
        data = {
            "id": self.id,
            "type": self.type,
            "status": self.status,
            "amount": from_minor(self.amount_minor, self.currency),
            "amount_minor": self.amount_minor,
            "currency": self.currency,
            "source_wallet_id": self.source_wallet_id,
            "dest_wallet_id": self.dest_wallet_id,
            "provider": self.provider,
            "external_ref": self.external_ref,
            "original_payment_id": self.original_payment_id,
            "refunded": from_minor(self.refunded_minor or 0, self.currency),
            "description": self.description,
            "metadata": self.meta or {},
            "failure_code": self.failure_code,
            "failure_message": self.failure_message,
            "risk_score": self.risk_score,
            "risk_band": self.risk_band,
            "environment": self.environment,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_events:
            data["events"] = [e.to_dict() for e in self.events]
        return data


class PaymentEvent(Base):
    __tablename__ = "payment_events"

    id = Column(String(40), primary_key=True, default=lambda: new_id("pev"))
    payment_id = Column(
        String(40), ForeignKey("payments.id"), nullable=False, index=True
    )
    seq = Column(Integer, nullable=False, default=0)
    kind = Column(
        String(40), nullable=False
    )  # transition | provider_call | ignored | note
    from_status = Column(String(24), nullable=True)
    to_status = Column(String(24), nullable=True)
    reason = Column(String(500), nullable=True)
    actor = Column(String(120), nullable=True)
    data = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    payment = relationship("Payment", back_populates="events")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "reason": self.reason,
            "actor": self.actor,
            "data": self.data or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    id = Column(String(40), primary_key=True, default=lambda: new_id("idk"))
    organization_id = Column(String(40), nullable=False)
    environment = Column(String(10), nullable=False)
    key = Column(String(200), nullable=False)
    endpoint = Column(String(200), nullable=False)
    request_hash = Column(String(64), nullable=False)
    status = Column(String(20), nullable=False, default="in_progress")
    response_code = Column(Integer, nullable=True)
    response_body = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "organization_id", "environment", "key", name="uq_idempotency_key"
        ),
    )
