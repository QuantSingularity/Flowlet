import re

import pytest

from src.domain.tenancy.permissions import PERMISSIONS, ROLES, role_has


@pytest.fixture(autouse=True)
def _static_screener(app):
    from src.domain.fraud.screen import StaticScreener
    from src.domain.payments.service import PaymentService

    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(5)
    )


def test_permission_matrix():
    assert set(ROLES["owner"]) == set(PERMISSIONS)
    assert not role_has("viewer", "payments:create")
    assert role_has("risk_analyst", "fraud:decide")
    assert not role_has("risk_analyst", "payments:refund")
    assert role_has("finance", "payments:refund")
    assert not role_has("developer", "org:manage")
    with pytest.raises(ValueError):
        role_has("owner", "made:up")


def _seed(c):
    a = c.post("/wallets", {"owner_ref": "a", "currency": "EUR"}).get_json()["id"]
    b = c.post("/wallets", {"owner_ref": "b", "currency": "EUR"}).get_json()["id"]
    dep = c.post(
        "/payments",
        {"type": "deposit", "wallet_id": a, "amount": "100.00", "currency": "EUR"},
        idem="seed-dep",
    ).get_json()
    tr = c.post(
        "/payments",
        {
            "type": "transfer",
            "source_wallet_id": a,
            "dest_wallet_id": b,
            "amount": "10.00",
            "currency": "EUR",
        },
        idem="seed-tr",
    ).get_json()
    run = c.post("/reconciliation/runs", {}).get_json()
    key = c.post("/api-keys", {"name": "server"}).get_json()
    entry = c.get(f"/payments/{tr['id']}/trace").get_json()["journal_entries"][0]["id"]
    return {
        "wallet_id": a,
        "payment_id": tr["id"],
        "deposit_id": dep["id"],
        "run_id": run["id"],
        "key_id": key["id"],
        "entry_id": entry,
    }


def test_role_enforcement(api):
    owner = api()
    ids = _seed(owner)
    viewer = api(role="viewer", org_id=owner.org_id, email="viewer@example.test")
    assert viewer.get("/payments").status_code == 200
    r = viewer.post(
        "/payments",
        {
            "type": "transfer",
            "source_wallet_id": ids["wallet_id"],
            "dest_wallet_id": ids["wallet_id"],
            "amount": "1.00",
            "currency": "EUR",
        },
        idem="v1",
    )
    assert r.status_code == 403 and r.get_json()["error"]["code"] == "FORBIDDEN"
    analyst = api(role="risk_analyst", org_id=owner.org_id, email="risk@example.test")
    assert (
        analyst.post(f"/payments/{ids['payment_id']}/refund", {}, idem="r1").status_code
        == 403
    )
    assert analyst.get("/audit").status_code == 200
    assert viewer.get("/audit").status_code == 403
    assert (
        viewer.post(
            "/orgs/members", {"email": "x@example.test", "role": "viewer"}
        ).status_code
        == 403
    )


def test_api_keys_lifecycle_and_sandbox_scope(api, client, db):
    owner = api()
    created = owner.post("/api-keys", {"name": "backend", "role": "finance"})
    assert created.status_code == 201
    key = created.get_json()
    secret = key["secret"]
    assert secret.startswith("fl_test_") and key["prefix"] == secret[:16]
    listed = owner.get("/api-keys").get_json()["data"]
    assert "secret" not in listed[0] and "secret_hash" not in listed[0]
    h = {"Authorization": f"Bearer {secret}"}
    assert client.get("/api/v2/wallets", headers=h).status_code == 200
    # headers cannot widen a key's scope
    r = client.get(
        "/api/v2/orgs/current",
        headers={**h, "X-Flowlet-Environment": "live", "X-Flowlet-Org": "org_other"},
    )
    body = r.get_json()
    assert (
        body["environment"] == "sandbox" and body["organization"]["id"] == owner.org_id
    )
    assert body["role"] == "finance"
    rotated = owner.post(f"/api-keys/{key['id']}/rotate").get_json()
    assert client.get("/api/v2/wallets", headers=h).status_code == 401
    assert (
        client.get(
            "/api/v2/wallets", headers={"Authorization": f"Bearer {rotated['secret']}"}
        ).status_code
        == 200
    )
    owner.post(f"/api-keys/{rotated['id']}/revoke")
    assert (
        client.get(
            "/api/v2/wallets", headers={"Authorization": f"Bearer {rotated['secret']}"}
        ).status_code
        == 401
    )
    # a developer can't mint an admin key
    dev = api(role="developer", org_id=owner.org_id, email="dev@example.test")
    assert dev.post("/api-keys", {"name": "x", "role": "admin"}).status_code == 403


