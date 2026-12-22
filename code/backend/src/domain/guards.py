"""ORM guards: posted ledger rows can never be updated or deleted."""

from sqlalchemy import event
from sqlalchemy.orm import Session

from .errors import ImmutableRecord
from .ledger.models import JournalEntry, Posting

_IMMUTABLE = (JournalEntry, Posting)


@event.listens_for(Session, "before_flush")
def _block_ledger_mutation(session, flush_context, instances):
    for obj in session.deleted:
        if isinstance(obj, _IMMUTABLE):
            raise ImmutableRecord("Posted ledger records cannot be deleted; post a reversal")
    for obj in session.dirty:
        if isinstance(obj, _IMMUTABLE) and session.is_modified(obj, include_collections=False):
            raise ImmutableRecord("Posted ledger records cannot be changed; post a reversal")
