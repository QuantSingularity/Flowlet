"""Workflow validation and execution.

A graph is ``{"nodes": [{id, type, config, position}], "edges": [{source,
target, branch}]}``. Runs walk the graph from the trigger node. Rules that
keep workflows inside the platform's controls:

* financial nodes call ``PaymentService`` (fraud screening, limits, ledger
  and idempotency all apply), require a per-node ``max_amount``, and only
  work if the publisher's role may create payments;
* outbound HTTP only reaches hosts on ``WORKFLOW_HTTP_ALLOWLIST`` over HTTPS;
* approval nodes pause the run until someone other than the starter decides;
* ``simulate`` mode evaluates every node but moves no money and sends nothing.
"""

import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

import networkx as nx
from flask import current_app, has_app_context
from sqlalchemy import select

from .. import audit, events, jobs
from ..errors import Conflict, DomainError, Forbidden, NotFound, ValidationFailed
from ..money import from_minor, normalize_currency, positive_minor
from ..tenancy.context import RequestContext
from ..tenancy.permissions import ROLES, role_has
from . import expr
from .models import StepRun, WorkflowDefinition, WorkflowRun, WorkflowVersion

NODE_TYPES = (
    "trigger",
    "condition",
    "set",
    "delay",
    "approval",
    "http_request",
    "payment",
    "notify",
    "end",
)
TRIGGER_EVENTS = (
    "payment.succeeded",
    "payment.failed",
    "payment.requires_review",
    "payment.refunded",
    "payment.reversed",
    "reconciliation.completed",
)
MAX_NODES = 100
MAX_STEPS = 200
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,40}$")
_TEMPLATE = re.compile(r"\{\{\s*(.+?)\s*\}\}")


def utcnow():
    return datetime.now(timezone.utc)


def _cfg(key, default=None):
    return current_app.config.get(key, default) if has_app_context() else default


# --------------------------------------------------------------------------- validation


def validate_graph(graph) -> dict:
    """Return the normalised graph or raise ValidationFailed listing every problem."""
    problems = []
    if not isinstance(graph, dict):
        raise ValidationFailed("graph must be an object with nodes and edges")
    nodes, edges = graph.get("nodes") or [], graph.get("edges") or []
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ValidationFailed("graph.nodes and graph.edges must be lists")
    if len(nodes) > MAX_NODES:
        raise ValidationFailed(f"A workflow can have at most {MAX_NODES} nodes")
    by_id = {}
    for n in nodes:
        if not isinstance(n, dict) or not n.get("id"):
            problems.append("Every node needs an id")
            continue
        if n["id"] in by_id:
            problems.append(f"Duplicate node id {n['id']}")
        if n.get("type") not in NODE_TYPES:
            problems.append(f"Node {n['id']}: unknown type '{n.get('type')}'")
        n.setdefault("config", {})
        by_id[n["id"]] = n
    g = nx.DiGraph()
    g.add_nodes_from(by_id)
    for e in edges:
        if (
            not isinstance(e, dict)
            or e.get("source") not in by_id
            or e.get("target") not in by_id
        ):
            problems.append(f"Edge {e!r} points at a node that doesn't exist")
            continue
        g.add_edge(e["source"], e["target"], branch=e.get("branch"))
    triggers = [n for n in by_id.values() if n.get("type") == "trigger"]
    if len(triggers) != 1:
        problems.append("A workflow needs exactly one trigger node")
    elif g.in_degree(triggers[0]["id"]):
        problems.append("Nothing can point into the trigger node")
    if by_id and not nx.is_directed_acyclic_graph(g):
        problems.append("Workflows can't contain loops")
    for nid, n in by_id.items():
        t, c = n.get("type"), n.get("config") or {}
        out = list(g.out_edges(nid, data=True))
        if t == "condition":
            problems += _check_expr(nid, c.get("expression"))
            branches = sorted(str(d.get("branch")) for _, _, d in out)
            if any(b not in ("true", "false") for b in branches) or len(
                set(branches)
            ) != len(branches):
                problems.append(
                    f"Node {nid}: condition edges must be labelled true / false, once each"
                )
        elif len(out) > 1:
            problems.append(
                f"Node {nid}: only condition nodes can have more than one outgoing edge"
            )
        if t == "end" and out:
            problems.append(f"Node {nid}: end nodes can't have outgoing edges")
        if t == "trigger":
            kind = c.get("type", "manual")
            if kind not in ("manual", "event"):
                problems.append("Trigger type must be manual or event")
            if kind == "event" and c.get("event") not in TRIGGER_EVENTS:
                problems.append(
                    f"Trigger event must be one of {', '.join(TRIGGER_EVENTS)}"
                )
        elif t == "set":
            assign = c.get("assign") or {}
            if not isinstance(assign, dict) or not assign:
                problems.append(f"Node {nid}: set needs at least one assignment")
            for name, e in (assign.items() if isinstance(assign, dict) else []):
                if not _NAME.match(str(name)):
                    problems.append(f"Node {nid}: '{name}' isn't a valid variable name")
                problems += _check_expr(nid, e)
        elif t == "delay":
            s = c.get("seconds")
            if not isinstance(s, int) or not 1 <= s <= 7 * 86400:
                problems.append(
                    f"Node {nid}: delay seconds must be a whole number from 1 to 604800"
                )
        elif t == "approval":
            if c.get("approver_role") and c["approver_role"] not in ROLES:
                problems.append(f"Node {nid}: unknown approver role")
        elif t == "http_request":
            problems += _check_url(nid, c.get("url"))
            if c.get("method", "POST") not in ("GET", "POST"):
                problems.append(f"Node {nid}: method must be GET or POST")
        elif t == "payment":
            for f in (
                "source_wallet_id",
                "dest_wallet_id",
                "amount",
                "currency",
                "max_amount",
            ):
                if not c.get(f):
                    problems.append(f"Node {nid}: payment needs {f}")
            if c.get("amount"):
                problems += _check_expr(nid, str(c["amount"]))
            try:
                if c.get("currency") and c.get("max_amount"):
                    positive_minor(
                        str(c["max_amount"]), normalize_currency(c["currency"])
                    )
            except DomainError as exc:
                problems.append(f"Node {nid}: max_amount: {exc}")
        elif t == "notify" and not c.get("message"):
            problems.append(f"Node {nid}: notify needs a message")
    if problems:
        raise ValidationFailed("; ".join(problems), details={"problems": problems})
    return {"nodes": nodes, "edges": edges}


