"""LedgerService: the only code path allowed to change balances.

Every money movement is a journal entry whose postings balance per
currency. Affected accounts are locked in a stable (sorted id) order to
avoid deadlocks, the cached balance projection is updated in the same
transaction, and wallet accounts may never go below zero.
"""

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from sqlalchemy import func, select

from ..errors import (
    Conflict,
    CurrencyMismatch,
    InsufficientFunds,
    NotFound,
    UnbalancedEntry,
    ValidationFailed,
)
from ..money import normalize_currency
from ..tenancy.context import RequestContext
from .models import JournalEntry, LedgerAccount, Posting, Wallet

SYSTEM_ACCOUNTS = {
    # key: (code, name, type)
    "settlement_cash": ("1000", "Settlement cash", "asset"),
    "fx_clearing": ("1900", "FX clearing", "asset"),
    "held_funds": ("2100", "Funds held for review or payout", "liability"),
    "suspense": ("2900", "Suspense", "liability"),
    "fees_revenue": ("4000", "Fee revenue", "revenue"),
}


@dataclass(frozen=True)
class Line:
    account_id: str
    direction: str  # "debit" | "credit"
    amount_minor: int
    currency: str


def _signed(account: LedgerAccount, direction: str, amount: int) -> int:
    if account.debit_normal:
        return amount if direction == "debit" else -amount
    return amount if direction == "credit" else -amount


