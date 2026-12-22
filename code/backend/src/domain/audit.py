"""Platform audit trail: who did what, to which resource, in which org.

Rows are append-only (the ORM guard rejects updates and deletes).
"""

from datetime import datetime, timezone

from flask import has_request_context, request
from sqlalchemy import JSON, Column, DateTime, Index, String, select

from ..models.database import Base
from . import new_id


def utcnow():
    return datetime.now(timezone.utc)


class AuditEvent(Base):
    __tablename__ = "platform_audit_events"

    id = Column(String(40), primary_key=True, default=lambda: new_id("aud"))
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    actor_type = Column(String(20), nullable=False)
    actor_id = Column(String(120), nullable=True)
    action = Column(String(80), nullable=False)
    target_type = Column(String(40), nullable=True)
    target_id = Column(String(120), nullable=True, index=True)
    summary = Column(JSON, nullable=True)
    request_id = Column(String(64), nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (Index("ix_audit_org_created", "organization_id", "created_at"),)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "environment": self.environment,
            "actor_type": self.actor_type,
            "actor_id": self.actor_id,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "summary": self.summary or {},
            "request_id": self.request_id,
            "ip_address": self.ip_address,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def record(
    session,
    ctx,
    action: str,
    target_type: str = None,
    target_id: str = None,
    summary: dict = None,
) -> AuditEvent:
    """Add an audit row to the current transaction (the caller commits)."""
    ip = None
    if has_request_context():
        ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "")[:64]
    ev = AuditEvent(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        actor_type=ctx.actor_type,
        actor_id=ctx.actor_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        summary=summary or {},
        request_id=ctx.request_id,
        ip_address=ip,
    )
    session.add(ev)
    return ev


def query(
    session,
    ctx,
    action: str = None,
    target_id: str = None,
    limit: int = 50,
    offset: int = 0,
):
    stmt = select(AuditEvent).where(AuditEvent.organization_id == ctx.org_id)
    if action:
        stmt = stmt.where(AuditEvent.action.startswith(action, autoescape=True))
    if target_id:
        stmt = stmt.where(AuditEvent.target_id == target_id)
    return list(
        session.execute(
            stmt.order_by(AuditEvent.created_at.desc()).limit(limit).offset(offset)
        ).scalars()
    )
