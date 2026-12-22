import json
from datetime import timedelta


from src.domain import jobs
from src.domain.developers import webhooks as wh


def test_outbound_webhooks_signed_retried_replayed(api, db, app, monkeypatch):
    app.config["WEBHOOK_ALLOW_PRIVATE_TARGETS"] = True
    attempts = []
    responses = iter([500, 200, 200])

    def fake_post(url, body, headers, timeout):
        attempts.append((url, body, headers))
        return next(responses), "x"

    monkeypatch.setattr(wh, "http_post", fake_post)
    dev = api()
    created = dev.post(
        "/webhook-endpoints",
        {"url": "http://localhost:9999/hook", "event_types": ["payment.succeeded"]},
    )
    assert created.status_code == 201
    ep = created.get_json()
    secret = ep["secret"]
    assert "secret" not in dev.get(f"/webhook-endpoints/{ep['id']}").get_json()
    w = dev.post("/wallets", {"owner_ref": "a", "currency": "EUR"}).get_json()["id"]
    dev.post(
        "/payments",
        {"type": "deposit", "wallet_id": w, "amount": "5.00", "currency": "EUR"},
        idem="w1",
    )
    jobs.run_pending(db.session)
    deliveries = dev.get("/webhook-deliveries").get_json()["data"]
    assert (
        len(deliveries) == 1 and deliveries[0]["status"] == "failed"
    )  # only payment.succeeded subscribed
    # retry after backoff
    jobs.run_pending(db.session, now=jobs.utcnow() + timedelta(seconds=10))
    d = dev.get("/webhook-deliveries").get_json()["data"][0]
    assert d["status"] == "succeeded" and d["attempts"] == 2
    url, body, headers = attempts[-1]
    ts = headers["Flowlet-Signature"].split(",")[0][2:]
    assert headers["Flowlet-Signature"] == wh.sign(secret, body, int(ts))
    assert json.loads(body)["type"] == "payment.succeeded"
    # replay creates a new delivery of the same event
    rep = dev.post(f"/webhook-deliveries/{d['id']}/replay").get_json()
    jobs.run_pending(db.session)
    assert dev.get("/webhook-deliveries").get_json()["data"][0]["id"] == rep["id"]
    assert len(attempts) == 3
    app.config.pop("WEBHOOK_ALLOW_PRIVATE_TARGETS")


def test_webhook_url_rules(api):
    dev = api()
    assert (
        dev.post("/webhook-endpoints", {"url": "http://127.0.0.1/x"}).status_code == 422
    )
    assert (
        dev.post("/webhook-endpoints", {"url": "ftp://example.com"}).status_code == 422
    )
    assert (
        dev.post(
            "/webhook-endpoints",
            {"url": "https://example.com/x", "event_types": ["nope"]},
        ).status_code
        == 422
    )


def test_usage_openapi_and_health(api, client):
    dev = api()
    dev.get("/wallets")
    dev.get("/wallets/missing")
    usage = dev.get("/usage").get_json()
    assert usage["total_requests"] >= 2 and usage["total_errors"] >= 1
    spec = client.get("/api/v2/openapi.json").get_json()
    assert spec["openapi"] == "3.1.0"
    op = spec["paths"]["/payments"]["post"]
    assert op["x-flowlet-permission"] == "payments:create"
    assert any(p["name"] == "Idempotency-Key" for p in op["parameters"])
    assert client.get("/api/v2/system/health").get_json()["database"] == "ok"
    status = dev.get("/system/status").get_json()
    assert (
        status["ledger"]["ok"] is True
        and status["providers"]["sandbox"]["simulated"] is True
    )


def test_run_pending_can_be_limited_to_one_organization(db):
    ran = []
    jobs.handler("test.record")(lambda session, payload: ran.append(payload["org"]))
    jobs.enqueue(db.session, "test.record", {"org": "a"}, org_id="org_a")
    jobs.enqueue(db.session, "test.record", {"org": "b"}, org_id="org_b")
    db.session.commit()
    assert jobs.run_pending(db.session, org_id="org_a") == 1
    assert ran == ["a"]
    assert jobs.run_pending(db.session) == 1
    assert ran == ["a", "b"]