def test_audit_trail_records_sensitive_actions(api):
    owner = api()
    ids = _seed(owner)
    owner.post(
        f"/payments/{ids['payment_id']}/refund", {"amount": "1.00"}, idem="aud-r"
    )
    owner.post(f"/wallets/{ids['wallet_id']}/freeze", {"reason": "suspicious"})
    owner.post(f"/api-keys/{ids['key_id']}/revoke")
    actions = {a["action"] for a in owner.get("/audit?limit=200").get_json()["data"]}
    for expected in (
        "wallet.created",
        "payment.created",
        "payment.refunded",
        "wallet.frozen",
        "api_key.created",
        "api_key.revoked",
        "reconciliation.run",
    ):
        assert expected in actions, expected


def test_last_owner_protection(api):
    owner = api()
    me = owner.get("/orgs/members").get_json()["data"][0]
    r = owner.patch(f"/orgs/members/{me['id']}", {"role": "admin"})
    assert r.status_code == 409


_SKIP = {"/api/v2/webhooks/stripe", "/api/v2/webhooks/sandbox", "/api/v2/openapi.json"}


def test_cross_tenant_matrix(api, app):
    """Every /api/v2 route, called by org B with org A's resource ids, must not leak or mutate A's data."""
    a = api()
    ids = _seed(a)
    b = api(email="other@example.test")
    assert b.org_id != a.org_id
    before = a.get("/ledger/trial-balance").get_json()
    secret_values = set(ids.values())
    param_map = {
        "wallet_id": ids["wallet_id"],
        "payment_id": ids["payment_id"],
        "run_id": ids["run_id"],
        "key_id": ids["key_id"],
        "entry_id": ids["entry_id"],
    }
    checked = 0
    for rule in app.url_map.iter_rules():
        path = rule.rule
        if not path.startswith("/api/v2") or path in _SKIP:
            continue
        concrete = re.sub(
            r"<(?:[^:>]+:)?([^>]+)>",
            lambda m: param_map.get(m.group(1), "zzz_missing"),
            path,
        )
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            rel = concrete[len("/api/v2") :]
            if method == "GET":
                r = b.get(rel)
            elif method == "POST":
                r = b.post(
                    rel,
                    {
                        "reason": "x",
                        "note": "x",
                        "status": "succeeded",
                        "payment_id": ids["deposit_id"],
                        "amount": "1.00",
                        "name": "x",
                    },
                    idem=f"xt-{checked}",
                )
            elif method == "PATCH":
                r = b.patch(rel, {"role": "viewer"})
            elif method == "PUT":
                r = b.put(rel, {"graph": {"nodes": [], "edges": []}})
            elif method == "DELETE":
                r = b.delete(rel)
            else:
                continue
            checked += 1
            assert r.status_code < 500, (
                method,
                path,
                r.status_code,
                r.get_data(as_text=True)[:200],
            )
            text = r.get_data(as_text=True)
            for value in secret_values:
                assert value not in text, (method, path, "leaked", value)
    assert checked >= 20
    assert a.get("/ledger/trial-balance").get_json() == before
