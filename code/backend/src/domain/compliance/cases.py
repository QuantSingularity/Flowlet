"""Compliance cases: screening hits and monitoring alerts that need a human."""

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, String, select

from ...models.database import Base
from .. import audit, new_id
from ..errors import Conflict, NotFound, ValidationFailed
from .screening import ScreeningResult, get_provider

STATUSES = ("open", "in_review", "escalated", "closed_cleared", "closed_confirmed")
TRANSITIONS = {
    "open": {"in_review", "escalated", "closed_cleared", "closed_confirmed"},
    "in_review": {"escalated", "closed_cleared", "closed_confirmed", "open"},
    "escalated": {"in_review", "closed_cleared", "closed_confirmed"},
    "closed_cleared": set(),
    "closed_confirmed": set(),
}


def utcnow():
    return datetime.now(timezone.utc)


class ScreeningRecord(Base):
    __tablename__ = "screening_records"

    id = Column(String(40), primary_key=True, default=lambda: new_id("scr"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    subject = Column(String(300), nullable=False)
    subject_type = Column(String(20), nullable=False, default="person")
    subject_ref = Column(String(120), nullable=True, index=True)
    status = Column(String(20), nullable=False)
    provider = Column(String(40), nullable=False)
    simulated = Column(Boolean, nullable=False)
    list_version = Column(String(60), nullable=True)
    matches = Column(JSON, nullable=True)
    screened_by = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "subject": self.subject,
            "subject_type": self.subject_type,
            "subject_ref": self.subject_ref,
            "status": self.status,
            "provider": self.provider,
            "simulated": self.simulated,
            "list_version": self.list_version,
            "matches": self.matches or [],
            "screened_by": self.screened_by,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ComplianceCase(Base):
    __tablename__ = "compliance_cases"

    id = Column(String(40), primary_key=True, default=lambda: new_id("cmp"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    kind = Column(String(30), nullable=False)  # screening_hit | transaction_monitoring
    subject = Column(String(300), nullable=False)
    subject_ref = Column(String(120), nullable=True)
    reason = Column(String(500), nullable=False)
    status = Column(String(20), nullable=False, default="open")
    assignee = Column(String(120), nullable=True)
    screening_id = Column(String(40), ForeignKey("screening_records.id"), nullable=True)
    payment_id = Column(String(40), nullable=True)
    simulated = Column(Boolean, nullable=False, default=False)
    history = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    def to_dict(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "subject": self.subject,
            "subject_ref": self.subject_ref,
            "reason": self.reason,
            "status": self.status,
            "assignee": self.assignee,
            "screening_id": self.screening_id,
            "payment_id": self.payment_id,
            "simulated": self.simulated,
            "history": self.history or [],
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


def screen(
    session, ctx, subject: str, subject_type: str = "person", subject_ref: str = None
):
    subject = (subject or "").strip()
    if not subject:
        raise ValidationFailed("subject is required")
    result: ScreeningResult = get_provider().screen(subject, subject_type)
    rec = ScreeningRecord(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        subject=subject[:300],
        subject_type=subject_type,
        subject_ref=subject_ref,
        status=result.status,
        provider=result.provider,
        simulated=result.simulated,
        list_version=result.list_version,
        matches=[m.to_dict() for m in result.matches],
        screened_by=ctx.actor,
    )
    session.add(rec)
    session.flush()
    case = None
    if result.status == "potential_match":
        top = result.matches[0]
        case = ComplianceCase(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            kind="screening_hit",
            subject=subject[:300],
            subject_ref=subject_ref,
            screening_id=rec.id,
            simulated=result.simulated,
            reason=f"Potential {top.type} match on {top.list} ({top.name}, score {top.score:.2f})",
            history=[{"at": utcnow().isoformat(), "by": ctx.actor, "event": "opened"}],
        )
        session.add(case)
        session.flush()
    audit.record(
        session,
        ctx,
        "compliance.screened",
        "screening",
        rec.id,
        {
            "status": rec.status,
            "simulated": rec.simulated,
            "case_id": case.id if case else None,
        },
    )
    session.commit()
    return rec, case


def get_case(session, ctx, case_id) -> ComplianceCase:
    c = session.get(ComplianceCase, case_id)
    if c is None or c.organization_id != ctx.org_id or c.environment != ctx.environment:
        raise NotFound("Compliance case not found")
    return c


def list_cases(session, ctx, status=None, limit=50, offset=0):
    stmt = select(ComplianceCase).where(
        ComplianceCase.organization_id == ctx.org_id,
        ComplianceCase.environment == ctx.environment,
    )
    if status == "active":
        stmt = stmt.where(ComplianceCase.status.in_(("open", "in_review", "escalated")))
    elif status:
        stmt = stmt.where(ComplianceCase.status == status)
    return list(
        session.execute(
            stmt.order_by(ComplianceCase.created_at.desc()).limit(limit).offset(offset)
        ).scalars()
    )


def update_case(
    session, ctx, case_id, status=None, assignee=None, note=None
) -> ComplianceCase:
    c = get_case(session, ctx, case_id)
    history = list(c.history or [])
    now = utcnow().isoformat()
    if status:
        if status not in STATUSES:
            raise ValidationFailed(f"status must be one of {', '.join(STATUSES)}")
        if status not in TRANSITIONS[c.status]:
            raise Conflict(f"Case can't move from {c.status} to {status}")
        if status.startswith("closed") and not note:
            raise ValidationFailed("A note is required to close a case")
        history.append(
            {"at": now, "by": ctx.actor, "event": f"status {c.status} → {status}"}
        )
        c.status = status
    if assignee is not None:
        history.append(
            {"at": now, "by": ctx.actor, "event": f"assigned to {assignee or 'nobody'}"}
        )
        c.assignee = assignee or None
    if note:
        history.append(
            {"at": now, "by": ctx.actor, "event": "note", "note": note[:2000]}
        )
    c.history = history
    audit.record(
        session,
        ctx,
        "compliance.case_updated",
        "compliance_case",
        c.id,
        {"status": c.status, "assignee": c.assignee, "note": bool(note)},
    )
    session.commit()
    return c


def list_screenings(session, ctx, limit=50, offset=0):
    return list(
        session.execute(
            select(ScreeningRecord)
            .where(
                ScreeningRecord.organization_id == ctx.org_id,
                ScreeningRecord.environment == ctx.environment,
            )
            .order_by(ScreeningRecord.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
