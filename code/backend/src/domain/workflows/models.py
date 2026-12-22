"""Versioned workflow definitions, runs and step runs."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from ...models.database import Base
from .. import new_id


def utcnow():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat() if dt else None


class WorkflowDefinition(Base):
    __tablename__ = "workflow_definitions"

    id = Column(String(40), primary_key=True, default=lambda: new_id("wf"))
    organization_id = Column(
        String(40), ForeignKey("organizations.id"), nullable=False, index=True
    )
    environment = Column(String(10), nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(
        String(20), nullable=False, default="draft"
    )  # draft | active | archived
    draft_graph = Column(JSON, nullable=False, default=dict)
    trigger_event = Column(
        String(60), nullable=True
    )  # set on publish for event-triggered flows
    active_version_id = Column(String(40), nullable=True)
    template = Column(String(60), nullable=True)
    created_by = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    __table_args__ = (
        Index(
            "ix_wf_trigger", "organization_id", "environment", "status", "trigger_event"
        ),
    )

    def to_dict(self, include_graph=True):
        out = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "status": self.status,
            "trigger_event": self.trigger_event,
            "active_version_id": self.active_version_id,
            "template": self.template,
            "created_by": self.created_by,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }
        if include_graph:
            out["draft_graph"] = self.draft_graph or {"nodes": [], "edges": []}
        return out


class WorkflowVersion(Base):
    __tablename__ = "workflow_versions"

    id = Column(String(40), primary_key=True, default=lambda: new_id("wfv"))
    definition_id = Column(
        String(40), ForeignKey("workflow_definitions.id"), nullable=False, index=True
    )
    number = Column(Integer, nullable=False)
    graph = Column(JSON, nullable=False)
    published_by = Column(String(120), nullable=False)
    published_role = Column(String(20), nullable=False)
    published_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("definition_id", "number", name="uq_wf_version"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "number": self.number,
            "graph": self.graph,
            "published_by": self.published_by,
            "published_role": self.published_role,
            "published_at": _iso(self.published_at),
        }


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"

    id = Column(String(40), primary_key=True, default=lambda: new_id("wfr"))
    organization_id = Column(String(40), nullable=False, index=True)
    environment = Column(String(10), nullable=False)
    definition_id = Column(
        String(40), ForeignKey("workflow_definitions.id"), nullable=False, index=True
    )
    version_id = Column(String(40), ForeignKey("workflow_versions.id"), nullable=True)
    mode = Column(String(10), nullable=False, default="live")  # live | simulate
    status = Column(String(20), nullable=False, default="running")
    # running | waiting | waiting_approval | succeeded | failed | rejected
    trigger = Column(String(60), nullable=False, default="manual")
    started_by = Column(String(120), nullable=True)
    role = Column(String(20), nullable=False)
    context = Column(JSON, nullable=False, default=dict)
    current_node = Column(String(60), nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    def to_dict(self, steps=None):
        out = {
            "id": self.id,
            "definition_id": self.definition_id,
            "version_id": self.version_id,
            "mode": self.mode,
            "status": self.status,
            "trigger": self.trigger,
            "started_by": self.started_by,
            "current_node": self.current_node,
            "error": self.error,
            "context": self.context or {},
            "created_at": _iso(self.created_at),
            "finished_at": _iso(self.finished_at),
        }
        if steps is not None:
            out["steps"] = [s.to_dict() for s in steps]
        return out


class StepRun(Base):
    __tablename__ = "workflow_step_runs"

    id = Column(String(40), primary_key=True, default=lambda: new_id("wfs"))
    run_id = Column(
        String(40), ForeignKey("workflow_runs.id"), nullable=False, index=True
    )
    seq = Column(Integer, nullable=False)
    node_id = Column(String(60), nullable=False)
    node_type = Column(String(30), nullable=False)
    status = Column(
        String(20), nullable=False
    )  # succeeded | failed | waiting | skipped
    output = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "seq": self.seq,
            "node_id": self.node_id,
            "node_type": self.node_type,
            "status": self.status,
            "output": self.output,
            "error": self.error,
            "started_at": _iso(self.started_at),
            "finished_at": _iso(self.finished_at),
        }
