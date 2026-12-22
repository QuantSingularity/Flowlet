import pytest

from src.domain import errors
from src.domain.fraud import decisions, governance
from src.domain.fraud.screen import DefaultScreener, StaticScreener
from src.domain.payments.service import PaymentService


@pytest.fixture
def rules_service(db):
    return PaymentService(db.session, screener=DefaultScreener(use_ml=False))


def test_every_screened_payment_has_explained_decision(funded, ctx, db, make_service):
    a, b = funded
    p = make_service().transfer(ctx, a.id, b.id, 1_000, "EUR")
    d = decisions.decision_for_payment(db.session, ctx, p.id)
    assert d is not None and d.band == "allow" and d.outcome == "auto_allowed"
    assert d.model_version == "static" and d.explanation


def test_rules_only_mode_is_labelled(ledger, ctx, db, rules_service):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="c")
    p = rules_service.deposit(ctx, w.id, 1_000, "EUR")
    d = decisions.decision_for_payment(db.session, ctx, p.id)
    assert d.model_version == "rules-only" and d.mode == "rules_only"


def test_new_device_and_shared_device_raise_score(ledger, ctx, db, rules_service):
    a = ledger.create_wallet(ctx, "EUR", owner_ref="alice")
    b = ledger.create_wallet(ctx, "EUR", owner_ref="bob")
    c = ledger.create_wallet(ctx, "EUR", owner_ref="carol")
    for w in (a, b, c):
        rules_service.deposit(
            ctx,
            w.id,
            100_000,
            "EUR",
            signals={"device_id": f"phone-{w.owner_ref}", "ip": "10.0.0.1"},
        )
    base = rules_service.transfer(
        ctx,
        a.id,
        b.id,
        1_000,
        "EUR",
        signals={"device_id": "phone-alice", "ip": "10.0.0.1"},
    )
    assert base.risk_score == 0
    new_dev = rules_service.transfer(
        ctx,
        a.id,
        b.id,
        1_000,
        "EUR",
        signals={"device_id": "laptop-x", "ip": "10.0.0.9"},
    )
    d = decisions.decision_for_payment(db.session, ctx, new_dev.id)
    codes = {r["code"] for r in d.rules}
    assert {"new_device", "new_ip"} <= codes and new_dev.risk_score >= 30
    # bob and carol now reuse alice's device -> shared device signal
    rules_service.transfer(
        ctx, b.id, c.id, 500, "EUR", signals={"device_id": "phone-alice"}
    )
    shared = rules_service.transfer(
        ctx, c.id, a.id, 500, "EUR", signals={"device_id": "phone-alice"}
    )
    d = decisions.decision_for_payment(db.session, ctx, shared.id)
    assert d.features["device_shared_owners"] >= 3
    assert "device_shared" in {r["code"] for r in d.rules}


def test_case_graph_links_shared_device(ledger, ctx, db, rules_service, api):
    from src.domain.fraud.graph import build_case_graph

    a = ledger.create_wallet(ctx, "EUR", owner_ref="alice")
    b = ledger.create_wallet(ctx, "EUR", owner_ref="bob")
    rules_service.deposit(ctx, a.id, 10_000, "EUR", signals={"device_id": "dev1"})
    p = rules_service.deposit(ctx, b.id, 10_000, "EUR", signals={"device_id": "dev1"})
    graph = build_case_graph(db.session, ctx, p)
    types = {n["type"] for n in graph["nodes"]}
    assert {"payment", "wallet", "customer", "device"} <= types
    assert graph["summary"]["shared_devices"] == 1


def test_case_decisions_and_audit(funded, ctx, db, make_service, ledger):
    a, b = funded
    p = make_service(score=60).transfer(ctx, a.id, b.id, 2_000, "EUR")
    d = decisions.decision_for_payment(db.session, ctx, p.id)
    assert d.status == "open"
    with pytest.raises(errors.ValidationFailed):
        decisions.decide(db.session, ctx, p.id, "explode")
    decisions.decide(db.session, ctx, p.id, "escalate", note="Needs senior review")
    d = decisions.decide(
        db.session, ctx, p.id, "block", note="Account takeover confirmed"
    )
    assert (
        d.status == "closed" and d.outcome == "blocked" and d.label == "confirmed_fraud"
    )
    assert "Account takeover" in d.note
    assert ledger.wallet_balance(a.id) == 100_000
    with pytest.raises(errors.Conflict):
        decisions.decide(db.session, ctx, p.id, "approve")
    from src.domain.audit import query

    actions = [e.action for e in query(db.session, ctx)]
    assert "fraud.case_block" in actions and "fraud.case_escalate" in actions


