"""Payment state machine."""

TRANSITIONS = {
    "created": {
        "pending",
        "processing",
        "requires_review",
        "succeeded",
        "failed",
        "cancelled",
    },
    "pending": {"processing", "requires_review", "failed", "cancelled"},
    "processing": {"succeeded", "failed"},
    "requires_review": {"processing", "succeeded", "failed", "cancelled"},
    "succeeded": {"partially_refunded", "refunded", "reversed"},
    "partially_refunded": {"partially_refunded", "refunded"},
    "failed": set(),
    "cancelled": set(),
    "refunded": set(),
    "reversed": set(),
}

TERMINAL = {s for s, nxt in TRANSITIONS.items() if not nxt}


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, set())