def _check_expr(nid, source):
    try:
        expr.parse(source)
        return []
    except ValidationFailed as exc:
        return [f"Node {nid}: {exc.message}"]


def _allowlist():
    raw = _cfg("WORKFLOW_HTTP_ALLOWLIST", "") or ""
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


def _check_url(nid, url):
    if not url:
        return [f"Node {nid}: http_request needs a url"]
    p = urlparse(str(url))
    if p.scheme != "https":
        return [f"Node {nid}: only https URLs are allowed"]
    if (p.hostname or "").lower() not in _allowlist():
        return [f"Node {nid}: host '{p.hostname}' isn't on WORKFLOW_HTTP_ALLOWLIST"]
    return []


# --------------------------------------------------------------------------- definitions


def get_definition(session, ctx, definition_id) -> WorkflowDefinition:
    d = session.get(WorkflowDefinition, definition_id)
    if d is None or d.organization_id != ctx.org_id or d.environment != ctx.environment:
        raise NotFound("Workflow not found")
    return d


def publish(session, ctx, definition_id) -> WorkflowVersion:
    d = get_definition(session, ctx, definition_id)
    if d.status == "archived":
        raise Conflict("Archived workflows can't be published")
    graph = validate_graph(dict(d.draft_graph or {}))
    trigger = next(n for n in graph["nodes"] if n["type"] == "trigger")
    last = (
        session.execute(
            select(WorkflowVersion.number)
            .where(WorkflowVersion.definition_id == d.id)
            .order_by(WorkflowVersion.number.desc())
            .limit(1)
        ).scalar()
        or 0
    )
    v = WorkflowVersion(
        definition_id=d.id,
        number=last + 1,
        graph=graph,
        published_by=ctx.actor,
        published_role=ctx.role,
    )
    session.add(v)
    session.flush()
    d.active_version_id, d.status = v.id, "active"
    d.trigger_event = (
        trigger["config"].get("event")
        if trigger["config"].get("type") == "event"
        else None
    )
    audit.record(
        session, ctx, "workflow.published", "workflow", d.id, {"version": v.number}
    )
    session.commit()
    return v


# --------------------------------------------------------------------------- runs


def http_send(method, url, body, timeout):  # replaced in tests
    import requests

    resp = requests.request(
        method,
        url,
        json=body if method == "POST" else None,
        timeout=timeout,
        allow_redirects=False,
    )
    return resp.status_code, resp.text[:2000]


