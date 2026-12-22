from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from src.domain.demo import DEMO_ACCOUNTS, ensure_demo
from src.domain.ledger.models import JournalEntry
from src.domain.ledger.service import LedgerService
from src.domain.payments.models import Payment
from src.domain.tenancy.context import RequestContext


def _utc(d):
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def test_demo_workspace_has_realistic_history_and_working_logins(db, client):
    from src.domain.developers import webhooks
    from src.domain.reconciliation.service import ReconciliationRun

    real_post = webhooks.http_post
    demo = ensure_demo(db.session, days=6, people=14)
    org = demo["org"]
    # The in-process stand-in receiver is only used while seeding.
    assert webhooks.http_post is real_post and webhooks._allow_private() is False
    runs = db.session.execute(
        select(func.count())
        .select_from(ReconciliationRun)
        .where(ReconciliationRun.organization_id == org)
    ).scalar()
    assert runs >= 5  # nightly reconciliation
    pays = (
        db.session.execute(select(Payment).where(Payment.organization_id == org))
        .scalars()
        .all()
    )
    assert len(pays) > 40
    statuses = {p.status for p in pays}
    assert {"succeeded", "failed", "requires_review", "processing"} <= statuses
    assert {"deposit", "transfer", "withdrawal"} <= {p.type for p in pays}
    now = datetime.now(timezone.utc)
    days = {_utc(p.created_at).date() for p in pays}
    assert len(days) >= 5  # spread over the window, not all "just now"
    assert all(_utc(p.created_at) <= now + timedelta(seconds=5) for p in pays)
    assert min(_utc(p.created_at) for p in pays) < now - timedelta(days=4)
    # Journal entries carry the same past time as their payment.
    sample = next(p for p in pays if p.type == "transfer" and p.status == "succeeded")
    entry = (
        db.session.execute(
            select(JournalEntry).where(JournalEntry.payment_id == sample.id)
        )
        .scalars()
        .first()
    )
    assert abs((_utc(entry.posted_at) - _utc(sample.created_at)).total_seconds()) < 60
    ctx = RequestContext(
        org_id=org,
        environment="sandbox",
        actor_type="system",
        actor_id="t",
        role="owner",
    )
    assert LedgerService(db.session).verify(ctx) == []
    live = db.session.execute(
        select(func.count())
        .select_from(Payment)
        .where(Payment.organization_id == org, Payment.environment == "live")
    ).scalar()
    assert live == 0

    again = ensure_demo(db.session, days=6, people=14)
    assert again["org"] == demo["org"] and again["skipped"] is True

    for acct in DEMO_ACCOUNTS:
        r = client.post(
            "/api/v1/auth/login",
            json={"email": acct["email"], "password": acct["password"]},
        )
        assert r.status_code == 200, r.get_json()
        token = r.get_json()["access_token"]
        orgs = client.get(
            "/api/v2/orgs", headers={"Authorization": f"Bearer {token}"}
        ).get_json()["data"]
        assert [o["id"] for o in orgs] == [demo["org"]]


def test_fresh_demo_retires_the_old_workspace(db, client):
    from src.domain.demo import retire_demo_workspace

    old = ensure_demo(db.session, with_data=False)["org"]
    assert retire_demo_workspace(db.session) is True
    new = ensure_demo(db.session, with_data=False)["org"]
    assert new != old
    acct = DEMO_ACCOUNTS[0]
    r = client.post(
        "/api/v1/auth/login",
        json={"email": acct["email"], "password": acct["password"]},
    )
    token = r.get_json()["access_token"]
    orgs = client.get(
        "/api/v2/orgs", headers={"Authorization": f"Bearer {token}"}
    ).get_json()["data"]
    assert [o["id"] for o in orgs] == [new]


def test_demo_accounts_endpoint_is_gated(app, client, db):
    assert client.get("/api/v1/auth/demo-accounts").status_code == 404
    app.config["DEMO_ACCOUNTS_ENABLED"] = True
    assert client.get("/api/v1/auth/demo-accounts").get_json() == {"accounts": []}
    ensure_demo(db.session, with_data=False)
    listed = client.get("/api/v1/auth/demo-accounts").get_json()["accounts"]
    assert [a["email"] for a in listed] == [a["email"] for a in DEMO_ACCOUNTS]


def test_production_refuses_demo_accounts(monkeypatch):
    from src.config.settings import ProductionConfig

    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("JWT_SECRET_KEY", "y" * 40)
    monkeypatch.setenv("FLOWLET_DEMO_ACCOUNTS", "true")
    with pytest.raises(ValueError, match="FLOWLET_DEMO_ACCOUNTS"):
        ProductionConfig.validate_config()
    assert ProductionConfig.DEMO_ACCOUNTS_ENABLED is False
