"""Fraud model release governance.

A model version goes ``candidate → approved → active → retired``.
* Approval needs an evaluation report with a dataset version, metrics
  (precision, recall, pr_auc) and a baseline comparison, and an approver
  other than the person who trained it.
* Activation needs approval and is the only path that moves the registry's
  CURRENT pointer. Nothing is promoted automatically.
Reports built on synthetic data must say so (``dataset_kind: synthetic``)
and are shown as such; they are not evidence of production performance.
"""

from datetime import datetime, timezone

from sqlalchemy import select

from ..errors import Conflict, Forbidden, NotFound, ValidationFailed
from .models import ModelRelease

REQUIRED_METRICS = ("precision", "recall", "pr_auc")


def register_candidate(
    session, model_name: str, version: str, trained_by: str, report: dict = None
) -> ModelRelease:
    existing = session.execute(
        select(ModelRelease).where(
            ModelRelease.model_name == model_name, ModelRelease.version == version
        )
    ).scalar_one_or_none()
    if existing:
        raise Conflict("This model version is already registered")
    rel = ModelRelease(
        model_name=model_name,
        version=version,
        trained_by=trained_by,
        evaluation_report=report or {},
    )
    session.add(rel)
    session.commit()
    return rel


def _validate_report(report: dict):
    if not report:
        raise ValidationFailed("An evaluation report is required before approval")
    missing = [
        k for k in ("dataset_version", "dataset_kind", "baseline") if not report.get(k)
    ]
    metrics = report.get("metrics") or {}
    missing += [f"metrics.{m}" for m in REQUIRED_METRICS if metrics.get(m) is None]
    if missing:
        raise ValidationFailed(f"Evaluation report is missing: {', '.join(missing)}")


def approve(
    session, release_id: str, approver: str, report: dict = None
) -> ModelRelease:
    rel = session.get(ModelRelease, release_id)
    if rel is None:
        raise NotFound("Model release not found")
    if rel.status != "candidate":
        raise Conflict(f"Release is {rel.status}")
    if report:
        rel.evaluation_report = report
    _validate_report(rel.evaluation_report or {})
    if approver == rel.trained_by:
        raise Forbidden("The person who trained a model can't approve it")
    rel.status, rel.approved_by, rel.approved_at = (
        "approved",
        approver,
        datetime.now(timezone.utc),
    )
    session.commit()
    return rel


def activate(session, release_id: str, registry=None) -> ModelRelease:
    rel = session.get(ModelRelease, release_id)
    if rel is None:
        raise NotFound("Model release not found")
    if rel.status != "approved":
        raise Conflict("Only approved releases can be activated")
    if registry is not None:
        registry.promote(rel.model_name, rel.version)
    for other in session.execute(
        select(ModelRelease).where(
            ModelRelease.model_name == rel.model_name, ModelRelease.status == "active"
        )
    ).scalars():
        other.status = "retired"
    rel.status, rel.activated_at = "active", datetime.now(timezone.utc)
    session.commit()
    return rel


def releases(session):
    return list(
        session.execute(
            select(ModelRelease).order_by(ModelRelease.created_at.desc())
        ).scalars()
    )
