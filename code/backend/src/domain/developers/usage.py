"""Per-org daily API usage counters (requests and errors), recorded per /api/v2 call."""

import threading
import time
from collections import deque
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import Column, Date, Integer, String, UniqueConstraint, select

from ...models.database import Base
from .. import new_id


class UsageCounter(Base):
    __tablename__ = "usage_counters"

    id = Column(String(40), primary_key=True, default=lambda: new_id("use"))
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    day = Column(Date, nullable=False)
    actor_type = Column(String(20), nullable=False)
    requests = Column(Integer, nullable=False, default=0)
    errors = Column(Integer, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint(
            "organization_id", "environment", "day", "actor_type", name="uq_usage"
        ),
    )


# process-local latency window for /system/health (not persisted, not per org)
_latencies = deque(maxlen=2000)
_lock = threading.Lock()
_started = time.time()


def observe_latency(ms: float, status: int):
    with _lock:
        _latencies.append((time.time(), ms, status))


def latency_summary(window_seconds: int = 900) -> dict:
    cutoff = time.time() - window_seconds
    with _lock:
        rows = [(ms, st) for t, ms, st in _latencies if t >= cutoff]
    if not rows:
        return {
            "requests": 0,
            "p50_ms": None,
            "p95_ms": None,
            "error_rate": None,
            "window_seconds": window_seconds,
            "process_uptime_seconds": int(time.time() - _started),
        }
    ms = sorted(r[0] for r in rows)

    def pct(q):
        return round(ms[min(len(ms) - 1, int(q * (len(ms) - 1)))], 1)

    errors = sum(1 for _, st in rows if st >= 500)
    return {
        "requests": len(rows),
        "p50_ms": pct(0.5),
        "p95_ms": pct(0.95),
        "error_rate": round(errors / len(rows), 4),
        "window_seconds": window_seconds,
        "process_uptime_seconds": int(time.time() - _started),
    }


def increment(session, ctx, status: int):
    today = datetime.now(timezone.utc).date()
    row = session.execute(
        select(UsageCounter).where(
            UsageCounter.organization_id == ctx.org_id,
            UsageCounter.environment == ctx.environment,
            UsageCounter.day == today,
            UsageCounter.actor_type == ctx.actor_type,
        )
    ).scalar_one_or_none()
    if row is None:
        row = UsageCounter(
            organization_id=ctx.org_id,
            environment=ctx.environment,
            day=today,
            actor_type=ctx.actor_type,
            requests=0,
            errors=0,
        )
        session.add(row)
    row.requests += 1
    if status >= 400:
        row.errors += 1


def usage(session, ctx, days: int = 30):
    since = date.today() - timedelta(days=days)
    rows = session.execute(
        select(UsageCounter)
        .where(
            UsageCounter.organization_id == ctx.org_id,
            UsageCounter.environment == ctx.environment,
            UsageCounter.day >= since,
        )
        .order_by(UsageCounter.day)
    ).scalars()
    by_day = {}
    for r in rows:
        slot = by_day.setdefault(
            r.day.isoformat(),
            {
                "date": r.day.isoformat(),
                "requests": 0,
                "errors": 0,
                "api_key_requests": 0,
            },
        )
        slot["requests"] += r.requests
        slot["errors"] += r.errors
        if r.actor_type == "api_key":
            slot["api_key_requests"] += r.requests
    series = list(by_day.values())
    return {
        "window_days": days,
        "total_requests": sum(s["requests"] for s in series),
        "total_errors": sum(s["errors"] for s in series),
        "series": series,
    }
