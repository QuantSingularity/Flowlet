"""PaymentService: the payment lifecycle on top of the ledger.

Journal templates (all amounts in the payment currency):

=================  =============================================  ===========================
Payment            On create / approval                           On provider outcome
=================  =============================================  ===========================
deposit            (none until the provider confirms)             succeeded: Dr settlement_cash / Cr wallet
withdrawal         hold:  Dr wallet / Cr held_funds               succeeded: Dr held_funds / Cr settlement_cash
                                                                  failed:    reverse the hold
transfer (allow)   Dr source wallet / Cr destination wallet       n/a (internal)
transfer (review)  hold:  Dr source / Cr held_funds               approve: Dr held_funds / Cr destination
                                                                  block:   reverse the hold
refund (deposit)   Dr wallet / Cr settlement_cash
refund (transfer)  Dr destination / Cr source
=================  =============================================  ===========================

Provider calls happen only after the payment is committed as
``processing``; a crash between the call and recording the outcome is
repaired by reconciliation via ``apply_provider_result``.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy import func, select

from .. import events
from ..errors import Conflict, CurrencyMismatch, NotFound, ValidationFailed
from ..fraud.screen import DefaultScreener, Screener, Screening
from ..ledger.models import JournalEntry
from ..ledger.service import LedgerService, Line
from ..money import normalize_currency
from ..providers.base import PaymentProvider, ProviderError, ProviderResult
from ..providers.sandbox import SandboxProvider
from ..tenancy.context import RequestContext
from .models import Payment, PaymentEvent
from .state import can_transition

logger = logging.getLogger(__name__)


class LimitExceeded(ValidationFailed):
    """The wallet's daily limit would be exceeded."""

    code = "LIMIT_EXCEEDED"


class WalletUnavailable(Conflict):
    """The wallet is not active."""

    code = "WALLET_NOT_ACTIVE"


