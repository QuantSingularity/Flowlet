import uuid

import pytest

from src.domain import errors
from src.domain.payments.state import can_transition


def test_state_machine_rejects_illegal_transitions():
    assert can_transition("created", "processing")
    assert can_transition("processing", "succeeded")
    assert not can_transition("succeeded", "processing")
    assert not can_transition("failed", "succeeded")
    assert not can_transition("refunded", "partially_refunded")


def test_sandbox_deposit_posts_journal(funded, ledger, ctx, make_service):
    a, _ = funded
    assert ledger.wallet_balance(a.id) == 100_000
    p = make_service().list(ctx, type_="deposit")[0]
    assert p.status == "succeeded" and p.external_ref.startswith("sbx_")
    trace = make_service().trace(ctx, p.id)
    assert [e["kind"] for e in trace["journal_entries"]] == ["deposit"]
    assert ledger.verify(ctx) == []


def test_pending_deposit_waits_for_provider(ledger, ctx, make_service):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="c")
    p = make_service().deposit(
        ctx, w.id, 5_000, "EUR", metadata={"simulate": "pending"}
    )
    assert p.status == "processing"
    assert ledger.wallet_balance(w.id) == 0


def test_failed_deposit_moves_no_money(ledger, ctx, make_service):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="c")
    p = make_service().deposit(ctx, w.id, 5_000, "EUR", metadata={"simulate": "fail"})
    assert p.status == "failed" and p.failure_code == "sandbox_declined"
    assert ledger.wallet_balance(w.id) == 0


def test_transfer_moves_funds(funded, ledger, ctx, make_service):
    a, b = funded
    p = make_service().transfer(ctx, a.id, b.id, 25_000, "EUR")
    assert p.status == "succeeded"
    assert ledger.wallet_balance(a.id) == 75_000
    assert ledger.wallet_balance(b.id) == 25_000


def test_transfer_insufficient_funds_creates_nothing(funded, ctx, make_service):
    a, b = funded
    svc = make_service()
    before = len(svc.list(ctx))
    with pytest.raises(errors.InsufficientFunds):
        svc.transfer(ctx, a.id, b.id, 100_001, "EUR")
    assert len(svc.list(ctx)) == before


def test_transfer_currency_mismatch(funded, ledger, ctx, make_service):
    a, _ = funded
    usd = ledger.create_wallet(ctx, "USD", owner_ref="u")
    with pytest.raises(errors.CurrencyMismatch):
        make_service().transfer(ctx, a.id, usd.id, 100, "EUR")


def test_frozen_wallet_rejected(funded, ctx, make_service, db):
    a, b = funded
    a.status = "frozen"
    db.session.commit()
    from src.domain.payments.service import WalletUnavailable

    with pytest.raises(WalletUnavailable):
        make_service().transfer(ctx, a.id, b.id, 100, "EUR")


def test_daily_limit(ledger, ctx, make_service, db):
    a = ledger.create_wallet(ctx, "EUR", owner_ref="a", daily_limit_minor=10_000)
    b = ledger.create_wallet(ctx, "EUR", owner_ref="b")
    make_service().deposit(ctx, a.id, 50_000, "EUR")
    make_service().transfer(ctx, a.id, b.id, 8_000, "EUR")
    from src.domain.payments.service import LimitExceeded

    with pytest.raises(LimitExceeded):
        make_service().transfer(ctx, a.id, b.id, 2_001, "EUR")


def test_fraud_block_moves_no_money(funded, ledger, ctx, make_service):
    a, b = funded
    p = make_service(score=90).transfer(ctx, a.id, b.id, 1_000, "EUR")
    assert p.status == "failed" and p.failure_code == "FRAUD_BLOCKED"
    assert ledger.wallet_balance(a.id) == 100_000


def test_review_holds_then_approve_releases(funded, ledger, ctx, make_service):
    a, b = funded
    p = make_service(score=55).transfer(ctx, a.id, b.id, 30_000, "EUR")
    assert p.status == "requires_review"
    assert ledger.wallet_balance(a.id) == 70_000
    assert ledger.wallet_balance(b.id) == 0
    p = make_service().decide_review(ctx, p.id, "approve")
    assert p.status == "succeeded"
    assert ledger.wallet_balance(b.id) == 30_000
    assert ledger.verify(ctx) == []


def test_review_block_reverses_hold(funded, ledger, ctx, make_service):
    a, b = funded
    p = make_service(score=55).transfer(ctx, a.id, b.id, 30_000, "EUR")
    p = make_service().decide_review(ctx, p.id, "block", "Confirmed fraud")
    assert p.status == "cancelled"
    assert ledger.wallet_balance(a.id) == 100_000
    with pytest.raises(errors.Conflict):
        make_service().decide_review(ctx, p.id, "approve")


def test_withdrawal_success_and_failure(funded, ledger, ctx, make_service):
    a, _ = funded
    ok = make_service().withdraw(ctx, a.id, 10_000, "EUR")
    assert ok.status == "succeeded"
    assert ledger.wallet_balance(a.id) == 90_000
    bad = make_service().withdraw(
        ctx, a.id, 10_000, "EUR", metadata={"simulate": "fail"}
    )
    assert bad.status == "failed"
    assert ledger.wallet_balance(a.id) == 90_000
    held = ledger.ensure_system_accounts(ctx, "EUR")["held_funds"]
    assert held.balance_minor == 0
    assert ledger.verify(ctx) == []


