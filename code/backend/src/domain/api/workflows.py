"""Workflow routes: definitions, drafts, publish, runs, approvals, templates."""

import copy

from flask import request
from sqlalchemy import select

from ...models.database import db
from .. import audit
from ..errors import ValidationFailed
from ..workflows import engine
from ..workflows.models import WorkflowDefinition, WorkflowRun, WorkflowVersion
from ..workflows.templates import TEMPLATES, get_template
from . import api_v2
from .context import require
from .util import body, paging


@api_v2.get("/workflow-templates")
@require("workflows:read")
def workflow_templates(ctx):
    return {
        "data": TEMPLATES,
        "node_types": engine.NODE_TYPES,
        "trigger_events": engine.TRIGGER_EVENTS,
    }


@api_v2.get("/workflows")
@require("workflows:read")
def list_workflows(ctx):
    limit, offset = paging()
    rows = db.session.execute(
        select(WorkflowDefinition)
        .where(
            WorkflowDefinition.organization_id == ctx.org_id,
            WorkflowDefinition.environment == ctx.environment,
        )
        .order_by(WorkflowDefinition.updated_at.desc())
        .limit(limit)
        .offset(offset)
    ).scalars()
    return {"data": [d.to_dict(include_graph=False) for d in rows]}


@api_v2.post("/workflows")
@require("workflows:manage")
def create_workflow(ctx):
    data = body()
    graph = {
        "nodes": [
            {
                "id": "start",
                "type": "trigger",
                "config": {"type": "manual"},
                "position": {"x": 0, "y": 0},
            }
        ],
        "edges": [],
    }
    template = None
    if data.get("template"):
        t = get_template(data["template"])
        if t is None:
            raise ValidationFailed("Unknown template")
        graph, template = copy.deepcopy(t["graph"]), t["key"]
    name = (data.get("name") or (t["name"] if template else "")).strip()
    if not name:
        raise ValidationFailed("name is required")
    d = WorkflowDefinition(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        name=name[:120],
        description=data.get("description") or (t["description"] if template else None),
        draft_graph=graph,
        template=template,
        created_by=ctx.actor,
    )
    db.session.add(d)
    db.session.flush()
    audit.record(
        db.session, ctx, "workflow.created", "workflow", d.id, {"template": template}
    )
    db.session.commit()
    return d.to_dict(), 201


@api_v2.get("/workflows/<definition_id>")
@require("workflows:read")
def get_workflow(ctx, definition_id):
    d = engine.get_definition(db.session, ctx, definition_id)
    versions = db.session.execute(
        select(WorkflowVersion)
        .where(WorkflowVersion.definition_id == d.id)
        .order_by(WorkflowVersion.number.desc())
    ).scalars()
    return {
        **d.to_dict(),
        "versions": [
            {k: v for k, v in x.to_dict().items() if k != "graph"} for x in versions
        ],
    }


@api_v2.put("/workflows/<definition_id>/draft")
@require("workflows:manage")
def save_draft(ctx, definition_id):
    d = engine.get_definition(db.session, ctx, definition_id)
    data = body()
    graph = data.get("graph")
    if not isinstance(graph, dict):
        raise ValidationFailed("graph is required")
    if "name" in data and str(data["name"]).strip():
        d.name = str(data["name"]).strip()[:120]
    d.draft_graph = graph
    db.session.commit()
    problems = []
    try:
        engine.validate_graph(copy.deepcopy(graph))
    except ValidationFailed as exc:
        problems = (exc.details or {}).get("problems", [exc.message])
    return {**d.to_dict(), "problems": problems}


@api_v2.post("/workflows/validate")
@require("workflows:read")
def validate_workflow(ctx):
    try:
        engine.validate_graph(body().get("graph"))
        return {"valid": True, "problems": []}
    except ValidationFailed as exc:
        return {
            "valid": False,
            "problems": (exc.details or {}).get("problems", [exc.message]),
        }


@api_v2.post("/workflows/<definition_id>/publish")
@require("workflows:manage")
def publish_workflow(ctx, definition_id):
    return engine.publish(db.session, ctx, definition_id).to_dict(), 201


@api_v2.post("/workflows/<definition_id>/archive")
@require("workflows:manage")
def archive_workflow(ctx, definition_id):
    d = engine.get_definition(db.session, ctx, definition_id)
    d.status = "archived"
    audit.record(db.session, ctx, "workflow.archived", "workflow", d.id, {})
    db.session.commit()
    return d.to_dict(include_graph=False)


@api_v2.post("/workflows/<definition_id>/runs")
@require("workflows:run")
def start_workflow_run(ctx, definition_id):
    data = body()
    run = engine.start_run(
        db.session,
        ctx,
        definition_id,
        mode=data.get("mode", "live"),
        input=data.get("input"),
    )
    return run.to_dict(steps=engine.steps_for(db.session, run.id)), 201


@api_v2.get("/workflows/<definition_id>/runs")
@require("workflows:read")
def list_workflow_runs(ctx, definition_id):
    engine.get_definition(db.session, ctx, definition_id)
    limit, offset = paging()
    rows = db.session.execute(
        select(WorkflowRun)
        .where(WorkflowRun.definition_id == definition_id)
        .order_by(WorkflowRun.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).scalars()
    return {"data": [r.to_dict() for r in rows]}


@api_v2.get("/workflow-runs")
@require("workflows:read")
def list_all_workflow_runs(ctx):
    limit, offset = paging()
    stmt = select(WorkflowRun).where(
        WorkflowRun.organization_id == ctx.org_id,
        WorkflowRun.environment == ctx.environment,
    )
    if request.args.get("status"):
        stmt = stmt.where(WorkflowRun.status == request.args["status"])
    rows = db.session.execute(
        stmt.order_by(WorkflowRun.created_at.desc()).limit(limit).offset(offset)
    ).scalars()
    return {"data": [r.to_dict() for r in rows]}


@api_v2.get("/workflow-runs/<run_id>")
@require("workflows:read")
def get_workflow_run(ctx, run_id):
    run = engine.get_run(db.session, ctx, run_id)
    return run.to_dict(steps=engine.steps_for(db.session, run.id))


@api_v2.post("/workflow-runs/<run_id>/approve")
@require("workflows:run")
def approve_workflow_run(ctx, run_id):
    run = engine.decide_approval(db.session, ctx, run_id, True, body().get("note"))
    return run.to_dict(steps=engine.steps_for(db.session, run.id))


@api_v2.post("/workflow-runs/<run_id>/reject")
@require("workflows:run")
def reject_workflow_run(ctx, run_id):
    run = engine.decide_approval(db.session, ctx, run_id, False, body().get("note"))
    return run.to_dict(steps=engine.steps_for(db.session, run.id))