def start_run(
    session,
    ctx,
    definition_id,
    mode="live",
    input=None,
    event=None,
    trigger="manual",
    commit=True,
) -> WorkflowRun:
    if mode not in ("live", "simulate"):
        raise ValidationFailed("mode must be live or simulate")
    d = get_definition(session, ctx, definition_id)
    if mode == "simulate" and not d.active_version_id:
        graph, version_id = validate_graph(dict(d.draft_graph or {})), None
        role = ctx.role
    else:
        if d.status != "active" or not d.active_version_id:
            raise Conflict(
                "Publish the workflow before running it live",
                code="WORKFLOW_NOT_PUBLISHED",
            )
        v = session.get(WorkflowVersion, d.active_version_id)
        graph, version_id = v.graph, v.id
        # event runs act with the publisher's role; manual runs with the caller's
        role = v.published_role if trigger != "manual" else ctx.role
    if input is not None and not isinstance(input, dict):
        raise ValidationFailed("input must be an object")
    run = WorkflowRun(
        organization_id=ctx.org_id,
        environment=ctx.environment,
        definition_id=d.id,
        version_id=version_id,
        mode=mode,
        trigger=trigger,
        started_by=ctx.actor,
        role=role,
        context={
            "input": input or {},
            "event": event or {},
            "vars": {},
            "steps": {},
            "log": [],
        },
    )
    session.add(run)
    session.flush()
    trigger_node = next(n for n in graph["nodes"] if n["type"] == "trigger")
    _advance(session, run, graph, trigger_node["id"])
    audit.record(
        session,
        ctx,
        "workflow.run_started",
        "workflow_run",
        run.id,
        {"workflow": d.id, "mode": mode, "status": run.status},
    )
    if commit:
        session.commit()
    return run


def _graph_for(session, run) -> dict:
    if run.version_id:
        return session.get(WorkflowVersion, run.version_id).graph
    return validate_graph(
        dict(session.get(WorkflowDefinition, run.definition_id).draft_graph or {})
    )


def _next(graph, node_id, branch=None) -> Optional[str]:
    for e in graph["edges"]:
        if e["source"] == node_id and (
            branch is None or str(e.get("branch")) == branch
        ):
            return e["target"]
    return None


def _scope(run) -> dict:
    c = run.context or {}
    scope = dict(c.get("event") or {})
    scope.update(
        {
            "input": c.get("input", {}),
            "event": c.get("event", {}),
            "vars": c.get("vars", {}),
            "steps": c.get("steps", {}),
        }
    )
    return scope


def render(template: str, scope: dict) -> str:
    return _TEMPLATE.sub(
        lambda m: str(expr.evaluate(m.group(1), scope)), str(template)
    )[:2000]


def _run_ctx(run) -> RequestContext:
    return RequestContext(
        org_id=run.organization_id,
        environment=run.environment,
        actor_type="workflow",
        actor_id=run.id,
        role=run.role,
    )


def _record(session, run, node, status, output=None, error=None) -> StepRun:
    count = session.execute(select(StepRun.id).where(StepRun.run_id == run.id)).all()
    step = StepRun(
        run_id=run.id,
        seq=len(count) + 1,
        node_id=node["id"],
        node_type=node["type"],
        status=status,
        output=output,
        error=error,
        finished_at=None if status == "waiting" else utcnow(),
    )
    session.add(step)
    session.flush()
    if output is not None:
        ctx = dict(run.context)
        ctx["steps"] = {**ctx.get("steps", {}), node["id"]: output}
        run.context = ctx
    return step


def _finish(session, run, status, error=None):
    run.status, run.error, run.finished_at, run.current_node = (
        status,
        error,
        utcnow(),
        None,
    )
    session.flush()


def _advance(session, run, graph, node_id):
    nodes = {n["id"]: n for n in graph["nodes"]}
    steps = 0
    while node_id:
        steps += 1
        if steps > MAX_STEPS:
            return _finish(session, run, "failed", "Step limit reached")
        node = nodes[node_id]
        run.current_node = node_id
        try:
            outcome = _execute(session, run, graph, node)
        except DomainError as exc:
            _record(session, run, node, "failed", error=f"{exc.code}: {exc.message}")
            return _finish(session, run, "failed", f"{node_id}: {exc.message}")
        if outcome[0] == "wait":
            return None
        if outcome[0] == "end":
            break
        node_id = outcome[1]
    _finish(session, run, "succeeded")


