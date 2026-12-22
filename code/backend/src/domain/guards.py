"""ORM guards: posted ledger rows can never be updated or deleted."""

from sqlalchemy import event
from sqlalchemy.orm import Session

from .errors import ImmutableRecord
from .audit import AuditEvent
from .ledger.models import JournalEntry, Posting
from .workflows.models import WorkflowVersion

_IMMUTABLE = (JournalEntry, Posting, AuditEvent, WorkflowVersion)


@event.listens_for(Session, "before_flush")
def _block_ledger_mutation(session, flush_context, instances):
    for obj in session.deleted:
        if isinstance(obj, _IMMUTABLE):
            raise ImmutableRecord(f"{type(obj).__name__} records are append-only")
    for obj in session.dirty:
        if isinstance(obj, _IMMUTABLE) and session.is_modified(
            obj, include_collections=False
        ):
            raise ImmutableRecord(f"{type(obj).__name__} records are append-only")
