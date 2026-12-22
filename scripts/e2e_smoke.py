#!/usr/bin/env python3
"""End-to-end smoke test against a running Flowlet backend (sandbox only).

Usage: python3 scripts/e2e_smoke.py [BASE_URL]   (default http://localhost:8000)

Registers two throwaway users, then checks over HTTP: org bootstrap,
wallets, an idempotent deposit (replayed with the same key), a transfer
with its ledger trace, a refund, cross-tenant isolation, ledger health in
/system/status, and the generated OpenAPI document. Exits non-zero on the
first failure. Uses only the standard library.
"""

import json
import secrets
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")


def call(method, path, body=None, token=None, org=None, key=None, expect=None):
    headers = {"Content-Type": "application/json", "X-Flowlet-Environment": "sandbox"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if org:
        headers["X-Flowlet-Org"] = org
    if key:
        headers["Idempotency-Key"] = key
    req = urllib.request.Request(
        BASE + path,
        method=method,
        headers=headers,
        data=json.dumps(body).encode() if body is not None else None,
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            status, data = r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        status, data = e.code, json.loads(e.read() or b"{}")
    if expect is not None and status not in (
        expect if isinstance(expect, tuple) else (expect,)
    ):
        fail(
            f"{method} {path} -> {status}, expected {expect}: {json.dumps(data)[:300]}"
        )
    return status, data


def fail(msg):
    print(f"FAIL  {msg}")
    sys.exit(1)


def ok(msg):
    print(f"ok    {msg}")


def user():
    email = f"smoke-{secrets.token_hex(4)}@example.test"
    password = "Sm0ke!" + secrets.token_urlsafe(12)
    call(
        "POST",
        "/api/v1/auth/register",
        {
            "email": email,
            "password": password,
            "first_name": "Smoke",
            "last_name": "Test",
        },
        expect=(200, 201),
    )
    _, d = call(
        "POST", "/api/v1/auth/login", {"email": email, "password": password}, expect=200
    )
    token = d["access_token"]
    _, cur = call("GET", "/api/v2/orgs/current", token=token, expect=200)
    return token, cur["organization"]["id"]


def main():
    call("GET", "/api/v2/system/health", expect=200)
    ok("health")
    token, org = user()
    ok(f"registered user with personal org {org}")
    a = call(
        "POST",
        "/api/v2/wallets",
        {"currency": "EUR", "owner_ref": "smoke_a", "label": "Smoke A"},
        token=token,
        org=org,
        expect=201,
    )[1]
    b = call(
        "POST",
        "/api/v2/wallets",
        {"currency": "EUR", "owner_ref": "smoke_b", "label": "Smoke B"},
        token=token,
        org=org,
        expect=201,
    )[1]
    ok("created two wallets")

    key = "smoke-" + secrets.token_hex(8)
    dep = {
        "type": "deposit",
        "wallet_id": a["id"],
        "amount": "100.00",
        "currency": "EUR",
    }
    _, p1 = call(
        "POST",
        "/api/v2/payments",
        dep,
        token=token,
        org=org,
        key=key,
        expect=(200, 201),
    )
    _, p2 = call(
        "POST",
        "/api/v2/payments",
        dep,
        token=token,
        org=org,
        key=key,
        expect=(200, 201),
    )
    if p1["id"] != p2["id"] or p1["status"] != "succeeded":
        fail(f"idempotent replay returned {p1['id']}/{p2['id']} status {p1['status']}")
    call(
        "POST",
        "/api/v2/payments",
        {**dep, "amount": "5.00"},
        token=token,
        org=org,
        key=key,
        expect=(409, 422),
    )
    ok("deposit is idempotent; reusing the key with a different body is refused")

    _, t = call(
        "POST",
        "/api/v2/payments",
        {
            "type": "transfer",
            "source_wallet_id": a["id"],
            "dest_wallet_id": b["id"],
            "amount": "30.00",
            "currency": "EUR",
        },
        token=token,
        org=org,
        key="smoke-" + secrets.token_hex(8),
        expect=(200, 201),
    )
    if t["status"] != "succeeded":
        fail(f"transfer status {t['status']}")
    _, trace = call(
        "GET", f"/api/v2/payments/{t['id']}/trace", token=token, org=org, expect=200
    )
    if not trace.get("journal_entries"):
        fail("transfer trace has no journal entries")
    _, wa = call("GET", f"/api/v2/wallets/{a['id']}", token=token, org=org, expect=200)
    if wa["balance"] != "70.00":
        fail(f"wallet A balance {wa['balance']}, expected 70.00")
    ok("transfer posted to the ledger; balances add up")

    _, r = call(
        "POST",
        f"/api/v2/payments/{p1['id']}/refund",
        {"amount": "10.00"},
        token=token,
        org=org,
        key="smoke-" + secrets.token_hex(8),
        expect=(200, 201),
    )
    ok(f"refund {r.get('status')}")

    token2, org2 = user()
    call("GET", f"/api/v2/payments/{t['id']}", token=token2, org=org2, expect=404)
    call("GET", "/api/v2/payments", token=token2, org=org, expect=(403, 404))
    ok("another organization can't read or address these payments")

    _, status = call("GET", "/api/v2/system/status", token=token, org=org, expect=200)
    if not status["ledger"]["ok"]:
        fail(f"ledger issues: {status['ledger']['issues']}")
    ok("ledger verifies clean")
    _, spec = call("GET", "/api/v2/openapi.json", expect=200)
    ok(f"openapi lists {len(spec.get('paths', {}))} paths")
    print("smoke test passed")


if __name__ == "__main__":
    main()
