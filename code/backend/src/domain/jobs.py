"""Durable background jobs in the main database.

* ``enqueue`` writes a row inside the caller's transaction, so a job exists
  only if the change that caused it committed.
* A worker claims due jobs with a lease (``lease_until``). A job whose
  worker died becomes claimable again when the lease expires.
* Failures retry with backoff ``min(2**attempt * base, 300)`` seconds and
  become ``dead`` after ``max_attempts``; dead jobs stay visible.

Run workers with ``flask worker``. Tests call ``run_pending``.
"""

import logging
import socket
import time
import traceback
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, Optional

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    or_,
    select,
    update,
)

from ..models.database import Base
from . import new_id

logger = logging.getLogger(__name__)

_handlers: Dict[str, Callable] = {}
MAX_BACKOFF = 300
LEASE_SECONDS = 60


def utcnow():
    return datetime.now(timezone.utc)


def _aware(dt):
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String(40), primary_key=True, default=lambda: new_id("job"))
    kind = Column(String(60), nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    organization_id = Column(String(40), nullable=True, index=True)
    status = Column(
        String(20), nullable=False, default="queued"
    )  # queued|running|succeeded|dead
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=5)
    run_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    lease_until = Column(DateTime(timezone=True), nullable=True)
    locked_by = Column(String(120), nullable=True)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_jobs_due", "status", "run_at"),)

    def to_dict(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "attempts": self.attempts,
            "max_attempts": self.max_attempts,
            "run_at": _aware(self.run_at).isoformat(),
            "last_error": self.last_error,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


def handler(kind: str):
    def deco(fn):
        _handlers[kind] = fn
        return fn

    return deco


def enqueue(
    session,
    kind: str,
    payload: dict,
    run_at: Optional[datetime] = None,
    max_attempts: int = 5,
    org_id: Optional[str] = None,
) -> Job:
    job = Job(
        kind=kind,
        payload=payload,
        run_at=run_at or utcnow(),
        max_attempts=max_attempts,
        organization_id=org_id,
    )
    session.add(job)
    return job


def backoff_seconds(attempt: int, base: float = 2.0) -> float:
    return min((2**attempt) * base, MAX_BACKOFF)


def _claim(
    session, worker: str, now: datetime, org_id: Optional[str] = None
) -> Optional[Job]:
    due = or_(
        (Job.status == "queued") & (Job.run_at <= now),
        (Job.status == "running") & (Job.lease_until < now),
    )
    if org_id is not None:
        due = due & (Job.organization_id == org_id)
    for job_id in session.execute(
        select(Job.id).where(due).order_by(Job.run_at).limit(5)
    ).scalars():
        # optimistic claim: only one worker's UPDATE matches the prior state
        claimed = session.execute(
            update(Job)
            .where(Job.id == job_id, due)
            .values(
                status="running",
                locked_by=worker,
                lease_until=now + timedelta(seconds=LEASE_SECONDS),
                attempts=Job.attempts + 1,
            )
            .execution_options(synchronize_session=False)
        ).rowcount
        session.commit()
        if claimed:
            return session.get(Job, job_id)
    return None


def run_once(
    session,
    worker: Optional[str] = None,
    now: Optional[datetime] = None,
    base: float = 2.0,
    org_id: Optional[str] = None,
) -> Optional[Job]:
    """Claim and run one due job (optionally only one organization's). Returns it, or None if nothing was due."""
    worker = worker or f"{socket.gethostname()}:{id(session)}"
    now = now or utcnow()
    job = _claim(session, worker, now, org_id)
    if job is None:
        return None
    fn = _handlers.get(job.kind)
    try:
        if fn is None:
            raise LookupError(f"No handler for job kind '{job.kind}'")
        fn(session, job.payload)
        session.commit()
        job.status, job.finished_at, job.last_error = "succeeded", utcnow(), None
    except Exception as exc:
        session.rollback()
        job = session.get(Job, job.id)
        job.last_error = f"{type(exc).__name__}: {exc}"[:2000]
        logger.warning(
            "job %s (%s) attempt %s failed: %s", job.id, job.kind, job.attempts, exc
        )
        logger.debug(traceback.format_exc())
        if job.attempts >= job.max_attempts:
            job.status, job.finished_at = "dead", utcnow()
        else:
            job.status = "queued"
            job.run_at = now + timedelta(seconds=backoff_seconds(job.attempts, base))
    job.lease_until, job.locked_by = None, None
    session.commit()
    return job


def run_pending(
    session,
    limit: int = 100,
    now: Optional[datetime] = None,
    org_id: Optional[str] = None,
) -> int:
    """Run due jobs until none are left (or ``limit``). For tests and one-shot CLI use."""
    count = 0
    while count < limit and run_once(session, worker="inline", now=now, org_id=org_id):
        count += 1
    return count


def work_forever(session, poll_seconds: float = 1.0, stop=lambda: False) -> None:
    worker = f"{socket.gethostname()}:worker"
    while not stop():
        if run_once(session, worker=worker) is None:
            time.sleep(poll_seconds)


def stats(session, org_id: Optional[str] = None) -> dict:
    from sqlalchemy import func

    stmt = select(Job.status, func.count(Job.id)).group_by(Job.status)
    if org_id:
        stmt = stmt.where(Job.organization_id == org_id)
    counts = dict(session.execute(stmt).all())
    return {s: counts.get(s, 0) for s in ("queued", "running", "succeeded", "dead")}