def test_refunds_partial_full_and_over(funded, ledger, ctx, make_service):
    a, b = funded
    svc = make_service()
    t = svc.transfer(ctx, a.id, b.id, 20_000, "EUR")
    r1 = svc.refund(ctx, t.id, 5_000)
    assert r1.status == "succeeded"
    assert svc.get(ctx, t.id).status == "partially_refunded"
    with pytest.raises(errors.ValidationFailed):
        svc.refund(ctx, t.id, 15_001)
    svc.refund(ctx, t.id)
    assert svc.get(ctx, t.id).status == "refunded"
    assert ledger.wallet_balance(a.id) == 100_000
    assert ledger.wallet_balance(b.id) == 0


def test_deposit_refund_through_provider(funded, ledger, ctx, make_service):
    a, _ = funded
    svc = make_service()
    dep = svc.list(ctx, type_="deposit")[0]
    r = svc.refund(ctx, dep.id, 40_000)
    assert r.status == "succeeded" and r.provider == "sandbox"
    assert ledger.wallet_balance(a.id) == 60_000


def test_reverse_transfer(funded, ledger, ctx, make_service):
    a, b = funded
    svc = make_service()
    t = svc.transfer(ctx, a.id, b.id, 20_000, "EUR")
    with pytest.raises(errors.ValidationFailed):
        svc.reverse(ctx, t.id, "")
    t = svc.reverse(ctx, t.id, "Sent to wrong wallet")
    assert t.status == "reversed"
    assert ledger.wallet_balance(a.id) == 100_000
    assert ledger.verify(ctx) == []


def test_tenant_isolation(funded, other_ctx, make_service):
    a, b = funded
    with pytest.raises(errors.NotFound):
        make_service().transfer(other_ctx, a.id, b.id, 100, "EUR")


# ── API ──────────────────────────────────────────────────────────────────


def _wallets(api_client, n=2):
    ids = []
    for i in range(n):
        r = api_client.post("/wallets", {"owner_ref": f"cust_{i}", "currency": "EUR"})
        assert r.status_code == 201, r.get_json()
        ids.append(r.get_json()["id"])
    return ids


def test_api_requires_idempotency_key(api, app):
    from src.domain.fraud.screen import StaticScreener
    from src.domain.payments.service import PaymentService

    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(5)
    )
    c = api()
    w, _ = _wallets(c)
    r = c.post(
        "/payments",
        {"type": "deposit", "wallet_id": w, "amount": "10.00", "currency": "EUR"},
    )
    assert r.status_code == 400
    assert r.get_json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_api_idempotent_replay_and_reuse(api, app):
    from src.domain.fraud.screen import StaticScreener
    from src.domain.payments.service import PaymentService

    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(5)
    )
    c = api()
    w, _ = _wallets(c)
    key = str(uuid.uuid4())
    body = {"type": "deposit", "wallet_id": w, "amount": "10.00", "currency": "EUR"}
    r1 = c.post("/payments", body, idem=key)
    r2 = c.post("/payments", body, idem=key)
    assert r1.status_code == r2.status_code == 201
    assert r1.get_json()["id"] == r2.get_json()["id"]
    assert r2.headers.get("Idempotent-Replayed") == "true"
    assert len(c.get("/payments").get_json()["data"]) == 1
    assert c.get(f"/wallets/{w}").get_json()["balance"] == "10.00"
    r3 = c.post("/payments", {**body, "amount": "11.00"}, idem=key)
    assert r3.status_code == 422
    assert r3.get_json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_api_money_strings_and_errors(api, app):
    from src.domain.fraud.screen import StaticScreener
    from src.domain.payments.service import PaymentService

    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(5)
    )
    c = api()
    a, b = _wallets(c)
    assert (
        c.post(
            "/payments",
            {"type": "deposit", "wallet_id": a, "amount": "100.00", "currency": "EUR"},
            idem="k1",
        ).status_code
        == 201
    )
    r = c.post(
        "/payments",
        {
            "type": "transfer",
            "source_wallet_id": a,
            "dest_wallet_id": b,
            "amount": "250.00",
            "currency": "EUR",
        },
        idem="k2",
    )
    assert (
        r.status_code == 422 and r.get_json()["error"]["code"] == "INSUFFICIENT_FUNDS"
    )
    r = c.post(
        "/payments",
        {
            "type": "transfer",
            "source_wallet_id": a,
            "dest_wallet_id": b,
            "amount": 1.5,
            "currency": "EUR",
        },
        idem="k3",
    )
    assert r.status_code == 422 and r.get_json()["error"]["code"] == "INVALID_AMOUNT"
    r = c.post(
        "/payments",
        {
            "type": "transfer",
            "source_wallet_id": a,
            "dest_wallet_id": b,
            "amount": "40.25",
            "currency": "EUR",
        },
        idem="k4",
    )
    assert r.status_code == 201
    p = r.get_json()
    assert p["amount"] == "40.25" and p["amount_minor"] == 4025
    trace = c.get(f"/payments/{p['id']}/trace").get_json()
    assert trace["journal_entries"][0]["postings"][0]["amount"] == "40.25"
    assert c.get("/ledger/verify").get_json()["ok"] is True
    tb = c.get("/ledger/trial-balance").get_json()["data"]
    assert tb == [
        {
            "currency": "EUR",
            "total_debits": "140.25",
            "total_credits": "140.25",
            "balanced": True,
        }
    ]


def test_api_rejects_missing_and_foreign_org(api, client):
    c = api()
    assert client.get("/api/v2/payments").status_code == 401
    r = client.get(
        "/api/v2/payments",
        headers={
            "Authorization": f"Bearer {c.token}",
            "X-Flowlet-Org": "org_doesnotexist",
        },
    )
    assert r.status_code == 404
