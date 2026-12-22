"""Request accounting for /api/v2 (usage counters + latency window)."""

import logging
import time

from flask import g

from ...models.database import db

logger = logging.getLogger(__name__)


def record_request(status: int) -> None:
    started = g.get("started")
    if started is not None:
        from ..developers.usage import observe_latency

        observe_latency((time.perf_counter() - started) * 1000, status)
    ctx = g.get("ctx")
    if ctx is None:
        return
    try:
        from ..developers.usage import increment

        # separate, tiny write; never let accounting break a response
        increment(db.session, ctx, status)
        db.session.commit()
    except Exception as exc:  # pragma: no cover - defensive
        db.session.rollback()
        logger.warning("usage accounting failed: %s", exc)