class LedgerService:
    def __init__(self, session):
        self.session = session

    # ── accounts ────────────────────────────────────────────────────────
    def account(
        self, account_id: str, ctx: Optional[RequestContext] = None
    ) -> LedgerAccount:
        acct = self.session.get(LedgerAccount, account_id)
        if acct is None or (
            ctx
            and (
                acct.organization_id != ctx.org_id
                or acct.environment != ctx.environment
            )
        ):
            raise NotFound("Ledger account not found")
        return acct

    def ensure_system_accounts(
        self, ctx: RequestContext, currency: str
    ) -> Dict[str, LedgerAccount]:
        currency = normalize_currency(currency)
        existing = {
            a.system_key: a
            for a in self.session.execute(
                select(LedgerAccount).where(
                    LedgerAccount.organization_id == ctx.org_id,
                    LedgerAccount.environment == ctx.environment,
                    LedgerAccount.currency == currency,
                    LedgerAccount.system_key.isnot(None),
                )
            ).scalars()
        }
        for key, (code, name, typ) in SYSTEM_ACCOUNTS.items():
            if key not in existing:
                acct = LedgerAccount(
                    organization_id=ctx.org_id,
                    environment=ctx.environment,
                    code=code,
                    name=name,
                    type=typ,
                    currency=currency,
                    system_key=key,
                )
                self.session.add(acct)
                existing[key] = acct
        self.session.flush()
        return existing

    def create_wallet(
        self,
        ctx: RequestContext,
        currency: str,
        owner_ref: str,
        label: Optional[str] = None,
        daily_limit_minor: Optional[int] = None,
        commit: bool = True,
    ) -> Wallet:
        currency = normalize_currency(currency)
        if not owner_ref or len(owner_ref) > 120:
            raise ValidationFailed("owner_ref is required (max 120 characters)")
        self.ensure_system_accounts(ctx, currency)
        acct = LedgerAccount(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            code="2000-pending",
            name=f"Customer funds · {label or owner_ref}",
            type="liability",
            currency=currency,
        )
        self.session.add(acct)
        self.session.flush()
        acct.code = f"2000-{acct.id[3:15]}"
        wallet = Wallet(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            owner_ref=owner_ref,
            label=label,
            currency=currency,
            ledger_account_id=acct.id,
            daily_limit_minor=daily_limit_minor,
        )
        self.session.add(wallet)
        self.session.flush()
        if commit:
            self.session.commit()
        return wallet

    def wallet(
        self, wallet_id: str, ctx: Optional[RequestContext] = None, lock: bool = False
    ) -> Wallet:
        stmt = select(Wallet).where(Wallet.id == wallet_id)
        if lock:
            stmt = stmt.with_for_update()
        w = self.session.execute(stmt).scalar_one_or_none()
        if w is None or (
            ctx
            and (w.organization_id != ctx.org_id or w.environment != ctx.environment)
        ):
            raise NotFound("Wallet not found")
        return w

    def wallet_balance(self, wallet_id: str) -> int:
        return self.wallet(wallet_id).balance_minor

    # ── posting ─────────────────────────────────────────────────────────
    def post(
        self,
        ctx: RequestContext,
        kind: str,
        lines: Iterable[Line],
        reference: Optional[str] = None,
        payment_id: Optional[str] = None,
        memo: Optional[str] = None,
        reverses_id: Optional[str] = None,
        commit: bool = True,
    ) -> JournalEntry:
        lines = list(lines)
        if len(lines) < 2:
            raise UnbalancedEntry("A journal entry needs at least two lines")
        totals = defaultdict(lambda: [0, 0])
        for ln in lines:
            if ln.direction not in ("debit", "credit"):
                raise ValidationFailed(f"Invalid direction '{ln.direction}'")
            if not isinstance(ln.amount_minor, int) or ln.amount_minor <= 0:
                raise ValidationFailed("Posting amounts must be positive integers")
            totals[normalize_currency(ln.currency)][
                0 if ln.direction == "debit" else 1
            ] += ln.amount_minor
        for ccy, (dr, cr) in totals.items():
            if dr != cr:
                raise UnbalancedEntry(f"{ccy} debits {dr} ≠ credits {cr}")

        # Lock affected accounts in a stable order to avoid deadlocks.
        ids = sorted({ln.account_id for ln in lines})
        accounts = {
            a.id: a
            for a in self.session.execute(
                select(LedgerAccount)
                .where(LedgerAccount.id.in_(ids))
                .order_by(LedgerAccount.id)
                .with_for_update()
            ).scalars()
        }
        for aid in ids:
            acct = accounts.get(aid)
            if (
                acct is None
                or acct.organization_id != ctx.org_id
                or acct.environment != ctx.environment
            ):
                raise NotFound("Ledger account not found")
        for ln in lines:
            if accounts[ln.account_id].currency != normalize_currency(ln.currency):
                raise CurrencyMismatch(
                    f"Account {accounts[ln.account_id].code} is {accounts[ln.account_id].currency}, line is {ln.currency}"
                )

        delta = defaultdict(int)
        for ln in lines:
            delta[ln.account_id] += _signed(
                accounts[ln.account_id], ln.direction, ln.amount_minor
            )
        wallet_accounts = set(
            self.session.execute(
                select(Wallet.ledger_account_id).where(
                    Wallet.ledger_account_id.in_(ids)
                )
            ).scalars()
        )
        for aid, d in delta.items():
            if aid in wallet_accounts and accounts[aid].balance_minor + d < 0:
                raise InsufficientFunds()

        entry = JournalEntry(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            kind=kind,
            reference=reference,
            payment_id=payment_id,
            memo=memo,
            reverses_id=reverses_id,
            created_by=ctx.actor,
        )
        self.session.add(entry)
        self.session.flush()
        for i, ln in enumerate(lines):
            self.session.add(
                Posting(
                    entry_id=entry.id,
                    seq=i,
                    organization_id=ctx.org_id,
                    environment=ctx.environment,
                    ledger_account_id=ln.account_id,
                    direction=ln.direction,
                    amount_minor=ln.amount_minor,
                    currency=normalize_currency(ln.currency),
                )
            )
        for aid, d in delta.items():
            accounts[aid].balance_minor += d
        self.session.flush()
        self.session.refresh(entry)
        if commit:
            self.session.commit()
        return entry

    def entry(self, ctx: RequestContext, entry_id: str) -> JournalEntry:
        e = self.session.get(JournalEntry, entry_id)
        if (
            e is None
            or e.organization_id != ctx.org_id
            or e.environment != ctx.environment
        ):
            raise NotFound("Journal entry not found")
        return e

    def reverse(
        self, ctx: RequestContext, entry_id: str, reason: str, commit: bool = True
    ) -> JournalEntry:
        original = self.entry(ctx, entry_id)
        if original.reverses_id is not None:
            raise Conflict("A reversal cannot itself be reversed; post a new entry")
        already = self.session.execute(
            select(JournalEntry.id).where(JournalEntry.reverses_id == entry_id)
        ).first()
        if already:
            raise Conflict("Journal entry is already reversed")
        lines = [
            Line(
                p.ledger_account_id,
                "credit" if p.direction == "debit" else "debit",
                p.amount_minor,
                p.currency,
            )
            for p in original.postings
        ]
        return self.post(
            ctx,
            "reversal",
            lines,
            reference=original.reference,
            payment_id=original.payment_id,
            memo=reason,
            reverses_id=original.id,
            commit=commit,
        )

    # ── reporting and integrity ─────────────────────────────────────────
    def entries(
        self,
        ctx: RequestContext,
        limit: int = 50,
        offset: int = 0,
        account_id: Optional[str] = None,
        payment_id: Optional[str] = None,
    ) -> List[JournalEntry]:
        stmt = select(JournalEntry).where(
            JournalEntry.organization_id == ctx.org_id,
            JournalEntry.environment == ctx.environment,
        )
        if payment_id:
            stmt = stmt.where(JournalEntry.payment_id == payment_id)
        if account_id:
            stmt = stmt.where(
                JournalEntry.id.in_(
                    select(Posting.entry_id).where(
                        Posting.ledger_account_id == account_id
                    )
                )
            )
        stmt = stmt.order_by(JournalEntry.posted_at.desc(), JournalEntry.id.desc())
        return list(self.session.execute(stmt.limit(limit).offset(offset)).scalars())

    def accounts(self, ctx: RequestContext) -> List[LedgerAccount]:
        return list(
            self.session.execute(
                select(LedgerAccount)
                .where(
                    LedgerAccount.organization_id == ctx.org_id,
                    LedgerAccount.environment == ctx.environment,
                )
                .order_by(LedgerAccount.currency, LedgerAccount.code)
            ).scalars()
        )

    def trial_balance(self, ctx: RequestContext) -> Dict[str, dict]:
        rows = self.session.execute(
            select(Posting.currency, Posting.direction, func.sum(Posting.amount_minor))
            .where(
                Posting.organization_id == ctx.org_id,
                Posting.environment == ctx.environment,
            )
            .group_by(Posting.currency, Posting.direction)
        ).all()
        out: Dict[str, dict] = defaultdict(
            lambda: {"total_debits_minor": 0, "total_credits_minor": 0}
        )
        for ccy, direction, total in rows:
            out[ccy][
                "total_debits_minor" if direction == "debit" else "total_credits_minor"
            ] = int(total or 0)
        for ccy, v in out.items():
            v["balanced"] = v["total_debits_minor"] == v["total_credits_minor"]
        return dict(out)

    def verify(self, ctx: RequestContext) -> List[dict]:
        """Return integrity issues: projection drift and unbalanced entries."""
        issues: List[dict] = []
        sums = defaultdict(int)
        rows = self.session.execute(
            select(
                Posting.ledger_account_id,
                Posting.direction,
                func.sum(Posting.amount_minor),
            )
            .where(
                Posting.organization_id == ctx.org_id,
                Posting.environment == ctx.environment,
            )
            .group_by(Posting.ledger_account_id, Posting.direction)
        ).all()
        accts = {a.id: a for a in self.accounts(ctx)}
        for aid, direction, total in rows:
            sums[aid] += _signed(accts[aid], direction, int(total or 0))
        for aid, acct in accts.items():
            if sums.get(aid, 0) != acct.balance_minor:
                issues.append(
                    {
                        "type": "projection_drift",
                        "account_id": aid,
                        "code": acct.code,
                        "projection_minor": acct.balance_minor,
                        "postings_minor": sums.get(aid, 0),
                    }
                )
        per_entry = defaultdict(int)
        for eid, ccy, direction, total in self.session.execute(
            select(
                Posting.entry_id,
                Posting.currency,
                Posting.direction,
                func.sum(Posting.amount_minor),
            )
            .where(
                Posting.organization_id == ctx.org_id,
                Posting.environment == ctx.environment,
            )
            .group_by(Posting.entry_id, Posting.currency, Posting.direction)
        ).all():
            per_entry[(eid, ccy)] += int(total) if direction == "debit" else -int(total)
        for (eid, ccy), net in per_entry.items():
            if net != 0:
                issues.append(
                    {
                        "type": "unbalanced_entry",
                        "entry_id": eid,
                        "currency": ccy,
                        "net_minor": net,
                    }
                )
        return issues
