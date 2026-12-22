"""In-process domain events.

Services call ``emit`` inside their DB transaction. Subscribers (the
transactional outbox for outbound webhooks, workflow triggers) write their
own rows in that same transaction, so an event exists if and only if the
state change committed.
"""

from collections import defaultdict
from typing import Callable, Dict, List

_subscribers: Dict[str, List[Callable]] = defaultdict(list)
_wildcard: List[Callable] = []


def subscribe(event_type: str, fn: Callable) -> None:
    target = _wildcard if event_type == "*" else _subscribers[event_type]
    if fn not in target:
        target.append(fn)


def emit(session, ctx, event_type: str, payload: dict) -> None:
    for fn in list(_subscribers.get(event_type, [])) + list(_wildcard):
        fn(session, ctx, event_type, payload)
