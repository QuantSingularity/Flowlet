from datetime import timedelta

import pytest

from src.domain import errors, jobs
from src.domain.fraud.screen import StaticScreener
from src.domain.payments.service import PaymentService
from src.domain.workflows import engine, expr


@pytest.fixture(autouse=True)
def _static(app):
    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(5)
    )
    app.config["WORKFLOW_HTTP_ALLOWLIST"] = "hooks.example.com"
    yield
    app.config.pop("WORKFLOW_HTTP_ALLOWLIST", None)


# ---------------------------------------------------------------- expressions


def test_expression_language_is_safe_and_useful():
    scope = {
        "payment": {"amount": "1500.00", "currency": "EUR"},
        "input": {"tags": ["vip"]},
    }
    assert expr.evaluate(
        "decimal(payment.amount) > decimal('1000') and payment.currency == 'EUR'", scope
    )
    assert expr.evaluate("'vip' in input.tags", scope)
    assert expr.evaluate("missing.path == null", scope)
    for bad in (
        "__import__('os')",
        "payment.__class__",
        "(lambda: 1)()",
        "open('x')",
        "[x for x in input]",
        "2 ** 99999",
        "'a' * 100000000",
        "payment['amount']",
    ):
        with pytest.raises(errors.ValidationFailed):
            expr.evaluate(bad, scope)


# ---------------------------------------------------------------- jobs


def test_job_retry_backoff_and_dead_letter(db):
    calls = []

    @jobs.handler("test.flaky")
    def flaky(session, payload):
        calls.append(1)
        raise RuntimeError("boom")

    job = jobs.enqueue(db.session, "test.flaky", {}, max_attempts=3)
    db.session.commit()
    now = jobs.utcnow()
    jobs.run_once(db.session, now=now)
    db.session.refresh(job)
    assert job.status == "queued" and job.attempts == 1 and "boom" in job.last_error
    assert jobs.run_once(db.session, now=now) is None  # not due yet (backoff)
    jobs.run_once(db.session, now=now + timedelta(seconds=301))
    jobs.run_once(db.session, now=now + timedelta(seconds=700))
    db.session.refresh(job)
    assert job.status == "dead" and job.attempts == 3 and len(calls) == 3
    assert jobs.backoff_seconds(1) == 4 and jobs.backoff_seconds(20) == 300


def test_expired_lease_is_reclaimed(db):
    seen = []
    jobs.handler("test.ok")(lambda s, p: seen.append(p["n"]))
    job = jobs.enqueue(db.session, "test.ok", {"n": 1})
    db.session.commit()
    job.status, job.lease_until = "running", jobs.utcnow() - timedelta(seconds=1)
    db.session.commit()
    jobs.run_once(db.session)
    db.session.refresh(job)
    assert job.status == "succeeded" and seen == [1]


# ---------------------------------------------------------------- workflows


def _wf(api_client, template):
    return api_client.post("/workflows", {"template": template}).get_json()


def test_validation_reports_every_problem():
    with pytest.raises(errors.ValidationFailed) as exc:
        engine.validate_graph(
            {
                "nodes": [
                    {"id": "a", "type": "trigger"},
                    {"id": "b", "type": "payment", "config": {}},
                    {
                        "id": "c",
                        "type": "http_request",
                        "config": {"url": "http://evil.internal/x"},
                    },
                    {
                        "id": "d",
                        "type": "condition",
                        "config": {"expression": "__import__('os')"},
                    },
                ],
                "edges": [
                    {"source": "a", "target": "b"},
                    {"source": "b", "target": "a"},
                ],
            }
        )
    problems = exc.value.details["problems"]
    assert any("loops" in p for p in problems)
    assert any("max_amount" in p for p in problems)
    assert any("https" in p for p in problems)
    assert any("Node d" in p for p in problems)


