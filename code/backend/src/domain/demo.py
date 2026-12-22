"""Demo workspace: two sign-in accounts and ~90 days of realistic sandbox activity.

Everything is created through the normal services (ledger, payments, fraud
screening, compliance, reconciliation), so balances, journal entries, risk
scores and audit events are real results of the operations. Each operation is
then moved to a point in the past (``_at``) so the console shows history.

Development only: the accounts have published passwords. ``DEMO_ACCOUNTS_ENABLED``
gates them, and production refuses to start with it on. All people and merchants
are fictional and the workspace lives in the sandbox environment.
"""

import random
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from sqlalchemy import DateTime, event, func, select, text

from . import audit, jobs
from .developers.webhooks import create_endpoint, replay
from .providers.events import process_event
from .providers.sandbox import SandboxProvider
from .compliance.cases import screen, update_case
from .errors import DomainError
from .fraud import decisions as fraud_decisions
from .fraud.screen import DefaultScreener
from .ledger.models import Wallet
from .ledger.service import LedgerService
from .payments.models import Payment
from .payments.service import PaymentService
from .reconciliation.service import ReconciliationService
from .tenancy.api_keys import create_key
from .tenancy.context import RequestContext
from .tenancy.models import Membership, Organization
from .workflows.engine import decide_approval, publish, start_run
from .workflows.models import WorkflowDefinition
from .workflows.templates import get_template

ORG_NAME = "Lumen Pay (demo)"

# Shown on the sign-in page when DEMO_ACCOUNTS_ENABLED is on. Never valid in production.
DEMO_ACCOUNTS = (
    {
        "key": "demo",
        "label": "Demo analyst",
        "email": "demo@flowlet.example",
        "password": "FlowletDemo!2026",
        "first_name": "Dana",
        "last_name": "Demo",
        "org_role": "admin",
        "platform_admin": False,
        "description": "Admin of the Lumen Pay demo workspace",
    },
    {
        "key": "admin",
        "label": "Workspace owner",
        "email": "admin@flowlet.example",
        "password": "FlowletAdmin!2026",
        "first_name": "Alex",
        "last_name": "Admin",
        "org_role": "owner",
        "platform_admin": True,
        "description": "Owner of the workspace and platform admin",
    },
)

DAYS = 90
FIRST_NAMES = [
    "Amara",
    "Lukas",
    "Sofia",
    "Mateo",
    "Ines",
    "Jonas",
    "Leila",
    "Tomasz",
    "Hana",
    "Rafael",
    "Elif",
    "Noah",
    "Priya",
    "Oskar",
    "Chiara",
    "Daniel",
    "Yasmin",
    "Felix",
    "Marta",
    "Kwame",
    "Clara",
    "Arjun",
    "Freya",
    "Diego",
    "Nadia",
    "Emil",
    "Zara",
    "Bruno",
    "Aiko",
    "Liam",
    "Selin",
    "Pavel",
    "Maya",
    "Hugo",
    "Lina",
    "Omar",
    "Greta",
    "Tariq",
    "Elena",
    "Sven",
    "Ana",
    "Kofi",
    "Julia",
    "Ravi",
    "Ida",
    "Marco",
    "Leah",
    "Samir",
    "Nora",
    "Viktor",
    "Rosa",
    "Theo",
    "Mila",
    "Adrian",
]
LAST_NAMES = [
    "Okafor",
    "Becker",
    "Rossi",
    "Fernández",
    "Moreau",
    "Schmidt",
    "Haddad",
    "Nowak",
    "Sato",
    "Costa",
    "Yılmaz",
    "Jansen",
    "Sharma",
    "Lindqvist",
    "Ricci",
    "Weber",
    "Rahimi",
    "Hoffmann",
    "García",
    "Mensah",
    "Dubois",
    "Patel",
    "Nielsen",
    "Alvarez",
    "Kowalski",
    "Berg",
    "Ahmed",
    "Ferreira",
    "Tanaka",
    "Murphy",
    "Demir",
    "Novák",
    "Cohen",
    "Laurent",
    "Vogel",
    "Farouk",
    "Larsen",
    "Aziz",
    "Popescu",
    "Eriksen",
    "Silva",
    "Boateng",
    "Wagner",
    "Iyer",
    "Holm",
    "Conti",
    "Klein",
    "Nasser",
    "Brandt",
    "Petrov",
    "Marín",
    "Fischer",
    "Horvat",
    "Varga",
]
EMPLOYERS = [
    "Northwind Logistics",
    "Brightline Health",
    "Kestrel Software",
    "Harbor City Council",
    "Meridian Retail Group",
    "Bluefield Engineering",
    "Ostara Foods",
    "Vela Insurance",
]
# name, category, (min, max) EUR, relative frequency, weekend multiplier
MERCHANTS = [
    ("Harbour Coffee Roasters", "coffee", (2.8, 9.5), 9, 1.3),
    ("Northline Grocers", "groceries", (14, 142), 8, 1.5),
    ("Saffron Kitchen", "restaurants", (18, 96), 4, 1.8),
    ("Metro Transit Pass", "transport", (2.4, 49), 6, 0.5),
    ("Juniper Pharmacy", "health", (6, 58), 2, 0.8),
    ("Copperleaf Books", "retail", (9, 64), 2, 1.4),
    ("Kestrel Bikes & Repair", "retail", (25, 420), 1, 1.6),
    ("Atlas Fitness Club", "subscriptions", (29, 59), 1, 1.0),
    ("Pixel & Paper Studio", "retail", (12, 180), 1, 1.2),
    ("Brightwater Energy", "utilities", (48, 165), 0, 1.0),  # monthly bills only
    ("Cinder Street Cinema", "entertainment", (9.5, 38), 2, 2.2),
    ("Ferry & Fern Travel", "travel", (85, 940), 1, 1.0),
]
DESCRIPTIONS = {
    "coffee": ["Flat white", "Coffee and pastry", "Cold brew", "Beans 250g"],
    "groceries": ["Weekly shop", "Groceries", "Top-up shop", "Click & collect order"],
    "restaurants": ["Dinner", "Lunch", "Takeaway order", "Brunch"],
    "transport": ["Day ticket", "Monthly pass", "Single fare"],
    "health": ["Prescription", "Pharmacy purchase"],
    "retail": ["In-store purchase", "Online order", "Gift"],
    "subscriptions": ["Monthly membership"],
    "utilities": ["Electricity bill"],
    "entertainment": ["Tickets", "Evening screening"],
    "travel": ["Train tickets", "Ferry booking", "Weekend trip"],
}
# The template posts to an external URL that is not allow-listed in a demo; keep the alert in Flowlet.
FAILED_ALERT_GRAPH = {
    "nodes": [
        {
            "id": "start",
            "type": "trigger",
            "config": {"type": "event", "event": "payment.failed"},
            "position": {"x": 0, "y": 80},
        },
        {
            "id": "note",
            "type": "notify",
            "config": {
                "message": "Payment {{ payment.id }} failed: {{ payment.failure_code }}"
            },
            "position": {"x": 240, "y": 80},
        },
    ],
    "edges": [{"source": "start", "target": "note"}],
}
WEBHOOK_ORDERS = "https://orders.lumenpay.example/hooks/flowlet"
WEBHOOK_ERP = "https://erp-bridge.lumenpay.example/flowlet/events"
ERP_OUTAGE = range(-12, -4)  # days the ERP connector answered 503
RECON_NIGHTS = 6
P2P = [
    "Dinner split",
    "Concert tickets",
    "Birthday gift",
    "Taxi share",
    "Groceries split",
    "Paying you back",
]


