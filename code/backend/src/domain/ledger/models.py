"""Double-entry ledger: chart of accounts, journal entries, postings, wallets.

The journal (``journal_entries`` + ``postings``) is the source of truth.
``LedgerAccount.balance_minor`` is a cached projection maintained by
``LedgerService.post`` in the same transaction; ``LedgerService.verify``
proves it equals the sum of postings.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from ...models.database import Base
from .. import new_id
from ..money import from_minor

ACCOUNT_TYPES = ("asset", "liability", "equity", "revenue", "expense")
DEBIT_NORMAL = ("asset", "expense")


def utcnow():
    return datetime.now(timezone.utc)


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"

    id = Column(String(40), primary_key=True, default=lambda: new_id("la"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    code = Column(String(60), nullable=False)
    name = Column(String(200), nullable=False)
    type = Column(String(20), nullable=False)
    currency = Column(String(3), nullable=False)
    system_key = Column(String(40), nullable=True)
    balance_minor = Column(BigInteger, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "environment",
            "code",
            "currency",
            name="uq_ledger_account_code",
        ),
        CheckConstraint(f"type IN {ACCOUNT_TYPES}", name="ck_ledger_account_type"),
    )

    @property
    def debit_normal(self) -> bool:
        return self.type in DEBIT_NORMAL

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "type": self.type,
            "currency": self.currency,
            "system_key": self.system_key,
            "balance": from_minor(self.balance_minor, self.currency),
            "balance_minor": self.balance_minor,
        }


class Wallet(Base):
    """A customer wallet: a liability ledger account plus status and limits."""

    __tablename__ = "wallets"

    id = Column(String(40), primary_key=True, default=lambda: new_id("wal"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    owner_ref = Column(String(120), nullable=False, index=True)
    label = Column(String(120), nullable=True)
    currency = Column(String(3), nullable=False)
    status = Column(
        String(20), nullable=False, default="active"
    )  # active|frozen|closed
    ledger_account_id = Column(
        String(40), ForeignKey("ledger_accounts.id"), nullable=False, unique=True
    )
    daily_limit_minor = Column(BigInteger, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    ledger_account = relationship("LedgerAccount", lazy="joined")

    @property
    def balance_minor(self) -> int:
        return self.ledger_account.balance_minor

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "owner_ref": self.owner_ref,
            "label": self.label,
            "currency": self.currency,
            "status": self.status,
            "environment": self.environment,
            "balance": from_minor(self.balance_minor, self.currency),
            "balance_minor": self.balance_minor,
            "ledger_account_id": self.ledger_account_id,
            "daily_limit": (
                from_minor(self.daily_limit_minor, self.currency)
                if self.daily_limit_minor is not None
                else None
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class JournalEntry(Base):
    __tablename__ = "journal_entries"

    id = Column(String(40), primary_key=True, default=lambda: new_id("je"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    kind = Column(String(40), nullable=False)
    reference = Column(String(120), nullable=True)
    payment_id = Column(String(40), nullable=True, index=True)
    reverses_id = Column(
        String(40), ForeignKey("journal_entries.id"), nullable=True, unique=True
    )
    memo = Column(Text, nullable=True)
    created_by = Column(String(120), nullable=True)
    posted_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    postings = relationship(
        "Posting", back_populates="entry", lazy="selectin", order_by="Posting.seq"
    )

    __table_args__ = (
        Index(
            "ix_journal_org_env_posted", "organization_id", "environment", "posted_at"
        ),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "reference": self.reference,
            "payment_id": self.payment_id,
            "reverses_id": self.reverses_id,
            "memo": self.memo,
            "created_by": self.created_by,
            "posted_at": self.posted_at.isoformat() if self.posted_at else None,
            "postings": [p.to_dict() for p in self.postings],
        }


class Posting(Base):
    __tablename__ = "postings"

    id = Column(String(40), primary_key=True, default=lambda: new_id("pst"))
    entry_id = Column(
        String(40), ForeignKey("journal_entries.id"), nullable=False, index=True
    )
    seq = Column(BigInteger, nullable=False, default=0)
    organization_id = Column(String(40), nullable=False)
    environment = Column(String(10), nullable=False)
    ledger_account_id = Column(
        String(40), ForeignKey("ledger_accounts.id"), nullable=False, index=True
    )
    direction = Column(String(6), nullable=False)
    amount_minor = Column(BigInteger, nullable=False)
    currency = Column(String(3), nullable=False)

    entry = relationship("JournalEntry", back_populates="postings")
    ledger_account = relationship("LedgerAccount", lazy="joined")

    __table_args__ = (
        CheckConstraint("amount_minor > 0", name="ck_posting_positive"),
        CheckConstraint(
            "direction IN ('debit', 'credit')", name="ck_posting_direction"
        ),
    )

    def to_dict(self) -> dict:
        return {
            "ledger_account_id": self.ledger_account_id,
            "account_code": self.ledger_account.code if self.ledger_account else None,
            "account_name": self.ledger_account.name if self.ledger_account else None,
            "direction": self.direction,
            "amount": from_minor(self.amount_minor, self.currency),
            "amount_minor": self.amount_minor,
            "currency": self.currency,
        }
