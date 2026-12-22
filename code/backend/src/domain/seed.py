"""Sandbox seed data: real records created through the normal services.

Everything goes through PaymentService / ledger / screening, so balances,
journal entries, fraud decisions and audit events are genuine results of the
seeded operations, not hand-written rows. Sandbox only.
"""

from sqlalchemy import select

from . import audit
from .compliance.cases import screen
from .errors import DomainError
from .fraud.screen import DefaultScreener
from .ledger.models import Wallet
from .ledger.service import LedgerService
from .payments.service import PaymentService
from .reconciliation.service import ReconciliationService
from .tenancy.context import RequestContext
from .workflows.models import WorkflowDefinition
from .workflows.templates import get_template

CUSTOMERS = [
    ("cust_ada", "Ada Lovelace (test)"),
    ("cust_grace", "Grace Hopper (test)"),
    ("cust_alan", "Alan Turing (test)"),
    ("cust_katherine", "Katherine Johnson (test)"),
    ("merchant_bakery", "Corner Bakery (test merchant)"),
]


def seed_sandbox(session, org_id: str, actor_id: str = "seed") -> dict:
    ctx = RequestContext(
        org_id=org_id,
        environment="sandbox",
        actor_type="system",
        actor_id=actor_id,
        role="owner",
    )
    existing = (
        session.execute(
            select(Wallet).where(
                Wallet.organization_id == org_id,
                Wallet.environment == "sandbox",
                Wallet.owner_ref.in_([c for c, _ in CUSTOMERS]),
            )
        )
        .scalars()
        .first()
    )
    if existing is not None:
        return {"skipped": True, "reason": "sandbox already seeded"}

    ledger = LedgerService(session)
    # Rules-only screening keeps seed data deterministic whatever model is loaded.
    payments = PaymentService(session, screener=DefaultScreener(use_ml=False))
    wallets = {
        ref: ledger.create_wallet(ctx, "EUR", ref, label=label)
        for ref, label in CUSTOMERS
    }
    usd = ledger.create_wallet(ctx, "USD", "cust_ada", label="Ada Lovelace USD (test)")
    counts = {"wallets": len(wallets) + 1, "payments": 0, "refused": []}

    def attempt(fn, *a, **kw):
        try:
            fn(*a, **kw)
            counts["payments"] += 1
        except (
            DomainError
        ) as e:  # e.g. limits: refused operations are part of a realistic sandbox
            counts["refused"].append(f"{kw.get('description')}: {e.code}")

    for i, (ref, _) in enumerate(CUSTOMERS[:4]):
        attempt(
            payments.deposit,
            ctx,
            wallets[ref].id,
            250_000 + i * 37_500,
            "EUR",
            description="Initial top-up",
            signals={"device_id": f"dev-{ref}", "ip": f"198.51.100.{10 + i}"},
        )
    attempt(
        payments.deposit,
        ctx,
        usd.id,
        120_000,
        "USD",
        description="USD top-up",
        signals={"device_id": "dev-cust_ada", "ip": "198.51.100.10"},
    )
    attempt(
        payments.deposit,
        ctx,
        wallets["cust_grace"].id,
        9_900,
        "EUR",
        description="Card top-up (declined)",
        metadata={"simulate": "fail"},
        signals={"device_id": "dev-cust_grace", "ip": "198.51.100.11"},
    )
    attempt(
        payments.deposit,
        ctx,
        wallets["cust_alan"].id,
        15_000,
        "EUR",
        description="Bank transfer (settles later)",
        metadata={"simulate": "pending"},
        signals={"device_id": "dev-cust_alan", "ip": "198.51.100.12"},
    )
    for i, ref in enumerate(["cust_ada", "cust_grace", "cust_katherine"]):
        attempt(
            payments.transfer,
            ctx,
            wallets[ref].id,
            wallets["merchant_bakery"].id,
            1_250 + i * 410,
            "EUR",
            description="Bakery order",
            signals={"device_id": f"dev-{ref}", "ip": f"198.51.100.{10 + i}"},
        )
    attempt(
        payments.withdraw,
        ctx,
        wallets["merchant_bakery"].id,
        2_000,
        "EUR",
        description="Merchant payout",
        signals={"device_id": "dev-merchant", "ip": "203.0.113.5"},
    )
    # One shared device and a large amount: exercises the fraud rules.
    attempt(
        payments.transfer,
        ctx,
        wallets["cust_alan"].id,
        wallets["cust_katherine"].id,
        240_000,
        "EUR",
        description="Large transfer from a shared device",
        signals={"device_id": "dev-cust_ada", "ip": "192.0.2.77"},
    )
    attempt(
        payments.withdraw,
        ctx,
        wallets["cust_katherine"].id,
        200_000,
        "EUR",
        description="Immediate cash-out",
        signals={"device_id": "dev-cust_ada", "ip": "192.0.2.77"},
    )

    screen(session, ctx, "Ada Lovelace", subject_ref=wallets["cust_ada"].id)
    screen(session, ctx, "Acme Shell Holdings Ltd", subject_type="business")

    for key in ("approve_large_transfers", "failed_payment_alert"):
        t = get_template(key)
        session.add(
            WorkflowDefinition(
                organization_id=org_id,
                environment="sandbox",
                name=t["name"],
                description=t["description"],
                draft_graph=t["graph"],
                template=key,
                created_by=ctx.actor,
            )
        )
    session.commit()
    ReconciliationService(session, payments).run(ctx, "sandbox")
    audit.record(session, ctx, "sandbox.seeded", "organization", org_id, counts)
    session.commit()
    return counts
