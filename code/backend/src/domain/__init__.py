"""Flowlet platform domains (Release 1).

Each sub-package owns its models, service and errors. Domains are exposed
through the org-scoped ``/api/v2`` namespace (see ``src.domain.api``).
"""

import uuid


def new_id(prefix: str) -> str:
    """Return a readable, unique identifier such as ``pay_3f9c...``."""
    return f"{prefix}_{uuid.uuid4().hex[:24]}"


def init_app(app) -> None:
    """Register CLI commands, API blueprints and guards for all domains."""
    from . import guards  # noqa: F401  (registers ORM immutability guard)
    from . import models  # noqa: F401  (all domain tables in metadata)
    from .cli import register_cli

    register_cli(app)
    try:
        from .api import register_api
    except ImportError:  # API package is added incrementally
        return
    register_api(app)