def test_stats_from_real_rows(funded, ctx, db, make_service):
    a, b = funded
    ok = make_service(score=60).transfer(ctx, a.id, b.id, 100, "EUR")
    bad = make_service(score=60).transfer(ctx, a.id, b.id, 100, "EUR")
    make_service(score=90).transfer(ctx, a.id, b.id, 100, "EUR")
    decisions.decide(db.session, ctx, ok.id, "approve")
    decisions.decide(db.session, ctx, bad.id, "block")
    s = decisions.stats(db.session, ctx)
    assert s["by_band"] == {"allow": 1, "review": 2, "block": 1}
    assert s["confirmed_fraud"] == 1 and s["false_positives"] == 1
    assert s["false_positive_rate"] == 0.5
    assert s["open_cases"] == 0


def test_model_release_requires_report_and_separate_approver(db):
    rel = governance.register_candidate(
        db.session, "fraud_ensemble", "v-test-1", "alice"
    )
    with pytest.raises(errors.ValidationFailed):
        governance.approve(db.session, rel.id, "bob")
    report = {
        "dataset_version": "ds-2026-12",
        "dataset_kind": "labelled_production",
        "baseline": "rules-only",
        "metrics": {"precision": 0.81, "recall": 0.64, "pr_auc": 0.71},
    }
    with pytest.raises(errors.Forbidden):
        governance.approve(db.session, rel.id, "alice", report)
    with pytest.raises(errors.Conflict):
        governance.activate(db.session, rel.id)
    governance.approve(db.session, rel.id, "bob", report)

    class FakeRegistry:
        promoted = None

        def promote(self, name, version):
            self.promoted = (name, version)

    reg = FakeRegistry()
    rel = governance.activate(db.session, rel.id, registry=reg)
    assert rel.status == "active" and reg.promoted == ("fraud_ensemble", "v-test-1")


def test_fraud_api(api, app):
    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(60)
    )
    c = api()
    a = c.post("/wallets", {"owner_ref": "a", "currency": "EUR"}).get_json()["id"]
    dep = c.post(
        "/payments",
        {"type": "deposit", "wallet_id": a, "amount": "10.00", "currency": "EUR"},
        idem="f1",
    ).get_json()
    assert dep["status"] == "requires_review"
    alerts = c.get("/fraud/alerts?status=open").get_json()["data"]
    assert alerts[0]["payment_id"] == dep["id"]
    case = c.get(f"/fraud/cases/{dep['id']}").get_json()
    assert case["decision"]["band"] == "review" and case["graph"]["nodes"]
    r = c.post(
        f"/fraud/cases/{dep['id']}/decide",
        {"action": "approve", "note": "Known customer"},
    )
    assert r.status_code == 200 and r.get_json()["outcome"] == "approved"
    assert c.get(f"/payments/{dep['id']}").get_json()["status"] == "succeeded"
    stats = c.get("/fraud/stats").get_json()
    assert stats["screened"] == 1 and stats["false_positives"] == 1
    trace = c.get(f"/payments/{dep['id']}/trace").get_json()
    assert trace["fraud_decision"]["score"] == 60


class _StubAlert:
    def __init__(self, score):
        self.risk_score, self.model_version, self.explanation = score, "stub-1", ""
        self.metadata = {"mode": "model"}


class _StubFraud:
    model_ready = True

    def __init__(self, score, source):
        self.score, self._last_training, self.seen = (
            score,
            {"training_source": source},
            [],
        )

    def detect(self, txn, _ctx, record=False):
        self.seen.append(txn)
        return _StubAlert(self.score)


def _ml_screen(monkeypatch, db, ctx, ledger, fraud):
    import src.services.ml_gateway as gw

    monkeypatch.setattr(gw, "ml_enabled", lambda: True)
    monkeypatch.setattr(gw, "get_ml", lambda: type("ML", (), {"fraud": fraud})())
    w = ledger.create_wallet(ctx, "EUR", "cust_ml")
    svc = PaymentService(db.session, screener=DefaultScreener())
    return svc.deposit(ctx, w.id, 250_000, "EUR")


def test_model_gets_major_units_and_synthetic_model_cannot_block_alone(
    monkeypatch, db, ctx, ledger
):
    fraud = _StubFraud(0.99, "synthetic")
    p = _ml_screen(monkeypatch, db, ctx, ledger, fraud)
    assert fraud.seen[0]["amount"] == "2500.00"
    assert p.status == "requires_review" and p.risk_score == 74


def test_supplied_model_can_block(monkeypatch, db, ctx, ledger):
    p = _ml_screen(monkeypatch, db, ctx, ledger, _StubFraud(0.99, "supplied"))
    assert p.status == "failed" and p.failure_code == "FRAUD_BLOCKED"
