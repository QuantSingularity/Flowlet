"""Request context: who is acting, for which organization and environment."""

import uuid
from dataclasses import dataclass, field
from typing import Optional

ENVIRONMENTS = ("sandbox", "live")


@dataclass(frozen=True)
class RequestContext:
    org_id: str
    environment: str = "sandbox"
    actor_type: str = "user"  # user | api_key | system | workflow
    actor_id: Optional[str] = None
    role: str = "owner"
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    limits: Optional[dict] = None  # e.g. workflow per-run limits

    def __post_init__(self):
        if self.environment not in ENVIRONMENTS:
            raise ValueError(f"environment must be one of {ENVIRONMENTS}")

    @classmethod
    def system(cls, org_id: str, environment: str = "sandbox") -> "RequestContext":
        return cls(
            org_id=org_id,
            environment=environment,
            actor_type="system",
            actor_id="system",
            role="owner",
        )

    @property
    def actor(self) -> str:
        return f"{self.actor_type}:{self.actor_id}"


def scoped(query, model, ctx: RequestContext):
    """Restrict a SQLAlchemy select/query to the context's org and environment."""
    return query.filter(
        model.organization_id == ctx.org_id, model.environment == ctx.environment
    )