class PaymentService:
    def __init__(
        self,
        session,
        screener: Optional[Screener] = None,
        providers: Optional[Dict[str, PaymentProvider]] = None,
    ):
        self.session = session
        self.ledger = LedgerService(session)
        self.screener = screener or DefaultScreener()
        self.providers = providers or default_providers()
        from ..fraud.decisions import record_screening

        # fn(session, ctx, payment, screening, signals): persists the explained decision
        self.screening_hooks = [record_screening]

    # ── helpers ─────────────────────────────────────────────────────────
    def get(self, ctx: RequestContext, payment_id: str, lock: bool = False) -> Payment:
        stmt = select(Payment).where(Payment.id == payment_id)
        if lock:
            stmt = stmt.with_for_update()
        p = self.session.execute(stmt).scalar_one_or_none()
        if (
            p is None
            or p.organization_id != ctx.org_id
            or p.environment != ctx.environment
        ):
            raise NotFound("Payment not found")
        return p

    def list(
        self,
        ctx: RequestContext,
        status: Optional[str] = None,
        type_: Optional[str] = None,
        wallet_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Payment]:
        stmt = select(Payment).where(
            Payment.organization_id == ctx.org_id,
            Payment.environment == ctx.environment,
        )
        if status:
            stmt = stmt.where(Payment.status == status)
        if type_:
            stmt = stmt.where(Payment.type == type_)
        if wallet_id:
            stmt = stmt.where(
                (Payment.source_wallet_id == wallet_id)
                | (Payment.dest_wallet_id == wallet_id)
            )
        stmt = (
            stmt.order_by(Payment.created_at.desc(), Payment.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.execute(stmt).scalars())

    def _provider(self, name: str) -> PaymentProvider:
        if name not in self.providers:
            raise ValidationFailed(
                f"Unknown provider '{name}'", code="UNKNOWN_PROVIDER"
            )
        provider = self.providers[name]
        if not getattr(provider, "available", True):
            raise ValidationFailed(
                f"Provider '{name}' is not configured", code="PROVIDER_NOT_CONFIGURED"
            )
        return provider

    def _event(
        self,
        ctx,
        payment,
        kind,
        reason=None,
        data=None,
        from_status=None,
        to_status=None,
    ):
        seq = len(payment.events)
        ev = PaymentEvent(
            payment_id=payment.id,
            seq=seq,
            kind=kind,
            from_status=from_status,
            to_status=to_status,
            reason=reason,
            actor=ctx.actor,
            data=data,
        )
        self.session.add(ev)
        payment.events.append(ev)
        return ev

    def _transition(
        self, ctx, payment: Payment, target: str, reason: str = None, data=None
    ):
        if not can_transition(payment.status, target):
            raise Conflict(
                f"Payment cannot move from {payment.status} to {target}",
                code="INVALID_TRANSITION",
            )
        previous = payment.status
        payment.status = target
        self._event(ctx, payment, "transition", reason, data, previous, target)
        events.emit(
            self.session, ctx, f"payment.{target}", {"payment": payment.to_dict()}
        )

    def _wallet_active(self, ctx, wallet_id: str, currency: str, lock: bool = False):
        w = self.ledger.wallet(wallet_id, ctx, lock=lock)
        if w.status != "active":
            raise WalletUnavailable(f"Wallet {w.id} is {w.status}")
        if w.currency != currency:
            raise CurrencyMismatch(
                f"Wallet {w.id} is {w.currency}, payment is {currency}"
            )
        return w

    def _check_daily_limit(self, wallet, amount_minor: int):
        if wallet.daily_limit_minor is None:
            return
        since = datetime.now(timezone.utc) - timedelta(days=1)
        used = (
            self.session.execute(
                select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
                    Payment.source_wallet_id == wallet.id,
                    Payment.created_at >= since,
                    Payment.status.in_(
                        (
                            "processing",
                            "requires_review",
                            "succeeded",
                            "partially_refunded",
                        )
                    ),
                )
            ).scalar()
            or 0
        )
        if used + amount_minor > wallet.daily_limit_minor:
            raise LimitExceeded()

    def _new_payment(self, ctx, type_, amount_minor, currency, **kw) -> Payment:
        if not isinstance(amount_minor, int) or amount_minor <= 0:
            raise ValidationFailed("amount must be greater than zero")
        p = Payment(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            type=type_,
            status="created",
            amount_minor=amount_minor,
            currency=currency,
            created_by=ctx.actor,
            **kw,
        )
        self.session.add(p)
        self.session.flush()
        self._event(ctx, p, "transition", "Payment created", None, None, "created")
        return p

    def _screen(self, ctx, payment, signals) -> Screening:
        screening = self.screener.screen(self.session, ctx, payment, signals or {})
        payment.risk_score = screening.score
        payment.risk_band = screening.band
        self._event(
            ctx, payment, "fraud_screening", screening.explanation, screening.to_dict()
        )
        for hook in self.screening_hooks:
            hook(self.session, ctx, payment, screening, signals or {})
        return screening

    def _block(self, ctx, payment, screening):
        payment.failure_code = "FRAUD_BLOCKED"
        payment.failure_message = screening.explanation
        self._transition(ctx, payment, "failed", "Blocked by fraud screening")

    def _entries(self, payment) -> List[JournalEntry]:
        return list(
            self.session.execute(
                select(JournalEntry)
                .where(JournalEntry.payment_id == payment.id)
                .order_by(JournalEntry.posted_at, JournalEntry.id)
            ).scalars()
        )

    def _sys(self, ctx, currency):
        return self.ledger.ensure_system_accounts(ctx, currency)

    def _post(self, ctx, payment, kind, lines, memo=None):
        entry = self.ledger.post(
            ctx,
            kind,
            lines,
            reference=payment.id,
            payment_id=payment.id,
            memo=memo,
            commit=False,
        )
        self._event(
            ctx,
            payment,
            "journal_posted",
            memo or kind,
            {"entry_id": entry.id, "kind": kind},
        )
        events.emit(
            self.session, ctx, "journal_entry.posted", {"entry": entry.to_dict()}
        )
        return entry

    def _reverse_open_holds(self, ctx, payment, reason):
        reversed_ids = {e.reverses_id for e in self._entries(payment) if e.reverses_id}
        for e in self._entries(payment):
            if e.kind.endswith("_hold") and e.id not in reversed_ids:
                rev = self.ledger.reverse(ctx, e.id, reason, commit=False)
                self._event(
                    ctx,
                    payment,
                    "journal_posted",
                    reason,
                    {"entry_id": rev.id, "kind": "reversal"},
                )

    def _wallet(self, ctx, wallet_id):
        return self.ledger.wallet(wallet_id, ctx)

    # ── create ──────────────────────────────────────────────────────────
    def deposit(
        self,
        ctx,
        wallet_id: str,
        amount_minor: int,
        currency: str,
        provider: str = "sandbox",
        description: str = None,
        metadata: dict = None,
        signals: dict = None,
        idempotency_key: str = None,
    ) -> Payment:
        currency = normalize_currency(currency)
        self._provider(provider)
        self._wallet_active(ctx, wallet_id, currency)
        p = self._new_payment(
            ctx,
            "deposit",
            amount_minor,
            currency,
            dest_wallet_id=wallet_id,
            provider=provider,
            description=description,
            meta=metadata or {},
            idempotency_key=idempotency_key,
        )
        s = self._screen(ctx, p, signals)
        if s.band == "block":
            self._block(ctx, p, s)
            self.session.commit()
            return p
        if s.band == "review":
            self._transition(ctx, p, "requires_review", s.explanation)
            self.session.commit()
            return p
        self._transition(ctx, p, "processing", "Sent to provider")
        self.session.commit()
        return self._call_provider(ctx, p, "charge")

    def withdraw(
        self,
        ctx,
        wallet_id: str,
        amount_minor: int,
        currency: str,
        provider: str = "sandbox",
        description: str = None,
        metadata: dict = None,
        signals: dict = None,
        idempotency_key: str = None,
    ) -> Payment:
        currency = normalize_currency(currency)
        self._provider(provider)
        w = self._wallet_active(ctx, wallet_id, currency, lock=True)
        self._check_daily_limit(w, amount_minor)
        p = self._new_payment(
            ctx,
            "withdrawal",
            amount_minor,
            currency,
            source_wallet_id=wallet_id,
            provider=provider,
            description=description,
            meta=metadata or {},
            idempotency_key=idempotency_key,
        )
        s = self._screen(ctx, p, signals)
        if s.band == "block":
            self._block(ctx, p, s)
            self.session.commit()
            return p
        sys = self._sys(ctx, currency)
        self._post(
            ctx,
            p,
            "withdrawal_hold",
            [
                Line(w.ledger_account_id, "debit", amount_minor, currency),
                Line(sys["held_funds"].id, "credit", amount_minor, currency),
            ],
            memo="Funds held for withdrawal",
        )
        if s.band == "review":
            self._transition(ctx, p, "requires_review", s.explanation)
            self.session.commit()
            return p
        self._transition(ctx, p, "processing", "Sent to provider")
        self.session.commit()
        return self._call_provider(ctx, p, "payout")

    def transfer(
        self,
        ctx,
        source_wallet_id: str,
        dest_wallet_id: str,
        amount_minor: int,
        currency: str,
        description: str = None,
        metadata: dict = None,
        signals: dict = None,
        idempotency_key: str = None,
    ) -> Payment:
        currency = normalize_currency(currency)
        if source_wallet_id == dest_wallet_id:
            raise ValidationFailed("Source and destination wallets must differ")
        src = self._wallet_active(ctx, source_wallet_id, currency, lock=True)
        dst = self._wallet_active(ctx, dest_wallet_id, currency)
        self._check_daily_limit(src, amount_minor)
        if src.balance_minor < amount_minor:
            from ..errors import InsufficientFunds

            raise InsufficientFunds()
        p = self._new_payment(
            ctx,
            "transfer",
            amount_minor,
            currency,
            source_wallet_id=src.id,
            dest_wallet_id=dst.id,
            provider="internal",
            description=description,
            meta=metadata or {},
            idempotency_key=idempotency_key,
        )
        s = self._screen(ctx, p, signals)
        if s.band == "block":
            self._block(ctx, p, s)
            self.session.commit()
            return p
        if s.band == "review":
            sys = self._sys(ctx, currency)
            self._post(
                ctx,
                p,
                "transfer_hold",
                [
                    Line(src.ledger_account_id, "debit", amount_minor, currency),
                    Line(sys["held_funds"].id, "credit", amount_minor, currency),
                ],
                memo="Funds held pending fraud review",
            )
            self._transition(ctx, p, "requires_review", s.explanation)
            self.session.commit()
            return p
        self._post(
            ctx,
            p,
            "transfer",
            [
                Line(src.ledger_account_id, "debit", amount_minor, currency),
                Line(dst.ledger_account_id, "credit", amount_minor, currency),
            ],
        )
        self._transition(ctx, p, "succeeded", "Internal transfer settled")
        self.session.commit()
        return p

    # ── provider outcomes ───────────────────────────────────────────────
    def _call_provider(self, ctx, payment: Payment, operation: str) -> Payment:
        provider = self._provider(payment.provider)
        try:
            if operation == "refund":
                original = self.get(ctx, payment.original_payment_id)
                result = provider.refund(self.session, payment, original)
            else:
                result = getattr(provider, operation)(self.session, payment)
        except ProviderError as exc:
            # Unknown outcome: stays processing; reconciliation resolves it.
            self._event(
                ctx,
                payment,
                "provider_call",
                f"{operation} error: {exc}",
                {"operation": operation, "error": str(exc)},
            )
            self.session.commit()
            return payment
        self._event(
            ctx,
            payment,
            "provider_call",
            f"{provider.name}.{operation} → {result.status}",
            {
                "operation": operation,
                "status": result.status,
                "external_ref": result.external_ref,
                "simulated": provider.simulated,
            },
        )
        if result.external_ref and not payment.external_ref:
            payment.external_ref = result.external_ref
        self.session.flush()
        return self.apply_provider_result(
            ctx, payment, result, source="provider_response"
        )

    def apply_provider_result(
        self, ctx, payment: Payment, result: ProviderResult, source: str = "webhook"
    ) -> Payment:
        """Apply a provider outcome idempotently. Illegal or stale outcomes are recorded, not applied."""
        if result.status == "pending":
            self.session.commit()
            return payment
        target = "succeeded" if result.status == "succeeded" else "failed"
        if payment.status == target or payment.status not in ("processing",):
            if payment.status != target:
                self._event(
                    ctx,
                    payment,
                    "ignored",
                    f"{source}: {result.status} ignored while {payment.status}",
                    {"status": result.status, "external_ref": result.external_ref},
                )
            self.session.commit()
            return payment
        currency = payment.currency
        sys = self._sys(ctx, currency)
        if payment.type == "deposit":
            if target == "succeeded":
                w = self._wallet(ctx, payment.dest_wallet_id)
                self._post(
                    ctx,
                    payment,
                    "deposit",
                    [
                        Line(
                            sys["settlement_cash"].id,
                            "debit",
                            payment.amount_minor,
                            currency,
                        ),
                        Line(
                            w.ledger_account_id,
                            "credit",
                            payment.amount_minor,
                            currency,
                        ),
                    ],
                    memo="Deposit settled",
                )
        elif payment.type == "withdrawal":
            if target == "succeeded":
                self._post(
                    ctx,
                    payment,
                    "withdrawal",
                    [
                        Line(
                            sys["held_funds"].id,
                            "debit",
                            payment.amount_minor,
                            currency,
                        ),
                        Line(
                            sys["settlement_cash"].id,
                            "credit",
                            payment.amount_minor,
                            currency,
                        ),
                    ],
                    memo="Withdrawal paid out",
                )
            else:
                self._reverse_open_holds(ctx, payment, "Withdrawal failed at provider")
        elif payment.type == "refund":
            if target == "succeeded":
                self._post_refund(ctx, payment)
        if target == "failed":
            payment.failure_code = result.failure_code or "PROVIDER_FAILED"
            payment.failure_message = result.failure_message
        self._transition(
            ctx,
            payment,
            target,
            f"{source}: provider reported {result.status}",
            {"external_ref": result.external_ref},
        )
        if payment.type == "refund" and target == "succeeded":
            self._mark_original_refunded(ctx, payment)
        self.session.commit()
        return payment

    # ── review decisions ────────────────────────────────────────────────
    def decide_review(
        self, ctx, payment_id: str, decision: str, reason: str = None
    ) -> Payment:
        if decision not in ("approve", "block"):
            raise ValidationFailed("decision must be 'approve' or 'block'")
        p = self.get(ctx, payment_id, lock=True)
        if p.status != "requires_review":
            raise Conflict(
                f"Payment is {p.status}, not awaiting review", code="NOT_IN_REVIEW"
            )
        note = reason or f"Analyst decision: {decision}"
        if decision == "block":
            self._reverse_open_holds(ctx, p, note)
            p.failure_code = "FRAUD_BLOCKED"
            p.failure_message = note
            self._transition(ctx, p, "cancelled", note)
            self.session.commit()
            return p
        if p.type == "transfer":
            sys = self._sys(ctx, p.currency)
            dst = self._wallet(ctx, p.dest_wallet_id)
            self._post(
                ctx,
                p,
                "transfer_release",
                [
                    Line(sys["held_funds"].id, "debit", p.amount_minor, p.currency),
                    Line(dst.ledger_account_id, "credit", p.amount_minor, p.currency),
                ],
                memo="Held funds released after review",
            )
            self._transition(ctx, p, "succeeded", note)
            self.session.commit()
            return p
        self._transition(ctx, p, "processing", note)
        self.session.commit()
        return self._call_provider(
            ctx, p, "charge" if p.type == "deposit" else "payout"
        )

    # ── refunds and reversals ───────────────────────────────────────────
    def refund(
        self,
        ctx,
        payment_id: str,
        amount_minor: Optional[int] = None,
        reason: str = None,
        idempotency_key: str = None,
    ) -> Payment:
        original = self.get(ctx, payment_id, lock=True)
        if original.type not in ("deposit", "transfer"):
            raise Conflict(
                "Only deposits and transfers can be refunded", code="NOT_REFUNDABLE"
            )
        if original.status not in ("succeeded", "partially_refunded"):
            raise Conflict(
                f"Payment is {original.status}; only settled payments can be refunded",
                code="NOT_REFUNDABLE",
            )
        amount = original.refundable_minor if amount_minor is None else amount_minor
        if not isinstance(amount, int) or amount <= 0:
            raise ValidationFailed("Refund amount must be greater than zero")
        pending = (
            self.session.execute(
                select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
                    Payment.original_payment_id == original.id,
                    Payment.type == "refund",
                    Payment.status.in_(("processing", "created")),
                )
            ).scalar()
            or 0
        )
        if amount > original.refundable_minor - pending:
            raise ValidationFailed(
                "Refund exceeds the refundable amount", code="REFUND_EXCEEDS_PAYMENT"
            )
        if original.type == "deposit":
            w = self._wallet(ctx, original.dest_wallet_id)
            if w.balance_minor < amount:
                from ..errors import InsufficientFunds

                raise InsufficientFunds("Wallet balance is below the refund amount")
        r = self._new_payment(
            ctx,
            "refund",
            amount,
            original.currency,
            source_wallet_id=original.dest_wallet_id,
            dest_wallet_id=original.source_wallet_id,
            provider=original.provider,
            original_payment_id=original.id,
            description=reason or f"Refund of {original.id}",
            meta={},
            idempotency_key=idempotency_key,
        )
        if original.type == "transfer":
            self._post_refund(ctx, r)
            self._transition(ctx, r, "succeeded", reason or "Refund settled")
            self._mark_original_refunded(ctx, r)
            self.session.commit()
            return r
        self._transition(ctx, r, "processing", "Refund sent to provider")
        self.session.commit()
        return self._call_provider(ctx, r, "refund")

    def _post_refund(self, ctx, refund: Payment):
        original = self.get(ctx, refund.original_payment_id)
        c = refund.currency
        if original.type == "transfer":
            src = self._wallet(ctx, original.dest_wallet_id)
            dst = self._wallet(ctx, original.source_wallet_id)
            lines = [
                Line(src.ledger_account_id, "debit", refund.amount_minor, c),
                Line(dst.ledger_account_id, "credit", refund.amount_minor, c),
            ]
        else:
            sys = self._sys(ctx, c)
            w = self._wallet(ctx, original.dest_wallet_id)
            lines = [
                Line(w.ledger_account_id, "debit", refund.amount_minor, c),
                Line(sys["settlement_cash"].id, "credit", refund.amount_minor, c),
            ]
        self._post(ctx, refund, "refund", lines, memo=f"Refund of {original.id}")

    def _mark_original_refunded(self, ctx, refund: Payment):
        original = self.get(ctx, refund.original_payment_id)
        original.refunded_minor = (original.refunded_minor or 0) + refund.amount_minor
        target = (
            "refunded"
            if original.refunded_minor >= original.amount_minor
            else "partially_refunded"
        )
        self._transition(
            ctx,
            original,
            target,
            f"Refund {refund.id}",
            {"refund_id": refund.id, "amount_minor": refund.amount_minor},
        )

    def reverse(self, ctx, payment_id: str, reason: str) -> Payment:
        if not reason:
            raise ValidationFailed("A reason is required to reverse a payment")
        p = self.get(ctx, payment_id, lock=True)
        if p.status != "succeeded" or (p.refunded_minor or 0) > 0:
            raise Conflict(
                "Only settled payments without refunds can be reversed",
                code="NOT_REVERSIBLE",
            )
        reversed_ids = {e.reverses_id for e in self._entries(p) if e.reverses_id}
        for e in self._entries(p):
            if e.reverses_id is None and e.id not in reversed_ids:
                rev = self.ledger.reverse(ctx, e.id, reason, commit=False)
                self._event(
                    ctx,
                    p,
                    "journal_posted",
                    reason,
                    {"entry_id": rev.id, "kind": "reversal"},
                )
        self._transition(ctx, p, "reversed", reason)
        self.session.commit()
        return p

    def find_by_external_ref(
        self, ctx, provider: str, external_ref: str
    ) -> Optional[Payment]:
        return self.session.execute(
            select(Payment).where(
                Payment.organization_id == ctx.org_id,
                Payment.environment == ctx.environment,
                Payment.provider == provider,
                Payment.external_ref == external_ref,
            )
        ).scalar_one_or_none()

    def trace(self, ctx, payment_id: str) -> dict:
        p = self.get(ctx, payment_id)
        return {
            "payment": p.to_dict(include_events=True),
            "journal_entries": [e.to_dict() for e in self._entries(p)],
            "refunds": [
                r.to_dict()
                for r in self.session.execute(
                    select(Payment).where(Payment.original_payment_id == p.id)
                ).scalars()
            ],
        }


def default_providers() -> Dict[str, PaymentProvider]:
    providers: Dict[str, PaymentProvider] = {"sandbox": SandboxProvider()}
    try:
        from ..providers.stripe import StripeProvider

        providers["stripe"] = StripeProvider()
    except Exception as exc:  # stripe adapter is optional until configured
        logger.info("Stripe provider not available: %s", exc)
    return providers
