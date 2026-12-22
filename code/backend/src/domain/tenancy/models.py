"""Organizations: the tenant boundary for every platform resource."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, String, UniqueConstraint

from ...models.database import Base
from .. import new_id


def utcnow():
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String(40), primary_key=True, default=lambda: new_id("org"))
    name = Column(String(200), nullable=False)
    slug = Column(String(80), nullable=True, unique=True)
    kind = Column(String(20), nullable=False, default="business")  # business | personal
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "kind": self.kind,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Membership(Base):
    __tablename__ = "memberships"

    id = Column(String(40), primary_key=True, default=lambda: new_id("mem"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(20), nullable=False, default="viewer")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_membership"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "organization_id": self.organization_id,
            "user_id": self.user_id,
            "role": self.role,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