def _execute(session, run, graph, node):
    t, c, nid = node["type"], node.get("config") or {}, node["id"]
    simulate = run.mode == "simulate"
    scope = _scope(run)
    if t == "trigger":
        _record(session, run, node, "succeeded", {"trigger": run.trigger})
    elif t == "end":
        _record(session, run, node, "succeeded", {})
        return ("end",)
    elif t == "condition":
        result = bool(expr.evaluate(c["expression"], scope))
        _record(session, run, node, "succeeded", {"result": result})
        return ("next", _next(graph, nid, "true" if result else "false"))
    elif t == "set":
        values = {k: _jsonable(expr.evaluate(v, scope)) for k, v in c["assign"].items()}
        ctx = dict(run.context)
        ctx["vars"] = {**ctx.get("vars", {}), **values}
        run.context = ctx
        _record(session, run, node, "succeeded", values)
    elif t == "notify":
        message = render(c["message"], scope)
        ctx = dict(run.context)
        ctx["log"] = [
            *ctx.get("log", []),
            {"at": utcnow().isoformat(), "node": nid, "message": message},
        ]
        run.context = ctx
        _record(session, run, node, "succeeded", {"message": message})
    elif t == "delay":
        if simulate:
            _record(
                session,
                run,
                node,
                "succeeded",
                {"simulated": True, "would_wait_seconds": c["seconds"]},
            )
        else:
            resume_at = utcnow() + timedelta(seconds=c["seconds"])
            _record(
                session, run, node, "succeeded", {"resume_at": resume_at.isoformat()}
            )
            nxt = _next(graph, nid)
            if nxt is None:
                return ("end",)
            run.status, run.current_node = "waiting", nxt
            jobs.enqueue(
                session,
                "workflow.resume",
                {"run_id": run.id, "node_id": nxt},
                run_at=resume_at,
                org_id=run.organization_id,
            )
            return ("wait",)
    elif t == "approval":
        if simulate:
            _record(
                session,
                run,
                node,
                "succeeded",
                {
                    "simulated": True,
                    "would_request_approval": True,
                    "approver_role": c.get("approver_role"),
                },
            )
        else:
            _record(
                session,
                run,
                node,
                "waiting",
                {
                    "message": render(c.get("message", "Approval needed"), scope),
                    "approver_role": c.get("approver_role"),
                },
            )
            run.status = "waiting_approval"
            return ("wait",)
    elif t == "http_request":
        problems = _check_url(nid, c.get("url"))
        if problems:
            raise ValidationFailed(problems[0])
        body = {
            "workflow_run_id": run.id,
            "vars": scope["vars"],
            "event": scope["event"],
        }
        if simulate:
            _record(
                session,
                run,
                node,
                "succeeded",
                {"simulated": True, "would_call": c["url"]},
            )
        else:
            try:
                status, text = http_send(
                    c.get("method", "POST"), c["url"], body, timeout=5
                )
            except Exception as exc:
                raise ValidationFailed(f"HTTP request failed: {type(exc).__name__}")
            if status >= 400:
                raise ValidationFailed(f"HTTP request returned {status}")
            _record(
                session,
                run,
                node,
                "succeeded",
                {"status_code": status, "body": text[:500]},
            )
    elif t == "payment":
        _execute_payment(session, run, node, c, scope, simulate)
    return ("next", _next(graph, nid))


def _jsonable(v):
    from decimal import Decimal

    return str(v) if isinstance(v, Decimal) else v


def _execute_payment(session, run, node, c, scope, simulate):
    from ..ledger.service import LedgerService
    from ..payments.service import PaymentService

    if not role_has(run.role, "payments:create"):
        raise Forbidden("This workflow's role isn't allowed to create payments")
    currency = normalize_currency(c["currency"])
    amount = positive_minor(
        str(_jsonable(expr.evaluate(str(c["amount"]), scope))), currency
    )
    cap = positive_minor(str(c["max_amount"]), currency)
    if amount > cap:
        raise ValidationFailed(
            f"Amount {from_minor(amount, currency)} is over this step's limit of "
            f"{from_minor(cap, currency)} {currency}",
            code="WORKFLOW_LIMIT_EXCEEDED",
        )
    ctx = _run_ctx(run)
    src, dst = render(c["source_wallet_id"], scope), render(c["dest_wallet_id"], scope)
    if simulate:
        ledger = LedgerService(session)
        ledger.wallet(src, ctx)
        ledger.wallet(dst, ctx)
        _record(
            session,
            run,
            node,
            "succeeded",
            {
                "simulated": True,
                "would_transfer": from_minor(amount, currency),
                "currency": currency,
                "source_wallet_id": src,
                "dest_wallet_id": dst,
            },
        )
        return
    factory = _cfg("PAYMENT_SERVICE_FACTORY")
    svc = factory(session) if factory else PaymentService(session)
    p = svc.transfer(
        ctx,
        src,
        dst,
        amount,
        currency,
        description=c.get("description") or "Workflow transfer",
        metadata={"workflow_run_id": run.id, "workflow_node": node["id"]},
        idempotency_key=f"wf:{run.id}:{node['id']}",
    )
    _record(
        session,
        run,
        node,
        "succeeded",
        {
            "payment_id": p.id,
            "status": p.status,
            "amount": from_minor(amount, currency),
            "currency": currency,
        },
    )


