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

    return RequestContext(
        org_id=org.id,
        environment="sandbox",
        actor_type="user",
        actor_id="u_test",
        role="owner",
    )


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


@pytest.fixture
def make_service(db):
    """Build a PaymentService with a fixed fraud score (default: allow)."""
    from src.domain.fraud.screen import StaticScreener
    from src.domain.payments.service import PaymentService

    def _make(score: int = 5):
        return PaymentService(db.session, screener=StaticScreener(score))

    return _make


@pytest.fixture
def funded(ledger, ctx, make_service):
    """Two EUR wallets; the first funded with 1,000.00 via a sandbox deposit."""
    a = ledger.create_wallet(ctx, "EUR", owner_ref="cust_a", label="Alice")
    b = ledger.create_wallet(ctx, "EUR", owner_ref="cust_b", label="Bob")
    make_service().deposit(ctx, a.id, 100_000, "EUR")
    return a, b


def _user(db, email):
    from src.models.user import User

    u = User(email=email, password_hash="not-used", first_name="Test", last_name="User")
    db.session.add(u)
    db.session.commit()
    return u


@pytest.fixture
def api(app, db, client):
    """Authenticated v2 client helper bound to a fresh org with an owner user."""
    from src.domain.tenancy.service import create_org
    from src.security.token_manager import TokenManager

    class Api:
        def __init__(self, role="owner", org_id=None, email="owner@example.test"):
            self.user = _user(db, email)
            if org_id is None:
                m = create_org(db.session, "Acme Marketplace", self.user.id)
                if role != "owner":
                    m.role = role
                    db.session.commit()
                self.org_id = m.organization_id
            else:
                from src.domain.tenancy.models import Membership

                db.session.add(
                    Membership(organization_id=org_id, user_id=self.user.id, role=role)
                )
                db.session.commit()
                self.org_id = org_id
            self.token = TokenManager().generate_access_token(self.user.id)
            self.env = "sandbox"

        def headers(self, idem=None, **extra):
            h = {
                "Authorization": f"Bearer {self.token}",
                "X-Flowlet-Org": self.org_id,
                "X-Flowlet-Environment": self.env,
            }
            if idem:
                h["Idempotency-Key"] = idem
            h.update(extra)
            return h

        def get(self, path, **kw):
            return client.get(f"/api/v2{path}", headers=self.headers(), **kw)

        def post(self, path, json=None, idem=None, **kw):
            return client.post(
                f"/api/v2{path}", json=json or {}, headers=self.headers(idem), **kw
            )

        def patch(self, path, json=None, **kw):
            return client.patch(
                f"/api/v2{path}", json=json or {}, headers=self.headers(), **kw
            )

        def put(self, path, json=None, **kw):
            return client.put(
                f"/api/v2{path}", json=json or {}, headers=self.headers(), **kw
            )

        def delete(self, path, **kw):
            return client.delete(f"/api/v2{path}", headers=self.headers(), **kw)

        @property
        def ctx(self):
            from src.domain.tenancy.context import RequestContext

            return RequestContext(
                org_id=self.org_id, environment=self.env, actor_id=self.user.id
            )

    app.config["PAYMENT_SERVICE_FACTORY"] = None
    return Api
