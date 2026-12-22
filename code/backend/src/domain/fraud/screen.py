"""Fraud screening for platform payments.

``DefaultScreener`` uses the ml_services ensemble when a model is active and
always evaluates the platform's own behavioural rules over real payment
history. The final score is the higher of the two. Bands: score >= 75
block, >= 40 review, otherwise allow.
"""

import logging
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy import func, select

from ..money import from_minor

logger = logging.getLogger(__name__)

BLOCK_AT = 75
REVIEW_AT = 40
SYNTHETIC_MODEL_CAP = BLOCK_AT - 1


def band_for(score: int) -> str:
    if score >= BLOCK_AT:
        return "block"
    if score >= REVIEW_AT:
        return "review"
    return "allow"


@dataclass
class RuleHit:
    code: str
    points: int
    detail: str

    def to_dict(self) -> dict:
        return {"code": self.code, "points": self.points, "detail": self.detail}


@dataclass
class Screening:
    score: int
    band: str
    model_version: str = "rules-only"
    mode: str = "rules_only"
    features: dict = field(default_factory=dict)
    rules: List[RuleHit] = field(default_factory=list)
    explanation: str = ""
    latency_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "band": self.band,
            "model_version": self.model_version,
            "mode": self.mode,
            "features": self.features,
            "rules": [r.to_dict() for r in self.rules],
            "explanation": self.explanation,
            "latency_ms": round(self.latency_ms, 2),
        }


class Screener:
    def screen(
        self, session, ctx, payment, signals: Optional[dict] = None
    ) -> Screening:
        raise NotImplementedError


class StaticScreener(Screener):
    """Fixed outcome. Used in tests and sandbox simulations."""

    def __init__(self, score: int = 5):
        self.score = score

    def screen(self, session, ctx, payment, signals=None) -> Screening:
        return Screening(
            score=self.score,
            band=band_for(self.score),
            model_version="static",
            mode="static",
            explanation=f"Static screener score {self.score}",
        )


class RuleEvaluator:
    """Behavioural rules over the org's own payment history."""

    def __init__(self, extra_feature_fns=None):
        self.extra_feature_fns = extra_feature_fns or []

    def features(self, session, ctx, payment, signals: dict) -> dict:
        from ..payments.models import Payment

        wallet_id = payment.source_wallet_id or payment.dest_wallet_id
        now = datetime.now(timezone.utc)
        feats = {"amount_minor": payment.amount_minor, "type": payment.type}
        if not wallet_id:
            return feats
        side = (
            Payment.source_wallet_id
            if payment.source_wallet_id
            else Payment.dest_wallet_id
        )
        history = list(
            session.execute(
                select(Payment.amount_minor)
                .where(
                    side == wallet_id,
                    Payment.id != payment.id,
                    Payment.status.in_(
                        ("succeeded", "partially_refunded", "refunded", "processing")
                    ),
                )
                .order_by(Payment.created_at.desc())
                .limit(50)
            ).scalars()
        )
        feats["history_count"] = len(history)
        if len(history) >= 5:
            mean = statistics.fmean(history)
            sd = statistics.pstdev(history) or max(mean * 0.1, 1)
            feats["amount_zscore"] = round((payment.amount_minor - mean) / sd, 2)
        recent = (
            session.execute(
                select(func.count(Payment.id)).where(
                    side == wallet_id,
                    Payment.id != payment.id,
                    Payment.created_at >= now - timedelta(minutes=10),
                )
            ).scalar()
            or 0
        )
        feats["velocity_10m"] = int(recent)
        for fn in self.extra_feature_fns:
            try:
                feats.update(fn(session, ctx, payment, signals) or {})
            except Exception as exc:  # a broken signal must not break payments
                logger.warning("feature function %s failed: %s", fn, exc)
        return feats

    def evaluate(self, feats: dict) -> List[RuleHit]:
        hits: List[RuleHit] = []
        z = feats.get("amount_zscore")
        if z is not None and z >= 4:
            hits.append(
                RuleHit(
                    "amount_spike", 35, f"Amount is {z}σ above this wallet's history"
                )
            )
        elif z is not None and z >= 2.5:
            hits.append(
                RuleHit(
                    "amount_unusual", 20, f"Amount is {z}σ above this wallet's history"
                )
            )
        v = feats.get("velocity_10m", 0)
        if v >= 10:
            hits.append(
                RuleHit(
                    "velocity_high", 35, f"{v} payments on this wallet in 10 minutes"
                )
            )
        elif v >= 5:
            hits.append(
                RuleHit(
                    "velocity_elevated",
                    15,
                    f"{v} payments on this wallet in 10 minutes",
                )
            )
        if feats.get("new_device"):
            hits.append(RuleHit("new_device", 20, "First payment from this device"))
        if feats.get("new_ip"):
            hits.append(RuleHit("new_ip", 10, "First payment from this IP address"))
        shared = feats.get("device_shared_owners", 0)
        if shared >= 3:
            hits.append(
                RuleHit(
                    "device_shared", 30, f"Device used by {shared} different customers"
                )
            )
        elif shared == 2:
            hits.append(RuleHit("device_shared", 15, "Device used by another customer"))
        fan_in = feats.get("dest_fan_in_24h", 0)
        if fan_in >= 8:
            hits.append(
                RuleHit(
                    "fan_in", 25, f"Destination received from {fan_in} wallets in 24h"
                )
            )
        if feats.get("history_count", 0) == 0 and feats.get("type") == "withdrawal":
            hits.append(
                RuleHit("first_withdrawal", 10, "First withdrawal from this wallet")
            )
        return hits