def test_approval_flow_with_four_eyes(api, ledger, ctx):
    owner = api()
    a = owner.post("/wallets", {"owner_ref": "a", "currency": "EUR"}).get_json()["id"]
    b = owner.post("/wallets", {"owner_ref": "b", "currency": "EUR"}).get_json()["id"]
    owner.post(
        "/payments",
        {"type": "deposit", "wallet_id": a, "amount": "5000.00", "currency": "EUR"},
        idem="d",
    )
    wf = _wf(owner, "approve_large_transfers")
    inp = {
        "source_wallet_id": a,
        "dest_wallet_id": b,
        "amount": "1500.00",
        "currency": "EUR",
    }
    # simulate first: nothing moves
    sim = owner.post(
        f"/workflows/{wf['id']}/runs", {"mode": "simulate", "input": inp}
    ).get_json()
    assert sim["status"] == "succeeded"
    pay_step = next(s for s in sim["steps"] if s["node_id"] == "pay_big")
    assert (
        pay_step["output"]["simulated"] is True
        and pay_step["output"]["would_transfer"] == "1500.00"
    )
    assert owner.get(f"/wallets/{a}").get_json()["balance"] == "5000.00"
    # live needs publishing
    r = owner.post(f"/workflows/{wf['id']}/runs", {"mode": "live", "input": inp})
    assert r.status_code == 409
    assert owner.post(f"/workflows/{wf['id']}/publish").status_code == 201
    run = owner.post(f"/workflows/{wf['id']}/runs", {"input": inp}).get_json()
    assert run["status"] == "waiting_approval" and run["current_node"] == "approve"
    assert (
        owner.post(f"/workflow-runs/{run['id']}/approve").status_code == 403
    )  # starter can't approve
    viewer = api(role="viewer", org_id=owner.org_id, email="wv@example.test")
    assert viewer.post(f"/workflow-runs/{run['id']}/approve").status_code == 403
    fin = api(role="finance", org_id=owner.org_id, email="fin@example.test")
    done = fin.post(f"/workflow-runs/{run['id']}/approve", {"note": "ok"}).get_json()
    assert done["status"] == "succeeded"
    pay = next(s for s in done["steps"] if s["node_id"] == "pay_big")["output"]
    assert pay["status"] == "succeeded"
    assert owner.get(f"/wallets/{a}").get_json()["balance"] == "3500.00"
    trace = owner.get(f"/payments/{pay['payment_id']}/trace").get_json()
    assert trace["payment"]["metadata"]["workflow_run_id"] == run["id"]


def test_payment_node_limit_and_role(api):
    owner = api()
    a = owner.post("/wallets", {"owner_ref": "a", "currency": "EUR"}).get_json()["id"]
    b = owner.post("/wallets", {"owner_ref": "b", "currency": "EUR"}).get_json()["id"]
    wf = _wf(owner, "approve_large_transfers")
    owner.post(f"/workflows/{wf['id']}/publish")
    big = owner.post(
        f"/workflows/{wf['id']}/runs",
        {
            "mode": "simulate",
            "input": {"source_wallet_id": a, "dest_wallet_id": b, "amount": "30000.00"},
        },
    ).get_json()
    assert big["status"] == "failed" and "limit" in big["error"]
    # a risk analyst can run workflows? no: lacks workflows:run
    ra = api(role="risk_analyst", org_id=owner.org_id, email="ra@example.test")
    assert ra.post(f"/workflows/{wf['id']}/runs", {"input": {}}).status_code == 403
    # finance may run it; the transfer still goes through PaymentService, which refuses an empty wallet
    fin = api(role="finance", org_id=owner.org_id, email="fin2@example.test")
    r = fin.post(
        f"/workflows/{wf['id']}/runs",
        {"input": {"source_wallet_id": a, "dest_wallet_id": b, "amount": "10.00"}},
    ).get_json()
    assert r["status"] == "failed" and "funds" in r["error"].lower(), r["error"]


def test_event_trigger_and_http_allowlist(api, db, monkeypatch):
    sent = []
    monkeypatch.setattr(
        engine,
        "http_send",
        lambda m, u, b, timeout: sent.append((m, u, b)) or (200, "ok"),
    )
    owner = api()
    wf = _wf(owner, "failed_payment_alert")
    owner.post(f"/workflows/{wf['id']}/publish")
    w = owner.post("/wallets", {"owner_ref": "a", "currency": "EUR"}).get_json()["id"]
    failed = owner.post(
        "/payments",
        {
            "type": "deposit",
            "wallet_id": w,
            "amount": "5.00",
            "currency": "EUR",
            "metadata": {"simulate": "fail"},
        },
        idem="ff",
    ).get_json()
    assert failed["status"] == "failed"
    jobs.run_pending(db.session)
    runs = owner.get("/workflow-runs").get_json()["data"]
    assert (
        len(runs) == 1
        and runs[0]["status"] == "succeeded"
        and runs[0]["trigger"] == "payment.failed"
    )
    assert sent and sent[0][1] == "https://hooks.example.com/flowlet"
    assert runs[0]["context"]["log"][0]["message"].startswith(
        f"Payment {failed['id']} failed"
    )


def test_published_versions_are_immutable(api, db):
    owner = api()
    wf = _wf(owner, "review_queue_triage")
    v1 = owner.post(f"/workflows/{wf['id']}/publish").get_json()
    graph = owner.get(f"/workflows/{wf['id']}").get_json()["draft_graph"]
    graph["nodes"][2]["config"]["message"] = "changed"
    saved = owner.put(f"/workflows/{wf['id']}/draft", {"graph": graph}).get_json()
    assert saved["problems"] == []
    v2 = owner.post(f"/workflows/{wf['id']}/publish").get_json()
    assert v2["number"] == v1["number"] + 1
    from src.domain.workflows.models import WorkflowVersion

    old = db.session.get(WorkflowVersion, v1["id"])
    old.graph = {"nodes": [], "edges": []}
    with pytest.raises(errors.ImmutableRecord):
        db.session.flush()
    db.session.rollback()