def _utc(d):
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _stamped_models(org_column="organization_id"):
    """Domain models with an organization column -> their timestamp columns (key, has_default)."""
    from ..models.database import Base

    out = {}
    for mapper in Base.registry.mappers:
        if org_column not in mapper.columns:
            continue
        cols = [
            (c.key, c.default is not None)
            for c in mapper.columns
            if isinstance(c.type, DateTime)
        ]
        if cols:
            out[mapper.class_] = cols
    return out


class _Clock:
    """Stamps every row an operation creates or changes with a chosen moment in the past.

    Rows are stamped before they are written, so append-only tables (journal
    entries, audit events) are inserted with the past time and never updated.
    """

    def __init__(self, session, org_id):
        self.session, self.org_id = session, org_id
        self.models = _stamped_models()
        self.target = None  # (when, start)
        real = session() if hasattr(session, "registry") else session
        event.listen(real, "before_flush", self._stamp)

    def _shift(self, v):
        when, start = self.target
        return when + (_utc(v) - start)

    def _stamp(self, session, flush_context, instances):
        if self.target is None:
            return
        when, start = self.target
        now = datetime.now(timezone.utc)
        for obj in session.new:
            for key, has_default in self.models.get(type(obj), ()):
                v = getattr(obj, key)
                if v is None and has_default:
                    setattr(obj, key, when + (now - start))
                elif v is not None and _utc(v) >= start:
                    setattr(obj, key, self._shift(v))
        for obj in session.dirty:
            cols = self.models.get(type(obj))
            if not cols or not session.is_modified(obj, include_collections=False):
                continue
            for key, _ in cols:
                v = getattr(obj, key)
                if key == "updated_at" or (v is not None and _utc(v) >= start):
                    setattr(
                        obj,
                        key,
                        (
                            when + (now - start)
                            if key == "updated_at" or v is None
                            else self._shift(v)
                        ),
                    )

    @contextmanager
    def at(self, when: datetime):
        self.target = (_utc(when), datetime.now(timezone.utc))
        try:
            yield
            self.session.flush()
            self.session.commit()
        finally:
            self.target = None


def available_demo_accounts(session) -> list:
    """Demo logins that exist in this database, for the sign-in page (development only)."""
    from ..models.user import User

    emails = [a["email"] for a in DEMO_ACCOUNTS]
    existing = set(
        session.execute(
            select(func.lower(User.email)).where(
                func.lower(User.email).in_(emails), User.is_active.is_(True)
            )
        ).scalars()
    )
    return [
        {k: a[k] for k in ("key", "label", "email", "password", "description")}
        for a in DEMO_ACCOUNTS
        if a["email"] in existing
    ]