def get_run(session, ctx, run_id) -> WorkflowRun:
    r = session.get(WorkflowRun, run_id)
    if r is None or r.organization_id != ctx.org_id or r.environment != ctx.environment:
        raise NotFound("Workflow run not found")
    return r


def steps_for(session, run_id):
    return list(
        session.execute(
            select(StepRun).where(StepRun.run_id == run_id).order_by(StepRun.seq)
        ).scalars()
    )


def decide_approval(
    session, ctx, run_id, approve: bool, note: str = None
) -> WorkflowRun:
    run = get_run(session, ctx, run_id)
    if run.status != "waiting_approval":
        raise Conflict("This run isn't waiting for approval")
    graph = _graph_for(session, run)
    node = next(n for n in graph["nodes"] if n["id"] == run.current_node)
    needed = (node.get("config") or {}).get("approver_role")
    if needed and ctx.role not in (needed, "owner", "admin"):
        raise Forbidden(f"Only {needed} (or an owner/admin) can decide this approval")
    if run.started_by == ctx.actor and run.trigger == "manual":
        raise Forbidden(
            "Someone other than the person who started the run must approve it"
        )
    waiting = session.execute(
        select(StepRun).where(
            StepRun.run_id == run.id,
            StepRun.node_id == node["id"],
            StepRun.status == "waiting",
        )
    ).scalar_one()
    waiting.status, waiting.finished_at = (
        "succeeded" if approve else "failed"
    ), utcnow()
    waiting.output = {
        **(waiting.output or {}),
        "decision": "approved" if approve else "rejected",
        "decided_by": ctx.actor,
        "note": note,
    }
    audit.record(
        session,
        ctx,
        "workflow.approval_" + ("approved" if approve else "rejected"),
        "workflow_run",
        run.id,
        {"node": node["id"], "note": note},
    )
    if not approve:
        _finish(
            session,
            run,
            "rejected",
            f"Rejected by {ctx.actor}" + (f": {note}" if note else ""),
        )
    else:
        run.status = "running"
        _advance(session, run, graph, _next(graph, node["id"]))
    session.commit()
    return run


# --------------------------------------------------------------------------- jobs + triggers


@jobs.handler("workflow.resume")
def _resume(session, payload):
    run = session.get(WorkflowRun, payload["run_id"])
    if run is None or run.status != "waiting":
        return
    run.status = "running"
    _advance(session, run, _graph_for(session, run), payload["node_id"])


@jobs.handler("workflow.start")
def _start_from_event(session, payload):
    d = session.get(WorkflowDefinition, payload["definition_id"])
    if d is None or d.status != "active":
        return
    ctx = RequestContext(
        org_id=d.organization_id,
        environment=d.environment,
        actor_type="workflow",
        actor_id=d.id,
        role="viewer",
    )
    start_run(
        session,
        ctx,
        d.id,
        mode="live",
        event=payload.get("event"),
        trigger=payload["event_type"],
        commit=False,
    )


def _on_event(session, ctx, event_type, payload):
    if event_type not in TRIGGER_EVENTS or ctx is None:
        return
    ids = (
        session.execute(
            select(WorkflowDefinition.id).where(
                WorkflowDefinition.organization_id == ctx.org_id,
                WorkflowDefinition.environment == ctx.environment,
                WorkflowDefinition.status == "active",
                WorkflowDefinition.trigger_event == event_type,
            )
        )
        .scalars()
        .all()
    )
    for definition_id in ids:
        jobs.enqueue(
            session,
            "workflow.start",
            {
                "definition_id": definition_id,
                "event_type": event_type,
                "event": payload,
            },
            org_id=ctx.org_id,
        )


events.subscribe("*", _on_event)
