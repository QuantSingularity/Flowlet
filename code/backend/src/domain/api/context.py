"""Resolve the RequestContext for every /api/v2 request.

Credentials:
* ``Authorization: Bearer <JWT>`` — a Flowlet user. The organization comes
  from ``X-Flowlet-Org`` (or the user's first membership) and the
  environment from ``X-Flowlet-Environment`` (default ``sandbox``). The
  user must be a member of that organization.
* ``Authorization: Bearer fl_test_…|fl_live_…`` — an organization API key.
  Its org and environment are fixed by the key; headers cannot widen them.
"""

from functools import wraps

from flask import g, request
from sqlalchemy import select

from ...models.database import db
from ..errors import Forbidden, NotFound, Unauthorized
from ..tenancy.context import ENVIRONMENTS, RequestContext
from ..tenancy.models import Membership
from ..tenancy.permissions import role_has

API_KEY_PREFIXES = ("fl_test_", "fl_live_")


def _bearer() -> str:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise Unauthorized("Send credentials as 'Authorization: Bearer <token>'")
    token = header[7:].strip()
    if not token:
        raise Unauthorized()
    return token


def _from_api_key(token: str) -> RequestContext:
    try:
        from ..tenancy.api_keys import authenticate_api_key
    except ImportError:
        raise Unauthorized("API keys are not enabled")
    cred = authenticate_api_key(db.session, token)
    return RequestContext(
        org_id=cred.organization_id,
        environment=cred.environment,
        actor_type="api_key",
        actor_id=cred.id,
        role=cred.role,
        request_id=g.request_id,
    )


def _from_jwt(token: str) -> RequestContext:
    import jwt

    from ...models.user import User
    from ...security.token_manager import TokenManager

    try:
        payload = TokenManager().validate_access_token(token)
    except jwt.ExpiredSignatureError:
        raise Unauthorized("Your session expired. Sign in again.", code="TOKEN_EXPIRED")
    except Exception:
        raise Unauthorized("Invalid credentials", code="TOKEN_INVALID")
    user = db.session.get(User, payload.get("user_id"))
    if user is None or not user.is_active:
        raise Unauthorized("User not found or inactive")
    org_id = request.headers.get("X-Flowlet-Org")
    stmt = select(Membership).where(Membership.user_id == user.id)
    if org_id:
        stmt = stmt.where(Membership.organization_id == org_id)
    membership = (
        db.session.execute(stmt.order_by(Membership.created_at)).scalars().first()
    )
    if membership is None:
        if org_id:
            raise NotFound("Organization not found")
        from ..tenancy.service import ensure_personal_org

        membership = ensure_personal_org(db.session, user)
    env = request.headers.get("X-Flowlet-Environment", "sandbox")
    if env not in ENVIRONMENTS:
        raise Forbidden(f"Unknown environment '{env}'")
    g.current_user = user
    return RequestContext(
        org_id=membership.organization_id,
        environment=env,
        actor_type="user",
        actor_id=user.id,
        role=membership.role,
        request_id=g.request_id,
    )


def resolve_context() -> RequestContext:
    token = _bearer()
    if token.startswith(API_KEY_PREFIXES):
        return _from_api_key(token)
    return _from_jwt(token)


def require(permission: str):
    """Authenticate, resolve the org context and check one permission."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            ctx = resolve_context()
            if not role_has(ctx.role, permission):
                raise Forbidden(f"Your role ({ctx.role}) lacks '{permission}'")
            g.ctx = ctx
            return fn(ctx, *args, **kwargs)

        wrapper.required_permission = permission
        return wrapper

    return decorator


def authenticated(fn):
    """Authenticate and resolve context without a specific permission."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        ctx = resolve_context()
        g.ctx = ctx
        return fn(ctx, *args, **kwargs)

    wrapper.required_permission = None
    return wrapper