def retire_demo_workspace(session) -> bool:
    """Detach the current demo workspace so a fresh one can be built.

    Ledger and audit rows are append-only, so the old workspace is renamed and
    the demo logins lose access to it rather than being deleted.
    """
    org = session.execute(
        select(Organization).where(Organization.name == ORG_NAME)
    ).scalar()
    if org is None:
        return False
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    org.name = f"{ORG_NAME} retired {stamp}"
    for m in session.execute(
        select(Membership).where(Membership.organization_id == org.id)
    ).scalars():
        session.delete(m)
    session.commit()
    return True


def ensure_demo(
    session, with_data: bool = True, days: int = DAYS, people: int = len(FIRST_NAMES)
) -> dict:
    """Create the demo accounts and workspace if missing (idempotent). Returns a summary."""
    from ..models.user import User, UserRole
    from ..security.password_security import hash_password

    users = {}
    for acct in DEMO_ACCOUNTS:
        u = session.execute(
            select(User).where(func.lower(User.email) == acct["email"])
        ).scalar()
        if u is None:
            u = User(
                email=acct["email"],
                first_name=acct["first_name"],
                last_name=acct["last_name"],
                password_hash=hash_password(acct["password"]),
                is_active=True,
                email_verified=True,
                two_factor_enabled=False,
                failed_login_attempts=0,
                password_changed_at=datetime.now(timezone.utc),
            )
            session.add(u)
        # A shared demo login must not stay locked out or lose its published password.
        u.password_hash = hash_password(acct["password"])
        u.failed_login_attempts, u.account_locked_until, u.is_active = 0, None, True
        if acct["platform_admin"]:
            u.role = UserRole.ADMIN
        session.flush()
        users[acct["key"]] = u

    org = session.execute(
        select(Organization).where(Organization.name == ORG_NAME)
    ).scalar()
    if org is None:
        org = Organization(name=ORG_NAME, kind="business")
        session.add(org)
        session.flush()
    for acct in DEMO_ACCOUNTS:
        uid = users[acct["key"]].id
        m = session.execute(
            select(Membership).where(
                Membership.organization_id == org.id, Membership.user_id == uid
            )
        ).scalar()
        if m is None:
            session.add(
                Membership(organization_id=org.id, user_id=uid, role=acct["org_role"])
            )
    session.commit()

    result = {"org": org.id, "accounts": [a["email"] for a in DEMO_ACCOUNTS]}
    if with_data:
        result.update(
            seed_demo_data(
                session,
                org.id,
                users["admin"].id,
                days=days,
                people=people,
                requester_id=users["demo"].id,
            )
        )
    return result


def seed_demo_data(
    session,
    org_id: str,
    owner_id: str,
    seed: int = 2026,
    days: int = DAYS,
    people: int = len(FIRST_NAMES),
    requester_id: str = None,
) -> dict:
    already = session.execute(
        select(Payment.id)
        .where(Payment.organization_id == org_id, Payment.environment == "sandbox")
        .limit(1)
    ).scalar()
    if already:
        return {"skipped": True, "reason": "demo workspace already has data"}
    return _Generator(session, org_id, owner_id, seed, days, people, requester_id).run()


