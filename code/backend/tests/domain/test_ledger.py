import pytest

from src.domain import errors
from src.domain.ledger.service import Line
from src.domain.money import from_minor, to_minor


def _fund(ledger, ctx, wallet, amount):
    sys = ledger.ensure_system_accounts(ctx, wallet.currency)
    return ledger.post(
        ctx,
        "deposit",
        [
            Line(sys["settlement_cash"].id, "debit", amount, wallet.currency),
            Line(wallet.ledger_account_id, "credit", amount, wallet.currency),
        ],
    )


def test_money_roundtrip():
    assert to_minor("10.50", "EUR") == 1050
    assert to_minor("1000", "JPY") == 1000
    assert to_minor("1.234", "BHD") == 1234
    assert from_minor(1050, "EUR") == "10.50"
    assert from_minor(1000, "JPY") == "1000"
    assert from_minor(5, "BHD") == "0.005"
    with pytest.raises(errors.InvalidAmount):
        to_minor("10.001", "EUR")
    with pytest.raises(errors.InvalidAmount):
        to_minor(10.5, "EUR")
    with pytest.raises(errors.InvalidCurrency):
        to_minor("1", "EURO")


def test_unbalanced_entry_rejected(ledger, ctx):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="cust_1")
    sys = ledger.ensure_system_accounts(ctx, "EUR")
    with pytest.raises(errors.UnbalancedEntry):
        ledger.post(
            ctx,
            "deposit",
            [
                Line(sys["settlement_cash"].id, "debit", 100, "EUR"),
                Line(w.ledger_account_id, "credit", 90, "EUR"),
            ],
        )


def test_balance_checked_per_currency(ledger, ctx):
    eur = ledger.ensure_system_accounts(ctx, "EUR")
    usd = ledger.ensure_system_accounts(ctx, "USD")
    with pytest.raises(errors.UnbalancedEntry):
        ledger.post(
            ctx,
            "fx",
            [
                Line(eur["settlement_cash"].id, "debit", 100, "EUR"),
                Line(usd["suspense"].id, "credit", 100, "USD"),
            ],
        )


def test_line_currency_must_match_account(ledger, ctx):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="cust_1")
    usd = ledger.ensure_system_accounts(ctx, "USD")
    with pytest.raises(errors.CurrencyMismatch):
        ledger.post(
            ctx,
            "deposit",
            [
                Line(usd["settlement_cash"].id, "debit", 100, "USD"),
                Line(w.ledger_account_id, "credit", 100, "USD"),
            ],
        )


def test_posting_updates_wallet_projection(ledger, ctx):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="cust_1")
    entry = _fund(ledger, ctx, w, 10_000)
    assert ledger.wallet_balance(w.id) == 10_000
    assert len(entry.postings) == 2
    assert entry.posted_at is not None


def test_overdraft_rejected(ledger, ctx):
    a = ledger.create_wallet(ctx, "EUR", owner_ref="a")
    b = ledger.create_wallet(ctx, "EUR", owner_ref="b")
    _fund(ledger, ctx, a, 500)
    with pytest.raises(errors.InsufficientFunds):
        ledger.post(
            ctx,
            "transfer",
            [
                Line(a.ledger_account_id, "debit", 501, "EUR"),
                Line(b.ledger_account_id, "credit", 501, "EUR"),
            ],
        )
    assert ledger.wallet_balance(a.id) == 500
    assert ledger.wallet_balance(b.id) == 0


def test_posted_rows_immutable(ledger, ctx, db):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="cust_1")
    entry = _fund(ledger, ctx, w, 100)
    entry.postings[0].amount_minor = 999
    with pytest.raises(errors.ImmutableRecord):
        db.session.flush()
    db.session.rollback()
    db.session.delete(entry)
    with pytest.raises(errors.ImmutableRecord):
        db.session.flush()
    db.session.rollback()


def test_reverse_creates_mirror_entry(ledger, ctx):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="cust_1")
    entry = _fund(ledger, ctx, w, 2_500)
    rev = ledger.reverse(ctx, entry.id, reason="duplicate deposit")
    assert rev.reverses_id == entry.id
    assert ledger.wallet_balance(w.id) == 0
    with pytest.raises(errors.Conflict):
        ledger.reverse(ctx, entry.id, reason="again")


def test_verify_detects_projection_drift(ledger, ctx, db):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="cust_1")
    _fund(ledger, ctx, w, 100)
    assert ledger.verify(ctx) == []
    acct = ledger.account(w.ledger_account_id)
    acct.balance_minor = 50  # simulate drift outside the ledger
    db.session.commit()
    issues = ledger.verify(ctx)
    assert issues and issues[0]["type"] == "projection_drift"


def test_trial_balance_nets_to_zero(ledger, ctx):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="cust_1")
    _fund(ledger, ctx, w, 700)
    tb = ledger.trial_balance(ctx)
    eur = tb["EUR"]
    assert eur["total_debits_minor"] == eur["total_credits_minor"] == 700


def test_tenant_isolation_on_post(ledger, ctx, other_ctx):
    w = ledger.create_wallet(ctx, "EUR", owner_ref="cust_1")
    sys_other = ledger.ensure_system_accounts(other_ctx, "EUR")
    with pytest.raises(errors.NotFound):
        ledger.post(
            other_ctx,
            "deposit",
            [
                Line(sys_other["settlement_cash"].id, "debit", 100, "EUR"),
                Line(w.ledger_account_id, "credit", 100, "EUR"),
            ],
        )
