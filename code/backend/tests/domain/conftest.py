"""Fixtures for platform domain tests."""

import pytest


@pytest.fixture
def org(app, db):
    from src.domain.tenancy.models import Organization

    o = Organization(name="Acme Marketplace")
    db.session.add(o)
    db.session.commit()
    return o


@pytest.fixture
def ctx(org):
    from src.domain.tenancy.context import RequestContext

    return RequestContext(org_id=org.id, environment="sandbox", actor_type="user",
                          actor_id="u_test", role="owner")


@pytest.fixture
def other_ctx(app, db):
    from src.domain.tenancy.context import RequestContext
    from src.domain.tenancy.models import Organization

    o = Organization(name="Other Org")
    db.session.add(o)
    db.session.commit()
    return RequestContext(org_id=o.id, environment="sandbox", actor_id="u_other")


@pytest.fixture
def ledger(db):
    from src.domain.ledger.service import LedgerService

    return LedgerService(db.session)
