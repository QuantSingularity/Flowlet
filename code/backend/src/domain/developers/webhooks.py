"""Outbound webhooks via a transactional outbox.

Every domain event is written to ``outbox_events`` in the same transaction as
the change. For each enabled endpoint subscribed to that event type a
``webhook_deliveries`` row and a ``webhook.deliver`` job are created, so a
delivery is attempted if and only if the change committed. Deliveries are
signed ``Flowlet-Signature: t=<unix>,v1=<hex HMAC-SHA256(secret, "t.body")>``
and retried with the job queue's backoff; failed deliveries can be replayed.
"""

import hashlib
import hmac
import ipaddress
import json
import secrets
import socket
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import current_app, has_app_context
from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    select,
)

from ...models.database import Base
from .. import events, jobs, new_id
from ..errors import NotFound, ValidationFailed

ALL_EVENTS = (
    "payment.created",
    "payment.pending",
    "payment.processing",
    "payment.requires_review",
    "payment.succeeded",
    "payment.failed",
    "payment.cancelled",
    "payment.partially_refunded",
    "payment.refunded",
    "payment.reversed",
    "journal_entry.posted",
    "reconciliation.completed",
)
MAX_ATTEMPTS = 8


def utcnow():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat() if dt else None


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"

    id = Column(String(40), primary_key=True, default=lambda: new_id("we"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    url = Column(String(500), nullable=False)
    description = Column(String(200), nullable=True)
    event_types = Column(JSON, nullable=False, default=list)
    # The signing secret must be readable to sign; it is never returned after creation/rotation.
    secret = Column(String(80), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    created_by = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "url": self.url,
            "description": self.description,
            "event_types": self.event_types or [],
            "enabled": self.enabled,
            "secret_hint": f"whsec_…{self.secret[-4:]}",
            "created_by": self.created_by,
            "created_at": _iso(self.created_at),
        }


class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    id = Column(String(40), primary_key=True, default=lambda: new_id("evt"))
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    type = Column(String(60), nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        Index(
            "ix_outbox_org_env_created", "organization_id", "environment", "created_at"
        ),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "type": self.type,
            "data": self.payload,
            "created_at": _iso(self.created_at),
        }


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id = Column(String(40), primary_key=True, default=lambda: new_id("wd"))
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    endpoint_id = Column(
        String(40), ForeignKey("webhook_endpoints.id"), nullable=False, index=True
    )
    event_id = Column(
        String(40), ForeignKey("outbox_events.id"), nullable=False, index=True
    )
    status = Column(
        String(20), nullable=False, default="pending"
    )  # pending | succeeded | failed | dead
    attempts = Column(Integer, nullable=False, default=0)
    last_status_code = Column(Integer, nullable=True)
    last_error = Column(Text, nullable=True)
    last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    duration_ms = Column(Integer, nullable=True)
    replay_of = Column(String(40), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self, event=None):
        out = {
            "id": self.id,
            "endpoint_id": self.endpoint_id,
            "event_id": self.event_id,
            "status": self.status,
            "attempts": self.attempts,
            "last_status_code": self.last_status_code,
            "last_error": self.last_error,
            "last_attempt_at": _iso(self.last_attempt_at),
            "duration_ms": self.duration_ms,
            "replay_of": self.replay_of,
            "created_at": _iso(self.created_at),
        }
        if event is not None:
            out["event"] = event.to_dict()
        return out


# --------------------------------------------------------------------------- endpoints


def _allow_private() -> bool:
    return bool(
        has_app_context() and current_app.config.get("WEBHOOK_ALLOW_PRIVATE_TARGETS")
    )


def validate_url(url: str, environment: str) -> str:
    url = (url or "").strip()
    p = urlparse(url)
    if p.scheme not in ("https", "http") or not p.hostname:
        raise ValidationFailed("url must be an absolute http(s) URL")
    if environment == "live" and p.scheme != "https":
        raise ValidationFailed("Live webhook endpoints must use https")
    if len(url) > 500:
        raise ValidationFailed("url is too long")
    if not _allow_private():
        _reject_private_host(p.hostname)
    return url


def _reject_private_host(host: str):
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise ValidationFailed(f"Can't resolve host '{host}'")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            raise ValidationFailed(
                "Webhook URLs can't point at private or internal addresses"
            )


def _event_types(value):
    if value in (None, [], "*"):
        return ["*"]
    if not isinstance(value, list) or any(
        v not in ALL_EVENTS and v != "*" for v in value
    ):
        raise ValidationFailed(
            f"event_types must be a list drawn from: {', '.join(ALL_EVENTS)}"
        )
    return sorted(set(value))


def create_endpoint(session, ctx, url, event_types=None, description=None):
    secret = "whsec_" + secrets.token_urlsafe(32)
    ep = WebhookEndpoint(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        url=validate_url(url, ctx.environment),
        event_types=_event_types(event_types),
        description=(description or "")[:200] or None,
        secret=secret,
        created_by=ctx.actor,
    )
    session.add(ep)
    session.flush()
    return ep, secret


def get_endpoint(session, ctx, endpoint_id) -> WebhookEndpoint:
    ep = session.get(WebhookEndpoint, endpoint_id)
    if (
        ep is None
        or ep.organization_id != ctx.org_id
        or ep.environment != ctx.environment
    ):
        raise NotFound("Webhook endpoint not found")
    return ep


def update_endpoint(session, ctx, endpoint_id, data):
    ep = get_endpoint(session, ctx, endpoint_id)
    if "url" in data:
        ep.url = validate_url(data["url"], ctx.environment)
    if "event_types" in data:
        ep.event_types = _event_types(data["event_types"])
    if "enabled" in data:
        ep.enabled = bool(data["enabled"])
    if "description" in data:
        ep.description = (data["description"] or "")[:200] or None
    return ep


def rotate_secret(session, ctx, endpoint_id):
    ep = get_endpoint(session, ctx, endpoint_id)
    ep.secret = "whsec_" + secrets.token_urlsafe(32)
    return ep, ep.secret


def get_delivery(session, ctx, delivery_id) -> WebhookDelivery:
    d = session.get(WebhookDelivery, delivery_id)
    if d is None or d.organization_id != ctx.org_id or d.environment != ctx.environment:
        raise NotFound("Delivery not found")
    return d


# --------------------------------------------------------------------------- outbox + delivery


def sign(secret: str, body: bytes, ts: int = None) -> str:
    ts = ts or int(time.time())
    mac = hmac.new(
        secret.encode(), f"{ts}.".encode() + body, hashlib.sha256
    ).hexdigest()
    return f"t={ts},v1={mac}"


def http_post(url, body: bytes, headers: dict, timeout: float):  # replaced in tests
    import requests

    resp = requests.post(
        url, data=body, headers=headers, timeout=timeout, allow_redirects=False
    )
    return resp.status_code, resp.text[:500]


def _schedule(session, ep, event, replay_of=None) -> WebhookDelivery:
    d = WebhookDelivery(
        organization_id=ep.organization_id,
        environment=ep.environment,
        endpoint_id=ep.id,
        event_id=event.id,
        replay_of=replay_of,
    )
    session.add(d)
    session.flush()
    jobs.enqueue(
        session,
        "webhook.deliver",
        {"delivery_id": d.id},
        max_attempts=MAX_ATTEMPTS,
        org_id=ep.organization_id,
    )
    return d


def _on_event(session, ctx, event_type, payload):
    if ctx is None or event_type not in ALL_EVENTS:
        return
    evt = OutboxEvent(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        type=event_type,
        payload=json.loads(json.dumps(payload, default=str)),
    )
    session.add(evt)
    session.flush()
    for ep in session.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.organization_id == ctx.org_id,
            WebhookEndpoint.environment == ctx.environment,
            WebhookEndpoint.enabled.is_(True),
        )
    ).scalars():
        types = ep.event_types or ["*"]
        if "*" in types or event_type in types:
            _schedule(session, ep, evt)


