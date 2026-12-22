"""Persistent idempotency for money-moving POSTs.

* Missing ``Idempotency-Key`` → 400 ``IDEMPOTENCY_KEY_REQUIRED``.
* Same key and same request → the stored response is replayed
  (header ``Idempotent-Replayed: true``); the handler does not run again.
* Same key, different request body or endpoint → 422 ``IDEMPOTENCY_KEY_REUSED``.
* Same key while the first request is still running → 409 ``IDEMPOTENCY_IN_PROGRESS``.
* Responses with status < 500 are stored; 5xx responses release the key so
  the client can retry.
"""

import hashlib
import json
from functools import wraps

from flask import Response, g, request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ...models.database import db
from ..errors import Conflict, DomainError, ValidationFailed
from ..payments.models import IdempotencyKey


def _request_hash() -> str:
    body = request.get_json(silent=True)
    canonical = (
        json.dumps(body, sort_keys=True, separators=(",", ":"))
        if body is not None
        else ""
    )
    return hashlib.sha256(
        f"{request.method} {request.path}\n{canonical}".encode()
    ).hexdigest()


def idempotent(fn):
    """Wrap a route already decorated with ``require``; ctx is its first argument."""

    @wraps(fn)
    def wrapper(ctx, *args, **kwargs):
        key = (request.headers.get("Idempotency-Key") or "").strip()
        if not key:
            raise ValidationFailed(
                "Send an Idempotency-Key header with money-moving requests",
                code="IDEMPOTENCY_KEY_REQUIRED",
                status=400,
            )
        if len(key) > 200:
            raise ValidationFailed("Idempotency-Key is too long (max 200)", status=400)
        digest = _request_hash()
        row = db.session.execute(
            select(IdempotencyKey).where(
                IdempotencyKey.organization_id == ctx.org_id,
                IdempotencyKey.environment == ctx.environment,
                IdempotencyKey.key == key,
            )
        ).scalar_one_or_none()
        if row is not None:
            return _replay(row, digest)
        row = IdempotencyKey(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            key=key,
            endpoint=request.path,
            request_hash=digest,
        )
        db.session.add(row)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            existing = db.session.execute(
                select(IdempotencyKey).where(
                    IdempotencyKey.organization_id == ctx.org_id,
                    IdempotencyKey.environment == ctx.environment,
                    IdempotencyKey.key == key,
                )
            ).scalar_one()
            return _replay(existing, digest)
        row_id = row.id
        g.idempotency_key = key
        try:
            response = fn(ctx, *args, **kwargs)
            body, status = _unpack(response)
        except DomainError as exc:
            db.session.rollback()
            body, status = exc.to_dict(), exc.status
        except Exception:
            db.session.rollback()
            stale = db.session.get(IdempotencyKey, row_id)
            if stale is not None:
                db.session.delete(stale)
                db.session.commit()
            raise
        stored = db.session.get(IdempotencyKey, row_id)
        if status >= 500:
            db.session.delete(stored)
        else:
            stored.status = "completed"
            stored.response_code = status
            stored.response_body = json.dumps(body)
        db.session.commit()
        return _json(body, status)

    return wrapper


def _unpack(response):
    if isinstance(response, tuple):
        body, status = response[0], response[1]
    else:
        body, status = response, 200
    if isinstance(body, Response):
        return body.get_json(), (
            body.status_code if not isinstance(response, tuple) else status
        )
    return body, status


def _json(body, status, replayed=False):
    resp = Response(json.dumps(body), status=status, mimetype="application/json")
    if replayed:
        resp.headers["Idempotent-Replayed"] = "true"
    return resp


def _replay(row: IdempotencyKey, digest: str):
    if row.request_hash != digest:
        raise ValidationFailed(
            "This Idempotency-Key was already used with a different request",
            code="IDEMPOTENCY_KEY_REUSED",
        )
    if row.status != "completed":
        raise Conflict(
            "A request with this Idempotency-Key is still in progress",
            code="IDEMPOTENCY_IN_PROGRESS",
        )
    return _json(json.loads(row.response_body), row.response_code, replayed=True)
