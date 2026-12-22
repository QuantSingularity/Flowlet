from src.domain.fraud.screen import StaticScreener
from src.domain.payments.service import PaymentService


def test_overview_search_and_assistant(api, app):
    app.config["PAYMENT_SERVICE_FACTORY"] = lambda s: PaymentService(
        s, screener=StaticScreener(5)
    )
    c = api()
    w = c.post(
        "/wallets", {"owner_ref": "cust_77", "currency": "EUR", "label": "Ops"}
    ).get_json()["id"]
    c.post(
        "/payments",
        {"type": "deposit", "wallet_id": w, "amount": "100.00", "currency": "EUR"},
        idem="o1",
    )
    c.post(
        "/payments",
        {"type": "deposit", "wallet_id": w, "amount": "50.00", "currency": "EUR"},
        idem="o2",
    )
    bad = c.post(
        "/payments",
        {
            "type": "deposit",
            "wallet_id": w,
            "amount": "9.00",
            "currency": "EUR",
            "metadata": {"simulate": "fail"},
        },
        idem="o3",
    ).get_json()
    m = c.get("/metrics/overview").get_json()
    eur = m["currencies"][0]
    assert eur == {
        "currency": "EUR",
        "payments": 3,
        "succeeded": 2,
        "failed": 1,
        "volume": "150.00",
        "average": "75.00",
        "success_rate": 0.6667,
        "requires_review": 0,
    }
    assert m["series"] and m["fraud"]["screened"] == 3
    found = c.get("/search?q=cust_7").get_json()["data"]
    assert found[0]["type"] == "wallet" and found[0]["id"] == w
    assert c.get(f"/search?q={bad['id'][:10]}").get_json()["data"][0]["id"] == bad["id"]
    ans = c.post(
        "/assistant/ask", {"question": f"what happened to {bad['id']}?"}
    ).get_json()
    assert "failed" in ans["answer"] and ans["sources"][0]["tool"] == "payments.get"
    assert ans["engine"] == "lookup"
    ans = c.post(
        "/assistant/ask", {"question": "why did payments fail today"}
    ).get_json()
    assert "1 payment(s) failed" in ans["answer"]
    assert (
        "ledger verifies"
        in c.post(
            "/assistant/ask", {"question": "does the ledger balance?"}
        ).get_json()["answer"]
    )
    assert (
        "look things up"
        in c.post("/assistant/ask", {"question": "hello"}).get_json()["answer"]
    )
    viewer = api(role="viewer", org_id=c.org_id, email="v9@example.test")
    assert (
        "can't see"
        not in viewer.post("/assistant/ask", {"question": "review queue"}).get_json()[
            "answer"
        ]
    )
