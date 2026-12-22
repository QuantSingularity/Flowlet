"""Developer platform routes: webhook endpoints, deliveries, events, usage."""

from flask import request
from sqlalchemy import select

from ...models.database import db
from .. import audit
from ..developers import usage as usage_mod
from ..developers import webhooks as wh
from ..errors import ValidationFailed
from . import api_v2
from .context import require
from .util import body, paging


@api_v2.get("/webhook-endpoints")
@require("developers:manage")
def list_endpoints(ctx):
    rows = db.session.execute(
        select(wh.WebhookEndpoint)
        .where(
            wh.WebhookEndpoint.organization_id == ctx.org_id,
            wh.WebhookEndpoint.environment == ctx.environment,
        )
        .order_by(wh.WebhookEndpoint.created_at.desc())
    ).scalars()
    return {"data": [e.to_dict() for e in rows], "event_types": wh.ALL_EVENTS}


@api_v2.post("/webhook-endpoints")
@require("developers:manage")
def create_endpoint(ctx):
    data = body()
    if not data.get("url"):
        raise ValidationFailed("url is required")
    ep, secret = wh.create_endpoint(
        db.session, ctx, data["url"], data.get("event_types"), data.get("description")
    )
    audit.record(
        db.session,
        ctx,
        "webhook_endpoint.created",
        "webhook_endpoint",
        ep.id,
        {"url": ep.url},
    )
    db.session.commit()
    return {**ep.to_dict(), "secret": secret}, 201


@api_v2.get("/webhook-endpoints/<endpoint_id>")
@require("developers:manage")
def get_endpoint(ctx, endpoint_id):
    return wh.get_endpoint(db.session, ctx, endpoint_id).to_dict()


@api_v2.patch("/webhook-endpoints/<endpoint_id>")
@require("developers:manage")
def update_endpoint(ctx, endpoint_id):
    ep = wh.update_endpoint(db.session, ctx, endpoint_id, body())
    audit.record(
        db.session,
        ctx,
        "webhook_endpoint.updated",
        "webhook_endpoint",
        ep.id,
        {"url": ep.url, "enabled": ep.enabled},
    )
    db.session.commit()
    return ep.to_dict()


@api_v2.delete("/webhook-endpoints/<endpoint_id>")
@require("developers:manage")
def disable_endpoint(ctx, endpoint_id):
    # endpoints are disabled, not deleted, so their delivery history stays reviewable
    ep = wh.update_endpoint(db.session, ctx, endpoint_id, {"enabled": False})
    audit.record(
        db.session, ctx, "webhook_endpoint.disabled", "webhook_endpoint", ep.id, {}
    )
    db.session.commit()
    return ep.to_dict()


@api_v2.post("/webhook-endpoints/<endpoint_id>/rotate-secret")
@require("developers:manage")
def rotate_endpoint_secret(ctx, endpoint_id):
    ep, secret = wh.rotate_secret(db.session, ctx, endpoint_id)
    audit.record(
        db.session,
        ctx,
        "webhook_endpoint.secret_rotated",
        "webhook_endpoint",
        ep.id,
        {},
    )
    db.session.commit()
    return {**ep.to_dict(), "secret": secret}


@api_v2.post("/webhook-endpoints/<endpoint_id>/test")
@require("developers:manage")
def test_endpoint(ctx, endpoint_id):
    d = wh.send_test(db.session, ctx, endpoint_id)
    db.session.commit()
    return d.to_dict(), 202


@api_v2.get("/webhook-deliveries")
@require("developers:manage")
def list_deliveries(ctx):
    limit, offset = paging()
    stmt = (
        select(wh.WebhookDelivery, wh.OutboxEvent)
        .join(wh.OutboxEvent, wh.OutboxEvent.id == wh.WebhookDelivery.event_id)
        .where(
            wh.WebhookDelivery.organization_id == ctx.org_id,
            wh.WebhookDelivery.environment == ctx.environment,
        )
    )
    if request.args.get("endpoint_id"):
        stmt = stmt.where(wh.WebhookDelivery.endpoint_id == request.args["endpoint_id"])
    if request.args.get("status"):
        stmt = stmt.where(wh.WebhookDelivery.status == request.args["status"])
    rows = db.session.execute(
        stmt.order_by(wh.WebhookDelivery.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return {"data": [d.to_dict(event=e) for d, e in rows]}


@api_v2.post("/webhook-deliveries/<delivery_id>/replay")
@require("developers:manage")
def replay_delivery(ctx, delivery_id):
    d = wh.replay(db.session, ctx, delivery_id)
    audit.record(
        db.session,
        ctx,
        "webhook_delivery.replayed",
        "webhook_delivery",
        d.replay_of,
        {"new": d.id},
    )
    db.session.commit()
    return d.to_dict(), 202


@api_v2.get("/events")
@require("developers:manage")
def list_events(ctx):
    limit, offset = paging()
    stmt = select(wh.OutboxEvent).where(
        wh.OutboxEvent.organization_id == ctx.org_id,
        wh.OutboxEvent.environment == ctx.environment,
    )
    if request.args.get("type"):
        stmt = stmt.where(wh.OutboxEvent.type == request.args["type"])
    rows = db.session.execute(
        stmt.order_by(wh.OutboxEvent.created_at.desc()).limit(limit).offset(offset)
    ).scalars()
    return {"data": [e.to_dict() for e in rows]}


@api_v2.get("/usage")
@require("developers:manage")
def get_usage(ctx):
    try:
        days = min(max(int(request.args.get("days", 30)), 1), 90)
    except ValueError:
        raise ValidationFailed("days must be an integer")
    return usage_mod.usage(db.session, ctx, days)
