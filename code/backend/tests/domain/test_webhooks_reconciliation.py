import hashlib
import hmac
import json
import time

import pytest

from src.domain.providers.base import ProviderResult
from src.domain.providers.events import ProviderEvent, process_event
from src.domain.providers.sandbox import SandboxProvider
from src.domain.reconciliation.service import ReconciliationService

SECRET = "whsec_test_secret"


def _sig(payload: bytes, secret=SECRET, ts=None):
    ts = int(time.time()) if ts is None else ts
    mac = hmac.new(
        secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256
    ).hexdigest()
    return f"t={ts},v1={mac}"


@pytest.fixture
def pending_deposit(ledger, ctx, make_service):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="c")
    p = make_service().deposit(
        ctx, w.id, 12_345, "EUR", metadata={"simulate": "pending"}
    )
    assert p.status == "processing"
    return w, p


def _stripe_event(payment, etype="payment_intent.succeeded", evt_id="evt_1"):
    return {
        "id": evt_id,
        "type": etype,
        "data": {
            "object": {
                "id": payment.external_ref,
                "status": (
                    "succeeded" if "succeeded" in etype else "requires_payment_method"
                ),
                "amount": payment.amount_minor,
                "currency": payment.currency.lower(),
                "metadata": {"flowlet_payment_id": payment.id},
            }
        },
    }