class _Generator:
    def __init__(
        self,
        session,
        org_id,
        owner_id,
        seed,
        days=DAYS,
        people=len(FIRST_NAMES),
        requester_id=None,
    ):
        self.session, self.days, self.people = session, days, people
        # Approvals need a second person: the analyst raises requests, the owner decides them.
        self.requester = RequestContext(
            org_id=org_id,
            environment="sandbox",
            actor_type="user",
            actor_id=requester_id or "demo-analyst",
            role="admin",
        )
        self.rng = random.Random(
            seed
        )  # nosec B311 - reproducible demo data, not security
        self.ctx = RequestContext(
            org_id=org_id,
            environment="sandbox",
            actor_type="user",
            actor_id=owner_id,
            role="owner",
        )
        self.system = RequestContext(
            org_id=org_id,
            environment="sandbox",
            actor_type="system",
            actor_id="demo-seed",
            role="owner",
        )
        self.clock = _Clock(session, org_id)
        self.ledger = LedgerService(session)
        # Rules-only screening keeps the demo deterministic whatever model is loaded.
        self.payments = PaymentService(session, screener=DefaultScreener(use_ml=False))
        self.today = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        self.stats = {"customers": 0, "merchants": 0, "payments": 0, "refused": 0}
        self.refunds = {}  # day index -> [(payment_id, amount_minor, reason)]
        self.pending = (
            {}
        )  # day index -> [(payment_id, external_ref, provider_event_missed)]
        self.approvals = {}  # day index -> [(run_id, approve)]
        self.current_day = -days
        self.recon = ReconciliationService(session, self.payments)

    # ── helpers ──────────────────────────────────────────────────────────
    def moment(self, day: int, start=7, end=22) -> datetime:
        d = self.today + timedelta(days=day)
        hour = min(end, max(start, int(self.rng.triangular(start, end, 13))))
        t = d + timedelta(
            hours=hour, minutes=self.rng.randrange(60), seconds=self.rng.randrange(60)
        )
        now = datetime.now(timezone.utc)
        if t > now - timedelta(minutes=15):  # today: spread over the hours already gone
            t = now - timedelta(
                minutes=self.rng.randrange(
                    20, max(21, int((now - d).total_seconds() // 60))
                )
            )
        return t

    def minor(self, lo, hi, skew=None) -> int:
        v = self.rng.triangular(
            lo, hi, skew if skew is not None else lo + (hi - lo) * 0.3
        )
        return int(round(v * 100))

    def op(self, when, fn, *a, **kw):
        try:
            if when is None:
                p = fn(*a, **kw)
            else:
                with self.clock.at(when):
                    p = fn(*a, **kw)
            self.stats["payments"] += 1
            return p
        except DomainError as e:
            self.session.rollback()
            self.stats["refused"] += 1
            reasons = self.stats.setdefault("refused_by_code", {})
            reasons[e.code] = reasons.get(e.code, 0) + 1
            return None

    def balance(self, wallet_id) -> int:
        return self.session.get(Wallet, wallet_id).balance_minor

    # ── cast ─────────────────────────────────────────────────────────────
    def onboard(self):
        rng = self.rng
        self.customers = []
        for i, (first, last) in enumerate(
            list(zip(FIRST_NAMES, LAST_NAMES))[: self.people]
        ):
            joined = (
                -self.days
                if i < 22
                else -int(
                    rng.triangular(4, max(5, self.days - 5), min(20, self.days - 1))
                )
            )
            with self.clock.at(self.moment(joined, 9, 18)):
                w = self.ledger.create_wallet(
                    self.ctx,
                    "EUR",
                    f"cust_{first.lower()}_{last[:3].lower()}",
                    label=f"{first} {last}",
                    daily_limit_minor=500_000,
                )
                screen(self.session, self.ctx, f"{first} {last}", subject_ref=w.id)
            self.customers.append(
                {
                    "wallet": w.id,
                    "name": f"{first} {last}",
                    "joined": joined,
                    "device": f"dev-{w.id[-8:]}",
                    "ip": f"203.0.113.{(i * 7) % 250 + 2}",
                    "mobile_ip": f"198.51.100.{(i * 11) % 250 + 2}",
                    "salary": rng.choice(
                        [0] + [int(rng.uniform(1850, 4600) * 100)] * 7
                    ),
                    "employer": rng.choice(EMPLOYERS),
                    "payday": rng.choice([25, 25, 28, 1, 15]),
                    "activity": rng.uniform(0.6, 1.6),
                    "rent_to": None,
                    # Some customers replace their phone at some point: the first payment from it is a "new device".
                    "new_phone_day": (
                        rng.randint(joined + 3, -1)
                        if rng.random() < 0.3 and joined + 3 < -1
                        else None
                    ),
                }
            )
        # Flatmates splitting rent with each other.
        for a, b in zip(self.customers[0:12:2], self.customers[1:12:2]):
            a["rent_to"] = (b["wallet"], int(rng.choice([450, 520, 610, 700]) * 100))
        self.merchants = []
        for name, cat, rng_eur, freq, weekend in MERCHANTS:
            with self.clock.at(self.moment(-self.days - 2, 9, 17)):
                w = self.ledger.create_wallet(
                    self.ctx, "EUR", "merchant_" + name.split()[0].lower(), label=name
                )
                screen(
                    self.session,
                    self.ctx,
                    name,
                    subject_type="business",
                    subject_ref=w.id,
                )
            self.merchants.append(
                {
                    "wallet": w.id,
                    "name": name,
                    "cat": cat,
                    "range": rng_eur,
                    "freq": freq,
                    "weekend": weekend,
                    "device": f"pos-{w.id[-6:]}",
                }
            )
        with self.clock.at(self.moment(-self.days - 2, 9, 17)):
            self.usd = self.ledger.create_wallet(
                self.ctx, "USD", "merchant_ferry_usd", label="Ferry & Fern Travel USD"
            )
        self.stats["customers"], self.stats["merchants"] = len(self.customers), len(
            self.merchants
        )

    def signals(self, c, mobile=None, day=None, abroad=False):
        rng = self.rng
        replaced = (
            c["new_phone_day"] is not None
            and day is not None
            and day >= c["new_phone_day"]
        )
        device = c["device"] + ("-new" if replaced else "")
        if (
            abroad or rng.random() < 0.02
        ):  # paying while abroad: an IP this customer has never used
            prefix = rng.choice(["81.2", "93.184", "151.101", "62.210"])
            return {
                "device_id": device,
                "ip": f"{prefix}.{rng.randrange(256)}.{rng.randrange(1, 255)}",
            }
        mobile = rng.random() < 0.35 if mobile is None else mobile
        return {"device_id": device, "ip": c["mobile_ip"] if mobile else c["ip"]}

    # ── daily activity ───────────────────────────────────────────────────
    def day(self, d: int):
        rng = self.rng
        self.current_day = d
        self.morning(d)
        date = self.today + timedelta(days=d)
        weekend = date.weekday() >= 5
        dom = date.day
        active = [c for c in self.customers if c["joined"] <= d]
        events = []
        for c in active:
            if c["salary"] and dom == c["payday"]:
                amt = c["salary"] + int(rng.uniform(-40, 40) * 100)
                events.append(
                    (
                        self.moment(d, 6, 9),
                        "deposit",
                        c,
                        amt,
                        f"Salary · {c['employer']}",
                        {},
                    )
                )
            if c["joined"] == d:
                events.append(
                    (
                        self.moment(d, 10, 20),
                        "deposit",
                        c,
                        self.minor(150, 900),
                        "First top-up",
                        {},
                    )
                )
            if rng.random() < 0.07 * c["activity"]:
                fail = rng.random() < 0.05
                events.append(
                    (
                        self.moment(d),
                        "deposit",
                        c,
                        self.minor(20, 300, 60),
                        "Card top-up" + (" (declined by issuer)" if fail else ""),
                        {"simulate": "fail"} if fail else {},
                    )
                )
            if c["rent_to"] and dom == 1:
                events.append(
                    (
                        self.moment(d, 8, 11),
                        "p2p",
                        c,
                        c["rent_to"][1],
                        "Rent share",
                        c["rent_to"][0],
                    )
                )
            if dom == 3 and rng.random() < 0.8:
                m = self.merchants[9]
                events.append(
                    (
                        self.moment(d, 4, 7),
                        "buy",
                        c,
                        self.minor(*m["range"]),
                        "Electricity bill",
                        m,
                    )
                )
            if dom == 5 and rng.random() < 0.3:
                m = self.merchants[7]
                events.append(
                    (
                        self.moment(d, 5, 7),
                        "buy",
                        c,
                        self.minor(*m["range"], 39),
                        "Monthly membership",
                        m,
                    )
                )
            n = sum(
                1
                for _ in range(3)
                if rng.random() < 0.16 * c["activity"] * (1.25 if weekend else 1)
            )
            for _ in range(n):
                m = rng.choices(
                    self.merchants,
                    weights=[
                        x["freq"] * (x["weekend"] if weekend else 1)
                        for x in self.merchants
                    ],
                )[0]
                desc = rng.choice(DESCRIPTIONS[m["cat"]])
                events.append(
                    (self.moment(d), "buy", c, self.minor(*m["range"]), desc, m)
                )
            if rng.random() < 0.035 * c["activity"]:
                other = rng.choice(active)
                if other is not c:
                    events.append(
                        (
                            self.moment(d),
                            "p2p",
                            c,
                            self.minor(8, 120, 25),
                            rng.choice(P2P),
                            other["wallet"],
                        )
                    )
            if rng.random() < 0.02:
                events.append(
                    (
                        self.moment(d, 9, 21),
                        "withdraw",
                        c,
                        self.minor(40, 300, 80),
                        rng.choice(["ATM withdrawal", "Transfer to bank account"]),
                        {},
                    )
                )
        if active and (
            rng.random() < 0.5 or d >= -1
        ):  # bank transfers settle a day or two later
            c = rng.choice(active)
            events.append(
                (
                    self.moment(d, 8, 15),
                    "deposit",
                    c,
                    self.minor(200, 1500),
                    "SEPA transfer",
                    {"simulate": "pending"},
                )
            )
        if active and d >= -8 and rng.random() < 0.3:
            # The card issuer settles less than authorised (a fee taken at source): reconciliation flags it.
            c, amt = rng.choice(active), self.minor(80, 400)
            events.append(
                (
                    self.moment(d),
                    "deposit",
                    c,
                    amt,
                    "Card top-up",
                    {"simulate_amount_minor": amt - (amt * 15 // 1000 + 25)},
                )
            )
        events.sort(key=lambda e: e[0])
        for when, kind, c, amt, desc, extra in events:
            self.apply(d, when, kind, c, amt, desc, extra)

        if date.weekday() == 0:  # Monday settlement payouts for merchants
            for m in self.merchants:
                bal = self.balance(m["wallet"])
                if bal > 5_000:
                    self.op(
                        self.moment(d, 5, 7),
                        self.payments.withdraw,
                        self.ctx,
                        m["wallet"],
                        int(bal * rng.uniform(0.72, 0.88)),
                        "EUR",
                        description="Weekly settlement payout",
                        signals={"device_id": m["device"], "ip": "192.0.2.10"},
                    )
        for pid, amt, reason in self.refunds.pop(d, []):
            self.op(
                self.moment(d, 9, 18),
                self.payments.refund,
                self.ctx,
                pid,
                amt,
                reason=reason,
            )
        self.drain(d)

    def drain(self, d: int):
        """Run the day's background jobs (webhook deliveries, workflow runs) as a worker would have."""
        end = min(
            self.today + timedelta(days=d, hours=23, minutes=55),
            datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        with self.clock.at(end):
            jobs.run_pending(
                self.session, limit=20_000, now=end, org_id=self.ctx.org_id
            )

    def morning(self, d: int):
        """Overnight: provider settlements, the nightly reconciliation, and the team's planned changes."""
        rng = self.rng
        for pid, ref, missed in self.pending.pop(d, []):
            with self.clock.at(
                self.today + timedelta(days=d, minutes=rng.randrange(10, 90))
            ):
                op = SandboxProvider.settle(self.session, ref, "succeeded")
                self.session.commit()
                if op is not None and not missed:
                    process_event(
                        self.session,
                        "sandbox",
                        f"evt_sim_{uuid.uuid4().hex[:16]}",
                        "operation.updated",
                        op.result(),
                        pid,
                        {"simulated": True},
                    )
        if d > -RECON_NIGHTS:
            with self.clock.at(
                self.today + timedelta(days=d, hours=2, minutes=rng.randrange(25))
            ):
                self.recon.run(self.system)
        for run_id, approve in self.approvals.pop(d, []):
            with self.clock.at(self.moment(d, 9, 12)):
                try:
                    decide_approval(
                        self.session,
                        self.ctx,
                        run_id,
                        approve,
                        note=(
                            "Checked with the customer by phone"
                            if approve
                            else "Customer withdrew the request"
                        ),
                    )
                except DomainError:
                    self.session.rollback()
        milestone = {
            -60: self.workflow_large_transfers,
            -45: self.workflow_failed_alert,
            -30: self.workflow_triage,
            -21: self.webhook_orders,
            -14: self.webhook_erp,
            -3: self.replay_dead_deliveries,
        }.get(d)
        if milestone:
            milestone(d)
        if d in (-25, -11, 0):
            self.large_transfer_request(d, approve=None if d == 0 else d != -11)
        if d == -18:
            self.large_transfer_request(d, approve=None, amount="420.00")

    # ── platform setup the team did along the way ────────────────────────
    def _workflow(self, d, name, description, graph, template):
        with self.clock.at(self.moment(d, 10, 12)):
            wd = WorkflowDefinition(
                organization_id=self.ctx.org_id,
                environment="sandbox",
                name=name,
                description=description,
                draft_graph=graph,
                template=template,
                created_by=self.ctx.actor,
            )
            self.session.add(wd)
            self.session.commit()
        with self.clock.at(self.moment(d, 13, 16)):
            try:
                publish(self.session, self.ctx, wd.id)
            except DomainError:
                self.session.rollback()
        return wd

    def workflow_large_transfers(self, d):
        t = get_template("approve_large_transfers")
        self.large_wf = self._workflow(
            d, t["name"], t["description"], t["graph"], "approve_large_transfers"
        )

    def workflow_failed_alert(self, d):
        self._workflow(
            d,
            "Alert on failed payments",
            "When a payment fails, record an alert for the support rota.",
            FAILED_ALERT_GRAPH,
            "failed_payment_alert",
        )

    def workflow_triage(self, d):
        t = get_template("review_queue_triage")
        self._workflow(
            d, t["name"], t["description"], t["graph"], "review_queue_triage"
        )

    def large_transfer_request(self, d, approve, amount=None):
        wf = getattr(self, "large_wf", None)
        rich = sorted(
            (c for c in self.customers if c["joined"] <= d - 5),
            key=lambda c: -self.balance(c["wallet"]),
        )[:6]
        if wf is None or len(rich) < 2:
            return
        src, dst = self.rng.sample(rich, 2)
        amount = amount or f"{self.rng.choice([1250, 1480, 2100, 3200])}.00"
        with self.clock.at(self.moment(d, 10, 15)):
            try:
                run = start_run(
                    self.session,
                    self.requester,
                    wf.id,
                    mode="live",
                    input={
                        "source_wallet_id": src["wallet"],
                        "dest_wallet_id": dst["wallet"],
                        "amount": amount,
                        "currency": "EUR",
                    },
                )
            except DomainError:
                self.session.rollback()
                return
        if approve is not None:
            self.approvals.setdefault(d + 1, []).append((run.id, approve))

    def webhook_orders(self, d):
        with self.clock.at(self.moment(d, 10, 16)):
            create_endpoint(
                self.session,
                self.ctx,
                WEBHOOK_ORDERS,
                ["payment.succeeded", "payment.failed", "payment.refunded"],
                "Storefront order service (demo receiver, simulated)",
            )
            self.session.commit()

    def webhook_erp(self, d):
        with self.clock.at(self.moment(d, 10, 16)):
            create_endpoint(
                self.session,
                self.ctx,
                WEBHOOK_ERP,
                ["payment.succeeded", "payment.refunded"],
                "ERP bridge (demo receiver, simulated)",
            )
            self.session.commit()

    def replay_dead_deliveries(self, d):
        from .developers.webhooks import WebhookDelivery

        dead = (
            self.session.execute(
                select(WebhookDelivery.id).where(
                    WebhookDelivery.organization_id == self.ctx.org_id,
                    WebhookDelivery.status == "dead",
                )
            )
            .scalars()
            .all()
        )
        with self.clock.at(self.moment(d, 9, 11)):
            for delivery_id in dead[
                : len(dead) // 2
            ]:  # the rest are still waiting for someone to look
                replay(self.session, self.ctx, delivery_id)
            self.session.commit()

    def receiver(self, url, body, headers, timeout):
        """In-process stand-in for the customers' webhook servers while the demo is generated."""
        if url == WEBHOOK_ERP and self.current_day in ERP_OUTAGE:
            return 503, "Service Unavailable: ERP bridge maintenance"
        if self.rng.random() < 0.01:
            return 502, "Bad Gateway"
        return 200, "ok"

    def apply(self, d, when, kind, c, amt, desc, extra):
        rng = self.rng
        if kind == "deposit":
            p = self.op(
                when,
                self.payments.deposit,
                self.ctx,
                c["wallet"],
                amt,
                "EUR",
                description=desc,
                metadata=extra,
                signals=self.signals(c, day=d),
            )
            if (
                p is not None
                and extra.get("simulate") == "pending"
                and p.status == "processing"
            ):
                # Usually the provider's event arrives; sometimes it is lost and reconciliation catches it.
                self.pending.setdefault(d + rng.choice([1, 1, 2]), []).append(
                    (p.id, p.external_ref, rng.random() < 0.3)
                )
        elif kind == "buy":
            m = extra
            if self.balance(c["wallet"]) < amt:
                return
            p = self.op(
                when,
                self.payments.transfer,
                self.ctx,
                c["wallet"],
                m["wallet"],
                amt,
                "EUR",
                description=f"{m['name']} · {desc}",
                signals=self.signals(
                    c, day=d, abroad=m["cat"] == "travel" and rng.random() < 0.4
                ),
                metadata={"category": m["cat"], "merchant": m["name"]},
            )
            if (
                p is not None
                and p.status == "succeeded"
                and m["cat"] in ("retail", "groceries", "travel")
                and rng.random() < 0.04
            ):
                later = d + rng.randint(1, 6)
                if later < 0:
                    full = rng.random() < 0.6
                    self.refunds.setdefault(later, []).append(
                        (
                            p.id,
                            None if full else amt // 2,
                            rng.choice(
                                [
                                    "Item returned",
                                    "Damaged on arrival",
                                    "Order cancelled",
                                    "Partial return",
                                ]
                            ),
                        )
                    )
        elif kind == "p2p":
            if self.balance(c["wallet"]) < amt:
                return
            self.op(
                when,
                self.payments.transfer,
                self.ctx,
                c["wallet"],
                extra,
                amt,
                "EUR",
                description=desc,
                signals=self.signals(c, mobile=True, day=d),
            )
        elif kind == "withdraw":
            if self.balance(c["wallet"]) < amt + 5_000:
                return
            self.op(
                when,
                self.payments.withdraw,
                self.ctx,
                c["wallet"],
                amt,
                "EUR",
                description=desc,
                signals=self.signals(c, day=d),
            )

    # ── stories the risk team would investigate ──────────────────────────
    def fraud_stories(self):
        rng = self.rng
        # 1. A mule ring: three new accounts on one phone, funded then emptied into one collector.
        ring = []
        for i, name in enumerate(["Marek Dvorak", "Lena Sorensen", "Yusuf Kaya"]):
            with self.clock.at(self.moment(-6, 10, 16)):
                w = self.ledger.create_wallet(
                    self.ctx,
                    "EUR",
                    f"cust_ring_{i}",
                    label=name,
                    daily_limit_minor=500_000,
                )
                screen(self.session, self.ctx, name, subject_ref=w.id)
            ring.append(w.id)
        collector = ring[0]
        for d, w in zip((-5, -5, -4), ring):
            self.op(
                self.moment(d, 11, 15),
                self.payments.deposit,
                self.ctx,
                w,
                180_000 + rng.randrange(40_000),
                "EUR",
                description="Card top-up",
                signals={"device_id": "dev-shared-a52", "ip": "185.220.101.44"},
            )
        for d, w in ((-3, ring[1]), (-2, ring[2])):
            self.op(
                self.moment(d, 1, 4),
                self.payments.transfer,
                self.ctx,
                w,
                collector,
                175_000,
                "EUR",
                description="Payment for goods",
                signals={"device_id": "dev-shared-a52", "ip": "185.220.101.44"},
            )
        self.op(
            self.moment(-1, 2, 4),
            self.payments.withdraw,
            self.ctx,
            collector,
            480_000,
            "EUR",
            description="Transfer to bank account",
            signals={"device_id": "dev-shared-a52", "ip": "185.220.101.44"},
        )
        # 2. Account takeover today: the richest long-standing customer, an unknown phone on their own
        #    mobile network (SIM swap), cashing out most of the balance. Lands in the review queue.
        veterans = [
            c
            for c in self.customers
            if c["joined"] <= -30 and c["new_phone_day"] is None
        ]
        if veterans:
            victim = max(veterans, key=lambda c: self.balance(c["wallet"]))
            bal = self.balance(victim["wallet"])
            if bal > 20_000:
                self.op(
                    None,
                    self.payments.withdraw,
                    self.ctx,
                    victim["wallet"],
                    min(int(bal * 0.9), 450_000),
                    "EUR",
                    description="Transfer to bank account",
                    signals={
                        "device_id": "dev-unknown-pixel",
                        "ip": victim["mobile_ip"],
                    },
                )
        # 3. Card testing just now: rapid tiny top-ups on a fresh account, from the mule ring's phone.
        with self.clock.at(datetime.now(timezone.utc) - timedelta(minutes=40)):
            tester = self.ledger.create_wallet(
                self.ctx, "EUR", "cust_quickpay_77", label="Jordan Quill"
            )
            screen(self.session, self.ctx, "Jordan Quill", subject_ref=tester.id)
        for i in range(9):
            self.op(
                None,
                self.payments.deposit,
                self.ctx,
                tester.id,
                rng.choice([100, 150, 200, 99]),
                "EUR",
                description="Card top-up",
                metadata={"simulate": "fail" if i % 3 else "succeed"},
                signals={"device_id": "dev-shared-a52", "ip": "103.75.190.12"},
            )

    def past_takeover_attempt(self):
        """Forty days ago an attacker tried to empty a customer's wallet; screening blocked it."""
        pool = [
            c
            for c in self.customers
            if c["joined"] <= -45 and c["new_phone_day"] is None
        ]
        target = max(pool, key=lambda c: self.balance(c["wallet"]), default=None)
        if target is None or self.balance(target["wallet"]) < 15_000:
            return
        bal = self.balance(target["wallet"])
        self.op(
            self.moment(-40, 1, 4),
            self.payments.withdraw,
            self.ctx,
            target["wallet"],
            min(int(bal * 0.85), 450_000),
            "EUR",
            description="Transfer to bank account",
            signals={"device_id": "dev-unknown-galaxy", "ip": "91.243.44.17"},
        )

    def work_review_queue(self):
        """Older review cases were worked by the team; recent ones stay open."""
        rows = (
            self.session.execute(
                select(Payment)
                .where(
                    Payment.organization_id == self.ctx.org_id,
                    Payment.environment == "sandbox",
                    Payment.status == "requires_review",
                )
                .order_by(Payment.created_at)
            )
            .scalars()
            .all()
        )
        cutoff = datetime.now(timezone.utc) - timedelta(days=3)
        for p in rows:
            created = _utc(p.created_at)
            if created >= cutoff:
                continue
            decision = fraud_decisions.decision_for_payment(
                self.session, self.ctx, p.id
            )
            # Several independent signals at once is how takeovers look; a lone signal is usually a trip.
            action = (
                "block" if decision is not None and decision.score >= 60 else "approve"
            )
            note = (
                "Customer confirmed by phone: booked while travelling"
                if action == "approve"
                else "Customer did not recognise the device or the withdrawal; card and access reset"
            )
            with self.clock.at(
                min(
                    created + timedelta(hours=self.rng.uniform(0.5, 20)),
                    datetime.now(timezone.utc) - timedelta(hours=1),
                )
            ):
                try:
                    fraud_decisions.decide(
                        self.session,
                        self.ctx,
                        p.id,
                        action,
                        note=note,
                        payment_service=self.payments,
                    )
                except DomainError:
                    self.session.rollback()

    def platform(self):
        # Compliance: a supplier that hits the simulated sanctions list, handled by the team.
        with self.clock.at(self.moment(-30, 10, 16)):
            _, case = screen(
                self.session,
                self.ctx,
                "Acme Shell Holdings Ltd",
                subject_type="business",
            )
        if case is not None:
            case_id = case.id
            with self.clock.at(self.moment(-29, 10, 16)):
                update_case(
                    self.session,
                    self.ctx,
                    case_id,
                    status="closed_confirmed",
                    note="Supplier onboarding rejected; no payments made",
                )
        with self.clock.at(self.moment(-1, 10, 16)):
            screen(self.session, self.ctx, "Pat Example Politician")
        with self.clock.at(self.moment(-70, 10, 16)):
            create_key(self.session, self.ctx, "Storefront backend", role="developer")
        with self.clock.at(self.moment(-20, 10, 16)):
            create_key(
                self.session, self.ctx, "Finance reporting (read-only)", role="viewer"
            )
        self.resolve_reconciliation()
        audit.record(
            self.session,
            self.ctx,
            "demo.seeded",
            "organization",
            self.ctx.org_id,
            dict(self.stats),
        )
        self.session.commit()

    def resolve_reconciliation(self):
        """Differences from earlier nights were looked at and closed with a note; the latest stay open."""
        from .reconciliation.service import ReconciliationItem, ReconciliationRun

        runs = (
            self.session.execute(
                select(ReconciliationRun)
                .where(ReconciliationRun.organization_id == self.ctx.org_id)
                .order_by(ReconciliationRun.started_at)
            )
            .scalars()
            .all()
        )
        notes = {
            "amount_mismatch": "Issuer took a fee at source; customer informed, fee refunded from the fees account",
            "missing_at_provider": "Provider confirmed the settlement on their side; report was delayed",
            "status_mismatch": "Provider corrected the status after our query",
        }
        for run in runs[:-1]:
            items = (
                self.session.execute(
                    select(ReconciliationItem).where(
                        ReconciliationItem.run_id == run.id,
                        ReconciliationItem.resolution == "open",
                    )
                )
                .scalars()
                .all()
            )
            if not items:
                continue
            with self.clock.at(
                _utc(run.started_at)
                + timedelta(hours=7, minutes=self.rng.randrange(50))
            ):
                for item in items:
                    self.recon.resolve_item(
                        self.ctx, item.id, notes.get(item.kind, "Checked and explained")
                    )

    def run(self) -> dict:
        from .developers import webhooks

        bind = self.session.get_bind()
        if bind.dialect.name == "sqlite":
            # Thousands of small commits; skip the per-commit fsync while seeding (dev databases only).
            self.session.execute(text("PRAGMA synchronous=OFF"))
        # Deliveries go to an in-process stand-in receiver; the URLs above don't exist.
        real_post, real_allow = webhooks.http_post, webhooks._allow_private
        webhooks.http_post, webhooks._allow_private = self.receiver, (lambda: True)
        try:
            self.onboard()
            for d in range(-self.days, 1):
                if d == -40:
                    self.past_takeover_attempt()
                self.day(d)
            self.fraud_stories()
            self.drain(0)
            self.work_review_queue()
            self.platform()
        finally:
            webhooks.http_post, webhooks._allow_private = real_post, real_allow
        return dict(self.stats)
