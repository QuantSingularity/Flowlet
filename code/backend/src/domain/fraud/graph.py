"""Entity graph around a payment, built with NetworkX from the org's own records.

Nodes: wallets, customers (owner_ref), devices, IP addresses and related
payments. Two payments are related when they share a wallet, device or IP
within the lookback window.
"""

from datetime import datetime, timedelta, timezone

import networkx as nx
from sqlalchemy import or_, select

from ..ledger.models import Wallet
from ..money import from_minor
from ..payments.models import Payment
from .models import Sighting


def build_case_graph(
    session, ctx, payment: Payment, days: int = 30, max_payments: int = 40
) -> dict:
    g = nx.Graph()
    since = datetime.now(timezone.utc) - timedelta(days=days)
    scope_p = (
        Payment.organization_id == ctx.org_id,
        Payment.environment == ctx.environment,
    )
    scope_s = (
        Sighting.organization_id == ctx.org_id,
        Sighting.environment == ctx.environment,
    )

    added = set()

    def add_payment(p, focus=False):
        added.add(p.id)
        g.add_node(
            f"payment:{p.id}",
            type="payment",
            label=p.id,
            focus=focus,
            status=p.status,
            amount=from_minor(p.amount_minor, p.currency),
            currency=p.currency,
            risk=p.risk_score,
        )
        for wid in (p.source_wallet_id, p.dest_wallet_id):
            if wid:
                w = session.get(Wallet, wid)
                g.add_node(
                    f"wallet:{wid}", type="wallet", label=w.label or wid if w else wid
                )
                g.add_edge(f"payment:{p.id}", f"wallet:{wid}", kind="moves_funds")
                if w:
                    g.add_node(
                        f"customer:{w.owner_ref}", type="customer", label=w.owner_ref
                    )
                    g.add_edge(f"wallet:{wid}", f"customer:{w.owner_ref}", kind="owns")

    add_payment(payment, focus=True)
    sightings = list(
        session.execute(
            select(Sighting).where(*scope_s, Sighting.payment_id == payment.id)
        ).scalars()
    )
    devices = {s.device_hash for s in sightings if s.device_hash}
    ips = {s.ip for s in sightings if s.ip}
    if devices or ips:
        conds = []
        if devices:
            conds.append(Sighting.device_hash.in_(devices))
        if ips:
            conds.append(Sighting.ip.in_(ips))
        related = list(
            session.execute(
                select(Sighting)
                .where(*scope_s, or_(*conds), Sighting.seen_at >= since)
                .limit(max_payments * 2)
            ).scalars()
        )
    else:
        related = sightings
    for s in related:
        if s.device_hash:
            g.add_node(
                f"device:{s.device_hash[:12]}",
                type="device",
                label=f"device {s.device_hash[:8]}",
            )
            if s.payment_id:
                g.add_edge(
                    f"payment:{s.payment_id}",
                    f"device:{s.device_hash[:12]}",
                    kind="used_device",
                )
        if s.ip:
            g.add_node(f"ip:{s.ip}", type="ip", label=s.ip)
            if s.payment_id:
                g.add_edge(f"payment:{s.payment_id}", f"ip:{s.ip}", kind="from_ip")
        if s.payment_id and s.payment_id not in added:
            other = session.get(Payment, s.payment_id)
            if other is not None and other.organization_id == ctx.org_id:
                add_payment(other)
    wallets = [w for w in (payment.source_wallet_id, payment.dest_wallet_id) if w]
    if wallets:
        for p in session.execute(
            select(Payment)
            .where(
                *scope_p,
                Payment.created_at >= since,
                Payment.id != payment.id,
                or_(
                    Payment.source_wallet_id.in_(wallets),
                    Payment.dest_wallet_id.in_(wallets),
                ),
            )
            .order_by(Payment.created_at.desc())
            .limit(max_payments)
        ).scalars():
            if p.id not in added:
                add_payment(p)

    customers = [n for n, d in g.nodes(data=True) if d.get("type") == "customer"]
    shared_devices = [
        n
        for n, d in g.nodes(data=True)
        if d.get("type") == "device"
        and len(
            {c for c in nx.node_connected_component(g, n) if c.startswith("customer:")}
        )
        > 1
    ]
    return {
        "nodes": [{"id": n, **d} for n, d in g.nodes(data=True)],
        "edges": [{"source": a, "target": b, **d} for a, b, d in g.edges(data=True)],
        "summary": {
            "customers": len(customers),
            "devices": sum(
                1 for _, d in g.nodes(data=True) if d.get("type") == "device"
            ),
            "ips": sum(1 for _, d in g.nodes(data=True) if d.get("type") == "ip"),
            "related_payments": sum(
                1 for _, d in g.nodes(data=True) if d.get("type") == "payment"
            )
            - 1,
            "shared_devices": len(shared_devices),
        },
    }
