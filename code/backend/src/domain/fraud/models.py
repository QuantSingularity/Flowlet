"""Fraud decision records, device intelligence and model releases."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from ...models.database import Base
from .. import new_id


def utcnow():
    return datetime.now(timezone.utc)


class FraudDecision(Base):
    """One explained screening decision per payment, plus the analyst outcome."""

    __tablename__ = "fraud_decisions"

    id = Column(String(40), primary_key=True, default=lambda: new_id("fd"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    payment_id = Column(
        String(40), ForeignKey("payments.id"), nullable=False, unique=True
    )
    score = Column(Integer, nullable=False)
    band = Column(String(10), nullable=False)  # allow | review | block
    model_version = Column(String(60), nullable=False)
    mode = Column(String(20), nullable=False)
    features = Column(JSON, nullable=True)
    rules = Column(JSON, nullable=True)
    explanation = Column(Text, nullable=True)
    latency_ms = Column(Float, nullable=True)
    # analyst workflow
    status = Column(
        String(20), nullable=False, default="closed"
    )  # open | escalated | closed
    outcome = Column(
        String(20), nullable=True
    )  # approved | blocked | auto_allowed | auto_blocked
    label = Column(
        String(20), nullable=True
    )  # confirmed_fraud | false_positive | legitimate
    decided_by = Column(String(120), nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        Index("ix_fd_org_env_status", "organization_id", "environment", "status"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "payment_id": self.payment_id,
            "score": self.score,
            "band": self.band,
            "model_version": self.model_version,
            "mode": self.mode,
            "features": self.features or {},
            "rules": self.rules or [],
            "explanation": self.explanation,
            "latency_ms": self.latency_ms,
            "status": self.status,
            "outcome": self.outcome,
            "label": self.label,
            "decided_by": self.decided_by,
            "decided_at": self.decided_at.isoformat() if self.decided_at else None,
            "note": self.note,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Device(Base):
    __tablename__ = "devices"

    id = Column(String(40), primary_key=True, default=lambda: new_id("dev"))
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    device_hash = Column(String(64), nullable=False)
    trusted = Column(Boolean, nullable=False, default=False)
    first_seen = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "organization_id", "environment", "device_hash", name="uq_device"
        ),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "device": self.device_hash[:12],
            "trusted": self.trusted,
            "first_seen": self.first_seen.isoformat(),
            "last_seen": self.last_seen.isoformat(),
        }


class Sighting(Base):
    """A device/IP observed on a payment for a customer (owner_ref)."""

    __tablename__ = "device_sightings"

    id = Column(String(40), primary_key=True, default=lambda: new_id("sig"))
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    owner_ref = Column(String(120), nullable=True, index=True)
    wallet_id = Column(String(40), nullable=True)
    device_hash = Column(String(64), nullable=True, index=True)
    ip = Column(String(64), nullable=True, index=True)
    payment_id = Column(String(40), nullable=True, index=True)
    seen_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ModelRelease(Base):
    """Governance record for a fraud model version. Platform-wide (not per org)."""

    __tablename__ = "model_releases"

    id = Column(String(40), primary_key=True, default=lambda: new_id("rel"))
    model_name = Column(String(80), nullable=False)
    version = Column(String(80), nullable=False)
    status = Column(
        String(20), nullable=False, default="candidate"
    )  # candidate|approved|active|retired
    trained_by = Column(String(120), nullable=False)
    evaluation_report = Column(JSON, nullable=True)
    approved_by = Column(String(120), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    activated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("model_name", "version", name="uq_model_release"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "model_name": self.model_name,
            "version": self.version,
            "status": self.status,
            "trained_by": self.trained_by,
            "evaluation_report": self.evaluation_report or {},
            "approved_by": self.approved_by,
            "approved_at": self.approved_at.isoformat() if self.approved_at else None,
            "activated_at": (
                self.activated_at.isoformat() if self.activated_at else None
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