events.subscribe("*", _on_event)


def replay(session, ctx, delivery_id) -> WebhookDelivery:
    d = get_delivery(session, ctx, delivery_id)
    ep = get_endpoint(session, ctx, d.endpoint_id)
    return _schedule(session, ep, session.get(OutboxEvent, d.event_id), replay_of=d.id)


def send_test(session, ctx, endpoint_id) -> WebhookDelivery:
    ep = get_endpoint(session, ctx, endpoint_id)
    evt = OutboxEvent(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        type="webhook.test",
        payload={"message": "Test event from Flowlet", "endpoint_id": ep.id},
    )
    session.add(evt)
    session.flush()
    return _schedule(session, ep, evt)


@jobs.handler("webhook.deliver")
def _deliver(session, payload):
    d = session.get(WebhookDelivery, payload["delivery_id"])
    if d is None or d.status == "succeeded":
        return
    ep, evt = session.get(WebhookEndpoint, d.endpoint_id), session.get(
        OutboxEvent, d.event_id
    )
    if not ep.enabled:
        d.status, d.last_error = "failed", "Endpoint disabled"
        return
    body = json.dumps(
        {
            "id": evt.id,
            "type": evt.type,
            "created_at": _iso(evt.created_at),
            "environment": evt.environment,
            "data": evt.payload,
        },
        separators=(",", ":"),
    ).encode()
    headers = {
        "Content-Type": "application/json",
        "Flowlet-Signature": sign(ep.secret, body),
        "Flowlet-Event-Id": evt.id,
        "Flowlet-Delivery-Id": d.id,
        "User-Agent": "Flowlet-Webhooks/1.0",
    }
    d.attempts += 1
    d.last_attempt_at = utcnow()
    started = time.perf_counter()
    try:
        if not _allow_private():
            _reject_private_host(urlparse(ep.url).hostname)
        status, text = http_post(ep.url, body, headers, timeout=10)
        d.last_status_code, d.last_error = status, None if status < 300 else text[:500]
    except Exception as exc:
        status = None
        d.last_status_code, d.last_error = None, f"{type(exc).__name__}: {exc}"[:500]
    d.duration_ms = int((time.perf_counter() - started) * 1000)
    if status is not None and 200 <= status < 300:
        d.status = "succeeded"
        return
    d.status = "dead" if d.attempts >= MAX_ATTEMPTS else "failed"
    session.commit()  # keep the attempt record, then let the job queue schedule a retry
    if d.status != "dead":
        raise RuntimeError(d.last_error or f"HTTP {status}")
