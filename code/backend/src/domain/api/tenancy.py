"""Organizations, members, API keys and the audit log."""

from flask import request
from sqlalchemy import func, select

from ...models.database import db
from ...models.user import User
from .. import audit
from ..errors import Conflict, Forbidden, NotFound, ValidationFailed
from ..tenancy import api_keys
from ..tenancy.models import Membership, Organization
from ..tenancy.permissions import ROLES, permissions_for
from ..tenancy.service import create_org
from . import api_v2
from .context import authenticated, require
from .util import body, paging, required


def _user_only(ctx):
    if ctx.actor_type != "user":
        raise Forbidden("This endpoint requires a signed-in user, not an API key")


@api_v2.get("/orgs")
@authenticated
def list_orgs(ctx):
    _user_only(ctx)
    rows = db.session.execute(
        select(Organization, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == ctx.actor_id)
        .order_by(Organization.created_at)
    ).all()
    return {"data": [{**o.to_dict(), "role": role} for o, role in rows]}


@api_v2.post("/orgs")
@authenticated
def new_org(ctx):
    _user_only(ctx)
    data = body()
    required(data, "name")
    m = create_org(db.session, str(data["name"]), ctx.actor_id)
    org = db.session.get(Organization, m.organization_id)
    from ..tenancy.context import RequestContext

    audit.record(
        db.session,
        RequestContext(
            org_id=org.id,
            environment=ctx.environment,
            actor_id=ctx.actor_id,
            request_id=ctx.request_id,
        ),
        "org.created",
        "organization",
        org.id,
        {"name": org.name},
    )
    db.session.commit()
    return {**org.to_dict(), "role": "owner"}, 201


@api_v2.get("/orgs/current")
@authenticated
def current_org(ctx):
    org = db.session.get(Organization, ctx.org_id)
    user = None
    if ctx.actor_type == "user":
        u = db.session.get(User, ctx.actor_id)
        user = {
            "id": u.id,
            "email": u.email,
            "name": f"{u.first_name} {u.last_name}".strip(),
        }
    return {
        "organization": org.to_dict(),
        "environment": ctx.environment,
        "role": ctx.role,
        "actor_type": ctx.actor_type,
        "permissions": permissions_for(ctx.role),
        "user": user,
    }


@api_v2.get("/orgs/members")
@authenticated
def list_members(ctx):
    rows = db.session.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == ctx.org_id)
        .order_by(Membership.created_at)
    ).all()
    return {
        "data": [
            {
                **m.to_dict(),
                "email": u.email,
                "name": f"{u.first_name} {u.last_name}".strip(),
            }
            for m, u in rows
        ]
    }


def _owners(org_id) -> int:
    return db.session.execute(
        select(func.count(Membership.id)).where(
            Membership.organization_id == org_id, Membership.role == "owner"
        )
    ).scalar()


@api_v2.post("/orgs/members")
@require("org:manage")
def add_member(ctx):
    data = body()
    required(data, "email", "role")
    if data["role"] not in ROLES:
        raise ValidationFailed(f"role must be one of {', '.join(ROLES)}")
    if data["role"] == "owner" and ctx.role != "owner":
        raise Forbidden("Only owners can add owners")
    user = db.session.execute(
        select(User).where(func.lower(User.email) == str(data["email"]).lower())
    ).scalar()
    if user is None:
        raise NotFound("No Flowlet user has that email. Ask them to sign up first.")
    exists = db.session.execute(
        select(Membership).where(
            Membership.organization_id == ctx.org_id, Membership.user_id == user.id
        )
    ).scalar()
    if exists:
        raise Conflict("That user is already a member")
    m = Membership(organization_id=ctx.org_id, user_id=user.id, role=data["role"])
    db.session.add(m)
    db.session.flush()
    audit.record(
        db.session,
        ctx,
        "member.added",
        "membership",
        m.id,
        {"email": user.email, "role": m.role},
    )
    db.session.commit()
    return {**m.to_dict(), "email": user.email}, 201


def _member(ctx, member_id) -> Membership:
    m = db.session.get(Membership, member_id)
    if m is None or m.organization_id != ctx.org_id:
        raise NotFound("Member not found")
    return m


@api_v2.patch("/orgs/members/<member_id>")
@require("org:manage")
def change_member_role(ctx, member_id):
    data = body()
    required(data, "role")
    if data["role"] not in ROLES:
        raise ValidationFailed(f"role must be one of {', '.join(ROLES)}")
    m = _member(ctx, member_id)
    if (m.role == "owner" or data["role"] == "owner") and ctx.role != "owner":
        raise Forbidden("Only owners can change owner roles")
    if m.role == "owner" and data["role"] != "owner" and _owners(ctx.org_id) <= 1:
        raise Conflict("An organization needs at least one owner")
    before = m.role
    m.role = data["role"]
    audit.record(
        db.session,
        ctx,
        "member.role_changed",
        "membership",
        m.id,
        {"from": before, "to": m.role},
    )
    db.session.commit()
    return m.to_dict()


@api_v2.delete("/orgs/members/<member_id>")
@require("org:manage")
def remove_member(ctx, member_id):
    m = _member(ctx, member_id)
    if m.role == "owner" and _owners(ctx.org_id) <= 1:
        raise Conflict("An organization needs at least one owner")
    audit.record(
        db.session,
        ctx,
        "member.removed",
        "membership",
        m.id,
        {"user_id": m.user_id, "role": m.role},
    )
    db.session.delete(m)
    db.session.commit()
    return {"deleted": True}


@api_v2.get("/api-keys")
@require("developers:manage")
def list_api_keys(ctx):
    return {"data": [k.to_dict() for k in api_keys.list_keys(db.session, ctx)]}


@api_v2.post("/api-keys")
@require("developers:manage")
def create_api_key(ctx):
    data = body()
    cred, token = api_keys.create_key(
        db.session, ctx, data.get("name", ""), data.get("role", "developer")
    )
    audit.record(
        db.session,
        ctx,
        "api_key.created",
        "api_key",
        cred.id,
        {"name": cred.name, "role": cred.role},
    )
    db.session.commit()
    return {
        **cred.to_dict(),
        "secret": token,
        "notice": "Store this secret now. It will not be shown again.",
    }, 201


@api_v2.post("/api-keys/<key_id>/rotate")
@require("developers:manage")
def rotate_api_key(ctx, key_id):
    cred, token = api_keys.rotate_key(db.session, ctx, key_id)
    audit.record(
        db.session, ctx, "api_key.rotated", "api_key", key_id, {"new_key_id": cred.id}
    )
    db.session.commit()
    return {
        **cred.to_dict(),
        "secret": token,
        "notice": "Store this secret now. It will not be shown again.",
    }, 201


@api_v2.post("/api-keys/<key_id>/revoke")
@require("developers:manage")
def revoke_api_key(ctx, key_id):
    cred = api_keys.revoke_key(db.session, ctx, key_id)
    audit.record(
        db.session, ctx, "api_key.revoked", "api_key", cred.id, {"name": cred.name}
    )
    db.session.commit()
    return cred.to_dict()


@api_v2.get("/audit")
@require("audit:read")
def list_audit(ctx):
    limit, offset = paging()
    rows = audit.query(
        db.session,
        ctx,
        action=request.args.get("action"),
        target_id=request.args.get("target_id"),
        limit=limit,
        offset=offset,
    )
    return {"data": [r.to_dict() for r in rows], "limit": limit, "offset": offset}
