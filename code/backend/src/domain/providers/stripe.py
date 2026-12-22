"""Stripe adapter (live integration; not simulated).

Requires ``STRIPE_SECRET_KEY``; placeholder keys (``sk_test_placeholder``,
``sk_test_mock_key``) count as not configured. Every call passes the Flowlet
payment id as Stripe's idempotency key and in metadata, so webhooks and
reconciliation can always link back.
"""

import os
from datetime import datetime
from typing import Optional

from .base import PaymentProvider, ProviderError, ProviderResult

_PLACEHOLDERS = {"", "sk_test_placeholder", "sk_test_mock_key"}

EVENT_STATUS = {
    "payment_intent.succeeded": "succeeded",
    "payment_intent.payment_failed": "failed",
    "payment_intent.canceled": "failed",
    "payout.paid": "succeeded",
    "payout.failed": "failed",
    "refund.updated": None,  # status taken from the object
    "charge.refund.updated": None,
}


def _key() -> str:
    return os.environ.get("STRIPE_SECRET_KEY", "")


class StripeProvider(PaymentProvider):
    name = "stripe"
    simulated = False

    @property
    def available(self) -> bool:
        return _key() not in _PLACEHOLDERS

    def _stripe(self):
        if not self.available:
            raise ProviderError("Stripe is not configured (set STRIPE_SECRET_KEY)")
        import stripe

        stripe.api_key = _key()
        return stripe

    @staticmethod
    def _meta(payment) -> dict:
        return {
            "flowlet_payment_id": payment.id,
            "flowlet_org": payment.organization_id,
            "flowlet_env": payment.environment,
        }

    @staticmethod
    def _result(obj, status_map=None) -> ProviderResult:
        status = obj.get("status")
        mapped = (status_map or {}).get(status, status)
        if mapped not in ("succeeded", "failed"):
            mapped = "pending"
        return ProviderResult(
            status=mapped,
            external_ref=obj.get("id"),
            amount_minor=obj.get("amount"),
            currency=(obj.get("currency") or "").upper() or None,
            failure_code=(obj.get("last_payment_error") or {}).get("code"),
            failure_message=(obj.get("last_payment_error") or {}).get("message"),
            raw={"id": obj.get("id"), "status": status},
        )

    def charge(self, session, payment) -> ProviderResult:
        stripe = self._stripe()
        pm = (payment.meta or {}).get("payment_method")
        if not pm:
            raise ProviderError(
                "metadata.payment_method is required for Stripe deposits"
            )
        try:
            intent = stripe.PaymentIntent.create(
                amount=payment.amount_minor,
                currency=payment.currency.lower(),
                payment_method=pm,
                confirm=True,
                metadata=self._meta(payment),
                automatic_payment_methods={"enabled": True, "allow_redirects": "never"},
                idempotency_key=payment.id,
            )
        except stripe.error.CardError as exc:
            return ProviderResult(
                status="failed",
                failure_code=exc.code,
                failure_message=str(exc.user_message),
            )
        except stripe.error.StripeError as exc:
            raise ProviderError(str(exc))
        return self._result(
            intent, {"requires_payment_method": "failed", "canceled": "failed"}
        )

    def payout(self, session, payment) -> ProviderResult:
        stripe = self._stripe()
        try:
            payout = stripe.Payout.create(
                amount=payment.amount_minor,
                currency=payment.currency.lower(),
                metadata=self._meta(payment),
                idempotency_key=payment.id,
            )
        except stripe.error.StripeError as exc:
            raise ProviderError(str(exc))
        return self._result(
            payout, {"paid": "succeeded", "failed": "failed", "canceled": "failed"}
        )

    def refund(self, session, payment, original=None) -> ProviderResult:
        stripe = self._stripe()
        if original is None or not original.external_ref:
            raise ProviderError("Original Stripe payment reference is missing")
        try:
            refund = stripe.Refund.create(
                payment_intent=original.external_ref,
                amount=payment.amount_minor,
                metadata=self._meta(payment),
                idempotency_key=payment.id,
            )
        except stripe.error.StripeError as exc:
            raise ProviderError(str(exc))
        return self._result(refund)

    def fetch(self, session, ctx, external_ref: str) -> Optional[ProviderResult]:
        stripe = self._stripe()
        try:
            if external_ref.startswith("po_"):
                return self._result(
                    stripe.Payout.retrieve(external_ref), {"paid": "succeeded"}
                )
            if external_ref.startswith("re_"):
                return self._result(stripe.Refund.retrieve(external_ref))
            return self._result(
                stripe.PaymentIntent.retrieve(external_ref),
                {"requires_payment_method": "failed", "canceled": "failed"},
            )
        except stripe.error.InvalidRequestError:
            return None
        except stripe.error.StripeError as exc:
            raise ProviderError(str(exc))

    def list_since(self, session, ctx, since: Optional[datetime] = None) -> list:
        stripe = self._stripe()
        params = {"limit": 100}
        if since is not None:
            params["created"] = {"gte": int(since.timestamp())}
        out = []
        for intent in stripe.PaymentIntent.list(**params).auto_paging_iter():
            meta = intent.get("metadata") or {}
            if (
                meta.get("flowlet_org") == ctx.org_id
                and meta.get("flowlet_env") == ctx.environment
            ):
                r = self._result(
                    intent, {"requires_payment_method": "failed", "canceled": "failed"}
                )
                r.raw["payment_id"] = meta.get("flowlet_payment_id")
                out.append(r)
        return out


def parse_event(event: dict):
    """Map a verified Stripe event to (ProviderResult, payment_id_hint) or None if irrelevant."""
    etype = event.get("type", "")
    if etype not in EVENT_STATUS:
        return None
    obj = (event.get("data") or {}).get("object") or {}
    status = EVENT_STATUS[etype] or {
        "succeeded": "succeeded",
        "failed": "failed",
        "canceled": "failed",
    }.get(obj.get("status"), "pending")
    meta = obj.get("metadata") or {}
    return (
        ProviderResult(
            status=status,
            external_ref=obj.get("id"),
            amount_minor=obj.get("amount"),
            currency=(obj.get("currency") or "").upper() or None,
            raw={"event_type": etype},
        ),
        meta.get("flowlet_payment_id"),
    )