class DefaultScreener(Screener):
    def __init__(self, rules: Optional[RuleEvaluator] = None, use_ml: bool = True):
        if rules is None:
            from .signals import device_features, graph_features

            rules = RuleEvaluator(extra_feature_fns=[device_features, graph_features])
        self.rules = rules
        self.use_ml = use_ml

    def _ml_score(self, ctx, payment, signals):
        if not self.use_ml:
            return None, None, None
        try:
            from ...services.ml_gateway import get_ml, ml_enabled
        except Exception:
            return None, None, None
        if not ml_enabled():
            return None, None, None
        try:
            service = get_ml().fraud
            if not getattr(service, "model_ready", False):
                return None, None, None
            alert = service.detect(
                {
                    "transaction_id": payment.id,
                    "user_id": f"{ctx.org_id}:{payment.source_wallet_id or payment.dest_wallet_id}",
                    "amount": from_minor(payment.amount_minor, payment.currency),
                    "currency": payment.currency,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "channel": payment.type,
                    "device_fingerprint": signals.get("device_id"),
                    "ip_address": signals.get("ip"),
                },
                None,
                record=False,
            )
            if (alert.metadata or {}).get("mode") != "model":
                return None, None, None
            score = int(round(alert.risk_score * 100))
            source = (getattr(service, "_last_training", None) or {}).get(
                "training_source"
            )
            if source == "synthetic":
                # A model that has only seen generated data may flag for review, never block alone.
                score = min(score, SYNTHETIC_MODEL_CAP)
            return score, alert.model_version, alert.explanation
        except Exception as exc:
            logger.warning("ML scoring unavailable, using rules only: %s", exc)
            return None, None, None

    def screen(self, session, ctx, payment, signals=None) -> Screening:
        started = time.perf_counter()
        signals = signals or {}
        feats = self.rules.features(session, ctx, payment, signals)
        hits = sorted(self.rules.evaluate(feats), key=lambda h: -h.points)
        rule_score = min(100, sum(h.points for h in hits))
        ml_score, version, _ = self._ml_score(ctx, payment, signals)
        score = max(rule_score, ml_score) if ml_score is not None else rule_score
        reasons = [h.detail for h in hits[:3]]
        explanation = "; ".join(reasons) if reasons else "No risk signals triggered"
        if ml_score is not None:
            explanation = f"Model score {ml_score}. " + explanation
        return Screening(
            score=score,
            band=band_for(score),
            model_version=version or "rules-only",
            mode="model+rules" if ml_score is not None else "rules_only",
            features=feats,
            rules=hits,
            explanation=explanation,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
