"""Organization API keys.

Format: ``fl_test_<random>`` (sandbox) or ``fl_live_<random>`` (live). Only a
SHA-256 hash is stored; the secret is shown once at creation or rotation.
A key's organization, environment and role are fixed; request headers can't
widen them.
"""

import hashlib
import secrets
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, String, select

from ...models.database import Base
from .. import new_id
from ..errors import Conflict, Forbidden, NotFound, Unauthorized, ValidationFailed
from .permissions import ROLES


def utcnow():
    return datetime.now(timezone.utc)


ASSIGNABLE = ("admin", "finance", "risk_analyst", "developer", "viewer")
_RANK = {
    "viewer": 0,
    "risk_analyst": 1,
    "developer": 1,
    "finance": 1,
    "admin": 2,
    "owner": 3,
}


class ApiCredential(Base):
    __tablename__ = "api_credentials"

    id = Column(String(40), primary_key=True, default=lambda: new_id("key"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    name = Column(String(120), nullable=False)
    prefix = Column(String(24), nullable=False)
    secret_hash = Column(String(64), nullable=False, unique=True)
    role = Column(String(20), nullable=False, default="developer")
    created_by = Column(String(120), nullable=True)
    rotated_from_id = Column(String(40), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "environment": self.environment,
            "prefix": self.prefix,
            "role": self.role,
            "created_by": self.created_by,
            "rotated_from_id": self.rotated_from_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_used_at": (
                self.last_used_at.isoformat() if self.last_used_at else None
            ),
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
            "status": "revoked" if self.revoked_at else "active",
        }


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token(environment: str) -> str:
    return f"fl_{'test' if environment == 'sandbox' else 'live'}_{secrets.token_urlsafe(32)}"


def create_key(
    session, ctx, name: str, role: str = "developer", rotated_from_id: str = None
):
    name = (name or "").strip()
    if not name:
        raise ValidationFailed("A key name is required")
    if role not in ASSIGNABLE or role not in ROLES:
        raise ValidationFailed(f"role must be one of {', '.join(ASSIGNABLE)}")
    if _RANK[role] > _RANK.get(ctx.role, 0):
        raise Forbidden("You can't create a key with more access than your own role")
    token = _new_token(ctx.environment)
    cred = ApiCredential(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        name=name[:120],
        prefix=token[:16],
        secret_hash=_hash(token),
        role=role,
        created_by=ctx.actor,
        rotated_from_id=rotated_from_id,
    )
    session.add(cred)
    session.flush()
    return cred, token


def get_key(session, ctx, key_id: str) -> ApiCredential:
    cred = session.get(ApiCredential, key_id)
    if (
        cred is None
        or cred.organization_id != ctx.org_id
        or cred.environment != ctx.environment
    ):
        raise NotFound("API key not found")
    return cred


def list_keys(session, ctx):
    return list(
        session.execute(
            select(ApiCredential)
            .where(
                ApiCredential.organization_id == ctx.org_id,
                ApiCredential.environment == ctx.environment,
            )
            .order_by(ApiCredential.created_at.desc())
        ).scalars()
    )


def revoke_key(session, ctx, key_id: str) -> ApiCredential:
    cred = get_key(session, ctx, key_id)
    if cred.revoked_at:
        raise Conflict("API key is already revoked")
    cred.revoked_at = utcnow()
    return cred


def rotate_key(session, ctx, key_id: str):
    old = get_key(session, ctx, key_id)
    if old.revoked_at:
        raise Conflict("Revoked keys can't be rotated")
    new, token = create_key(session, ctx, old.name, old.role, rotated_from_id=old.id)
    old.revoked_at = utcnow()
    return new, token


def authenticate_api_key(session, token: str) -> ApiCredential:
    cred = session.execute(
        select(ApiCredential).where(ApiCredential.secret_hash == _hash(token))
    ).scalar_one_or_none()
    if cred is None or cred.revoked_at is not None:
        raise Unauthorized("Invalid or revoked API key", code="API_KEY_INVALID")
    expected = "fl_test_" if cred.environment == "sandbox" else "fl_live_"
    if not token.startswith(expected):
        raise Unauthorized("API key environment mismatch", code="API_KEY_INVALID")
    cred.last_used_at = utcnow()
    session.commit()
    return cred
