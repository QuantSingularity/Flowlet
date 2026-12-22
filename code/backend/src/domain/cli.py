"""Flask CLI commands for platform domains."""

import json

import click
from flask.cli import AppGroup

ledger_cli = AppGroup("ledger", help="Ledger integrity tools.")


@ledger_cli.command("verify")
@click.option("--org", "org_id", default=None, help="Organization id (default: all).")
@click.option("--env", "environment", default=None, type=click.Choice(["sandbox", "live"]))
def ledger_verify(org_id, environment):
    """Check projection = sum(postings) and every entry balances per currency."""
    from ..models.database import db
    from .ledger.service import LedgerService
    from .tenancy.context import RequestContext
    from .tenancy.models import Organization

    orgs = [db.session.get(Organization, org_id)] if org_id else db.session.query(Organization).all()
    envs = [environment] if environment else ["sandbox", "live"]
    svc = LedgerService(db.session)
    total = 0
    for org in orgs:
        if org is None:
            raise click.ClickException(f"Organization {org_id} not found")
        for env in envs:
            issues = svc.verify(RequestContext.system(org.id, env))
            total += len(issues)
            for issue in issues:
                click.echo(json.dumps({"org": org.id, "env": env, **issue}))
    click.echo(f"ledger verify: {total} issue(s) across {len(orgs)} organization(s)")
    if total:
        raise SystemExit(1)


models_cli = AppGroup("models", help="Fraud model release governance (operators only).")


def _registry():
    from ml_services.config import get_settings
    from ml_services.core.registry import ModelRegistry

    s = get_settings()
    return ModelRegistry(s.model_dir, s.signing_key, s.keep_versions)


@models_cli.command("list")
def models_list():
    """List model releases and their governance status."""
    from ..models.database import db
    from .fraud.governance import releases

    for r in releases(db.session):
        click.echo(json.dumps(r.to_dict()))


@models_cli.command("register")
@click.argument("version")
@click.option("--model", "model_name", default="fraud_ensemble")
@click.option("--trained-by", required=True)
@click.option("--report", "report_path", type=click.Path(exists=True), default=None,
              help="JSON evaluation report (dataset_version, dataset_kind, baseline, metrics).")
def models_register(version, model_name, trained_by, report_path):
    """Register a saved model version as a release candidate."""
    from ..models.database import db
    from .fraud.governance import register_candidate

    report = json.load(open(report_path)) if report_path else {}
    click.echo(json.dumps(register_candidate(db.session, model_name, version, trained_by, report).to_dict()))


@models_cli.command("approve")
@click.argument("release_id")
@click.option("--approver", required=True)
def models_approve(release_id, approver):
    """Approve a candidate (requires a complete report and a different approver)."""
    from ..models.database import db
    from .fraud.governance import approve

    click.echo(json.dumps(approve(db.session, release_id, approver).to_dict()))


@models_cli.command("activate")
@click.argument("release_id")
def models_activate(release_id):
    """Point the registry at an approved release."""
    from ..models.database import db
    from .fraud.governance import activate

    click.echo(json.dumps(activate(db.session, release_id, registry=_registry()).to_dict()))


@click.command("worker")
@click.option("--once", is_flag=True, help="Run due jobs, then exit.")
@click.option("--poll", default=1.0, show_default=True, help="Seconds to sleep when idle.")
def worker_cmd(once, poll):
    """Run background jobs: webhook deliveries, workflow delays and event triggers."""
    from ..models.database import db
    from . import jobs

    if once:
        click.echo(f"ran {jobs.run_pending(db.session, limit=1000)} job(s)")
        return
    click.echo("Flowlet worker started; Ctrl+C to stop")
    jobs.work_forever(db.session, poll_seconds=poll)


def register_cli(app) -> None:
    app.cli.add_command(worker_cmd)
    app.cli.add_command(ledger_cli)
    app.cli.add_command(models_cli)
