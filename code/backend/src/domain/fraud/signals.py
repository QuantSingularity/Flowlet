"""Behavioural, device and graph-derived features for fraud screening.

All features are computed from the organization's own records; device ids
are stored only as SHA-256 hashes salted with the org id.
"""

import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from .models import Sighting


def device_hash(org_id: str, device_id: str) -> str:
    return hashlib.sha256(f"{org_id}:{device_id}".encode()).hexdigest()


def _owner(session, ctx, payment):
    from ..ledger.models import Wallet

    wallet_id = payment.source_wallet_id or payment.dest_wallet_id
    w = session.get(Wallet, wallet_id) if wallet_id else None
    return (w.owner_ref if w else None), wallet_id


def device_features(session, ctx, payment, signals: dict) -> dict:
    owner, _ = _owner(session, ctx, payment)
    feats = {}
    scope = (
        Sighting.organization_id == ctx.org_id,
        Sighting.environment == ctx.environment,
    )
    device_id = signals.get("device_id")
    if device_id:
        h = device_hash(ctx.org_id, device_id)
        seen_for_owner = (
            session.execute(
                select(func.count(Sighting.id)).where(
                    *scope, Sighting.device_hash == h, Sighting.owner_ref == owner
                )
            ).scalar()
            or 0
        )
        owners = (
            session.execute(
                select(func.count(func.distinct(Sighting.owner_ref))).where(
                    *scope, Sighting.device_hash == h, Sighting.owner_ref != owner
                )
            ).scalar()
            or 0
        )
        has_history = (
            session.execute(
                select(func.count(Sighting.id)).where(
                    *scope, Sighting.owner_ref == owner
                )
            ).scalar()
            or 0
        )
        feats["new_device"] = bool(has_history and not seen_for_owner)
        feats["device_shared_owners"] = int(owners) + 1 if owners else 0
    ip = signals.get("ip")
    if ip:
        seen_ip = (
            session.execute(
                select(func.count(Sighting.id)).where(
                    *scope, Sighting.ip == ip, Sighting.owner_ref == owner
                )
            ).scalar()
            or 0
        )
        has_history = (
            session.execute(
                select(func.count(Sighting.id)).where(
                    *scope, Sighting.owner_ref == owner, Sighting.ip.isnot(None)
                )
            ).scalar()
            or 0
        )
        feats["new_ip"] = bool(has_history and not seen_ip)
    return feats


def graph_features(session, ctx, payment, signals: dict) -> dict:
    """Counterparty structure: how many distinct wallets paid the destination recently."""
    from ..payments.models import Payment

    if not payment.dest_wallet_id or payment.type != "transfer":
        return {}
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    fan_in = (
        session.execute(
            select(func.count(func.distinct(Payment.source_wallet_id))).where(
                Payment.organization_id == ctx.org_id,
                Payment.environment == ctx.environment,
                Payment.dest_wallet_id == payment.dest_wallet_id,
                Payment.type == "transfer",
                Payment.created_at >= since,
                Payment.id != payment.id,
            )
        ).scalar()
        or 0
    )
    return {"dest_fan_in_24h": int(fan_in) + 1}


def record_sighting(session, ctx, payment, signals: dict) -> None:
    owner, wallet_id = _owner(session, ctx, payment)
    device_id = signals.get("device_id")
    if not device_id and not signals.get("ip"):
        return
    h = device_hash(ctx.org_id, device_id) if device_id else None
    session.add(
        Sighting(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            owner_ref=owner,
            wallet_id=wallet_id,
            device_hash=h,
            ip=signals.get("ip") or None,
            payment_id=payment.id,
        )
    )
    if h:
        from .models import Device

        dev = session.execute(
            select(Device).where(
                Device.organization_id == ctx.org_id,
                Device.environment == ctx.environment,
                Device.device_hash == h,
            )
        ).scalar_one_or_none()
        if dev is None:
            session.add(
                Device(
                    organization_id=ctx.org_id,
                    environment=ctx.environment,
                    device_hash=h,
                )
            )
        else:
            dev.last_seen = datetime.now(timezone.utc)
