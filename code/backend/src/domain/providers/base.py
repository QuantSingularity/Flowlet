"""Payment provider interface."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ProviderResult:
    status: str  # succeeded | failed | pending
    external_ref: Optional[str] = None
    amount_minor: Optional[int] = None
    currency: Optional[str] = None
    failure_code: Optional[str] = None
    failure_message: Optional[str] = None
    raw: dict = field(default_factory=dict)


class ProviderError(Exception):
    """The provider could not be reached or returned an unexpected error."""


class PaymentProvider:
    name = "base"
    simulated = False

    def charge(self, session, payment) -> ProviderResult:  # money in
        raise NotImplementedError

    def payout(self, session, payment) -> ProviderResult:  # money out
        raise NotImplementedError

    def refund(self, session, payment, original=None) -> ProviderResult:
        raise NotImplementedError

    def fetch(self, session, ctx, external_ref: str) -> Optional[ProviderResult]:
        """Return the provider's current view of an operation (for reconciliation)."""
        raise NotImplementedError

    def list_since(self, session, ctx, since=None) -> list:
        """Return provider operations for reconciliation (list of ProviderResult)."""
        raise NotImplementedError
