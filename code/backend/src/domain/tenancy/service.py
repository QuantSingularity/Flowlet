"""Organization lifecycle helpers."""

from sqlalchemy import select

from .models import Membership, Organization


def create_org(
    session, name: str, owner_user_id: str, kind: str = "business", commit: bool = True
) -> Membership:
    org = Organization(name=name.strip()[:200] or "Untitled organization", kind=kind)
    session.add(org)
    session.flush()
    m = Membership(organization_id=org.id, user_id=owner_user_id, role="owner")
    session.add(m)
    session.flush()
    if commit:
        session.commit()
    return m


def ensure_personal_org(session, user, commit: bool = True) -> Membership:
    """Every user gets a personal organization they own (idempotent)."""
    existing = (
        session.execute(
            select(Membership)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(Membership.user_id == user.id, Organization.kind == "personal")
        )
        .scalars()
        .first()
    )
    if existing:
        return existing
    first = (getattr(user, "first_name", None) or "").strip()
    label = (
        f"{first}'s workspace" if first else f"{user.email.split('@')[0]}'s workspace"
    )
    return create_org(session, label, user.id, kind="personal", commit=commit)
