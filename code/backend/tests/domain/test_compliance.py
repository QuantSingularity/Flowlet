import pytest
from flask import Flask

from src.domain import errors
from src.domain.compliance import cases
from src.domain.compliance.screening import (
    SimulatedScreeningProvider,
    assert_production_safe,
)


def test_simulated_provider_is_labelled_and_matches_fictional_list():
    p = SimulatedScreeningProvider()
    clear = p.screen("Jane Ordinary")
    assert (
        clear.status == "clear"
        and clear.simulated is True
        and clear.provider == "simulated"
    )
    hit = p.screen("ivan TESTOVICH")
    assert (
        hit.status == "potential_match" and hit.matches[0].list == "SIMULATED-SANCTIONS"
    )


def test_production_refuses_simulated_screening(monkeypatch):
    app = Flask("prod")
    app.config["ENV_NAME"] = "production"
    monkeypatch.delenv("SCREENING_PROVIDER", raising=False)
    with pytest.raises(errors.ConfigurationError):
        assert_production_safe(app)
    dev = Flask("dev")
    assert_production_safe(dev)  # non-production is allowed


def test_production_refuses_v1_sanctions_mock(monkeypatch):
    app = Flask("prod")
    app.config["ENV_NAME"] = "production"
    monkeypatch.setenv("SCREENING_PROVIDER", "simulated")
    with pytest.raises(errors.ConfigurationError, match="simulated"):
        assert_production_safe(app)


def test_hit_opens_case_and_case_workflow(db, ctx):
    rec, case = cases.screen(
        db.session, ctx, "Acme Shell Holdings Ltd", "business", "cust_9"
    )
    assert rec.simulated and case is not None and case.simulated
    assert case.status == "open" and "SIMULATED-SANCTIONS" in case.reason
    rec2, none = cases.screen(db.session, ctx, "Nobody Special")
    assert rec2.status == "clear" and none is None
    cases.update_case(
        db.session, ctx, case.id, status="in_review", assignee="analyst@example.test"
    )
    with pytest.raises(errors.ValidationFailed):
        cases.update_case(db.session, ctx, case.id, status="closed_cleared")
    c = cases.update_case(
        db.session,
        ctx,
        case.id,
        status="closed_cleared",
        note="Different entity; name only",
    )
    assert c.status == "closed_cleared" and len(c.history) == 5
    with pytest.raises(errors.Conflict):
        cases.update_case(db.session, ctx, case.id, status="open")


def test_compliance_api_and_isolation(api):
    a = api()
    r = a.post("/compliance/screen", {"subject": "Pat Example Politician"})
    assert r.status_code == 201
    body = r.get_json()
    assert (
        body["screening"]["simulated"] is True
        and body["case"]["kind"] == "screening_hit"
    )
    case_id = body["case"]["id"]
    assert (
        a.get("/compliance/cases?status=active").get_json()["data"][0]["id"] == case_id
    )
    assert (
        a.patch(f"/compliance/cases/{case_id}", {"status": "escalated"}).status_code
        == 200
    )
    b = api(email="other-org@example.test")
    assert b.get(f"/compliance/cases/{case_id}").status_code == 404
    assert b.get("/compliance/cases").get_json()["data"] == []
    viewer = api(role="viewer", org_id=a.org_id, email="v2@example.test")
    assert viewer.get("/compliance/cases").status_code == 200
    assert viewer.post("/compliance/screen", {"subject": "x"}).status_code == 403