def test_stripe_signature_valid_duplicate_and_bad(
    app, client, pending_deposit, ledger, db
):
    app.config["STRIPE_WEBHOOK_SECRET"] = SECRET
    w, p = pending_deposit
    p.provider = "stripe"
    db.session.commit()
    payload = json.dumps(_stripe_event(p)).encode()
    r = client.post(
        "/api/v2/webhooks/stripe",
        data=payload,
        headers={"Stripe-Signature": _sig(payload), "Content-Type": "application/json"},
    )
    assert r.status_code == 200 and r.get_json()["status"] == "applied"
    assert ledger.wallet_balance(w.id) == 12_345
    r = client.post(
        "/api/v2/webhooks/stripe",
        data=payload,
        headers={"Stripe-Signature": _sig(payload), "Content-Type": "application/json"},
    )
    assert r.status_code == 200
    assert ledger.wallet_balance(w.id) == 12_345
    assert db.session.query(ProviderEvent).count() == 1
    r = client.post(
        "/api/v2/webhooks/stripe",
        data=payload,
        headers={
            "Stripe-Signature": _sig(payload, secret="wrong"),
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 401 and r.get_json()["error"]["code"] == "BAD_SIGNATURE"
    old = _sig(payload, ts=int(time.time()) - 3600)
    assert (
        client.post(
            "/api/v2/webhooks/stripe", data=payload, headers={"Stripe-Signature": old}
        ).status_code
        == 401
    )


def test_out_of_order_event_is_ignored(db, pending_deposit, ctx, ledger):
    w, p = pending_deposit
    ok = ProviderResult(status="succeeded", external_ref=p.external_ref)
    bad = ProviderResult(status="failed", external_ref=p.external_ref)
    assert (
        process_event(db.session, "sandbox", "e1", "op", ok, p.id, {}).status
        == "applied"
    )
    ev = process_event(db.session, "sandbox", "e2", "op", bad, p.id, {})
    assert ev.status == "ignored"
    db.session.refresh(p)
    assert p.status == "succeeded"
    assert any(e.kind == "ignored" for e in p.events)
    assert ledger.wallet_balance(w.id) == 12_345


def test_unknown_payment_event_is_stored_unmatched_then_reconciled(
    db, pending_deposit, ctx, ledger
):
    w, p = pending_deposit
    ref = p.external_ref
    p.external_ref = (
        None  # simulate: provider responded, but we never stored its reference
    )
    db.session.commit()
    ev = process_event(
        db.session,
        "sandbox",
        "e9",
        "op",
        ProviderResult(status="succeeded", external_ref=ref),
        None,
        {},
    )
    assert ev.status == "unmatched"
    SandboxProvider.settle(db.session, ref, "succeeded")
    db.session.commit()
    run = ReconciliationService(db.session).run(ctx, "sandbox")
    db.session.refresh(p)
    assert p.status == "succeeded" and p.external_ref == ref
    assert ledger.wallet_balance(w.id) == 12_345
    assert run.summary["counts"].get("resolved_stuck") == 1


def test_reconciliation_resolves_stuck_processing(db, pending_deposit, ctx, ledger):
    w, p = pending_deposit
    SandboxProvider.settle(
        db.session, p.external_ref, "succeeded"
    )  # provider settled, webhook lost
    db.session.commit()
    run = ReconciliationService(db.session).run(ctx, "sandbox")
    db.session.refresh(p)
    assert p.status == "succeeded"
    assert run.summary["counts"]["resolved_stuck"] == 1
    assert ledger.verify(ctx) == []


def test_reconciliation_flags_mismatch_and_missing(db, ledger, ctx, make_service):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="c")
    make_service().deposit(
        ctx, w.id, 10_000, "EUR", metadata={"simulate_amount_minor": 9_000}
    )
    gone = make_service().deposit(ctx, w.id, 5_000, "EUR")
    from src.domain.providers.sandbox import SandboxOperation

    db.session.query(SandboxOperation).filter_by(id=gone.external_ref).delete()
    db.session.commit()
    svc = ReconciliationService(db.session)
    run = svc.run(ctx, "sandbox")
    kinds = run.summary["counts"]
    assert kinds["amount_mismatch"] == 1 and kinds["missing_at_provider"] == 1
    assert run.summary["needs_attention"] == 2
    _, items = svc.get_run(ctx, run.id)
    item = next(i for i in items if i.kind == "amount_mismatch")
    assert item.internal_amount_minor == 10_000 and item.provider_amount_minor == 9_000
    with pytest.raises(Exception):
        svc.resolve_item(ctx, item.id, "")
    assert (
        svc.resolve_item(
            ctx, item.id, "Provider fee withheld; booked separately"
        ).resolution
        == "resolved"
    )


def test_api_sandbox_settle_and_recon_routes(api, app):
    from src.domain.fraud.screen import StaticScreener
    from src.domain.payments.service import PaymentService

    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(5)
    )
    c = api()
    w = c.post("/wallets", {"owner_ref": "c", "currency": "EUR"}).get_json()["id"]
    p = c.post(
        "/payments",
        {
            "type": "deposit",
            "wallet_id": w,
            "amount": "50.00",
            "currency": "EUR",
            "metadata": {"simulate": "pending"},
        },
        idem="d1",
    ).get_json()
    assert p["status"] == "processing"
    r = c.post("/sandbox/settle", {"payment_id": p["id"], "status": "succeeded"})
    assert r.status_code == 200 and r.get_json()["payment"]["status"] == "succeeded"
    trace = c.get(f"/payments/{p['id']}/trace").get_json()
    assert trace["provider_events"][0]["status"] == "applied"
    run = c.post("/reconciliation/runs", {"provider": "sandbox"})
    assert run.status_code == 201
    detail = c.get(f"/reconciliation/runs/{run.get_json()['id']}").get_json()
    assert detail["summary"]["counts"] == {"matched": 1}
    assert detail["items"] == []  # only differences by default
    full = c.get(
        f"/reconciliation/runs/{run.get_json()['id']}?include_matched=true"
    ).get_json()
    assert [i["kind"] for i in full["items"]] == ["matched"]


def test_unconfigured_stripe_is_rejected(api, app):
    from src.domain.fraud.screen import StaticScreener
    from src.domain.payments.service import PaymentService

    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(5)
    )
    c = api()
    w = c.post("/wallets", {"owner_ref": "c", "currency": "EUR"}).get_json()["id"]
    r = c.post(
        "/payments",
        {
            "type": "deposit",
            "wallet_id": w,
            "amount": "5.00",
            "currency": "EUR",
            "provider": "stripe",
        },
        idem="s1",
    )
    assert (
        r.status_code == 422
        and r.get_json()["error"]["code"] == "PROVIDER_NOT_CONFIGURED"
    )
