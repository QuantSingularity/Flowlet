from sqlalchemy import select

from src.domain.ledger.service import LedgerService
from src.domain.payments.models import Payment
from src.domain.seed import seed_sandbox


def test_seed_creates_balanced_sandbox_data_once(db, org, ctx):
    out = seed_sandbox(db.session, org.id)
    assert out["wallets"] == 6 and out["payments"] >= 8
    statuses = set(
        db.session.execute(
            select(Payment.status).where(Payment.organization_id == org.id)
        ).scalars()
    )
    assert {"succeeded", "failed"} <= statuses
    assert LedgerService(db.session).verify(ctx) == []
    live = db.session.execute(
        select(Payment).where(
            Payment.organization_id == org.id, Payment.environment == "live"
        )
    ).first()
    assert live is None
    assert seed_sandbox(db.session, org.id)["skipped"] is True
