"""Flask CLI commands for platform domains."""

import json

import click
from flask.cli import AppGroup

ledger_cli = AppGroup("ledger", help="Ledger integrity tools.")


@ledger_cli.command("verify")
@click.option("--org", "org_id", default=None, help="Organization id (default: all).")
@click.option(
    "--env", "environment", default=None, type=click.Choice(["sandbox", "live"])
)
def ledger_verify(org_id, environment):
    """Check projection = sum(postings) and every entry balances per currency."""
    from ..models.database import db
    from .ledger.service import LedgerService
    from .tenancy.context import RequestContext
    from .tenancy.models import Organization

    orgs = (
        [db.session.get(Organization, org_id)]
        if org_id
        else db.session.query(Organization).all()
    )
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
@click.option(
    "--report",
    "report_path",
    type=click.Path(exists=True),
    default=None,
    help="JSON evaluation report (dataset_version, dataset_kind, baseline, metrics).",
)
def models_register(version, model_name, trained_by, report_path):
    """Register a saved model version as a release candidate."""
    from ..models.database import db
    from .fraud.governance import register_candidate

    report = json.load(open(report_path)) if report_path else {}
    click.echo(
        json.dumps(
            register_candidate(
                db.session, model_name, version, trained_by, report
            ).to_dict()
        )
    )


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

    click.echo(
        json.dumps(activate(db.session, release_id, registry=_registry()).to_dict())
    )


@click.command("worker")
@click.option("--once", is_flag=True, help="Run due jobs, then exit.")
@click.option(
    "--poll", default=1.0, show_default=True, help="Seconds to sleep when idle."
)
def worker_cmd(once, poll):
    """Run background jobs: webhook deliveries, workflow delays and event triggers."""
    from ..models.database import db
    from . import jobs

    if once:
        click.echo(f"ran {jobs.run_pending(db.session, limit=1000)} job(s)")
        return
    click.echo("Flowlet worker started; Ctrl+C to stop")
    jobs.work_forever(db.session, poll_seconds=poll)


@click.command("seed-sandbox")
@click.option(
    "--email", default=None, help="Seed the personal organization of this user."
)
@click.option("--org", "org_id", default=None, help="Organization id to seed.")
def seed_sandbox_cmd(email, org_id):
    """Create test wallets, payments, cases and workflows in an org's sandbox."""
    from sqlalchemy import func, select

    from ..models.database import db
    from ..models.user import User
    from .seed import seed_sandbox
    from .tenancy.service import ensure_personal_org

    if not (email or org_id):
        raise click.UsageError("Pass --email or --org")
    if email:
        user = db.session.execute(
            select(User).where(func.lower(User.email) == email.lower())
        ).scalar()
        if user is None:
            raise click.ClickException(f"No user with email {email}")
        org_id = ensure_personal_org(db.session, user).organization_id
    click.echo(json.dumps({"org": org_id, **seed_sandbox(db.session, org_id)}))


@click.command("seed-demo")
@click.option(
    "--accounts-only",
    is_flag=True,
    help="Create the sign-in accounts without activity data.",
)
@click.option(
    "--fresh",
    is_flag=True,
    help="Retire the existing demo workspace and build a new one.",
)
def seed_demo_cmd(accounts_only, fresh):
    """Create the demo sign-in accounts and the Lumen Pay demo workspace (development only)."""
    from flask import current_app

    from ..models.database import db
    from .demo import ensure_demo, retire_demo_workspace

    if not current_app.config.get("DEMO_ACCOUNTS_ENABLED"):
        raise click.ClickException(
            "Demo accounts are disabled (DEMO_ACCOUNTS_ENABLED is off for this config)."
        )
    if fresh:
        retire_demo_workspace(db.session)
    click.echo(json.dumps(ensure_demo(db.session, with_data=not accounts_only)))


def register_cli(app) -> None:
    app.cli.add_command(worker_cmd)
    app.cli.add_command(seed_sandbox_cmd)
    app.cli.add_command(seed_demo_cmd)
    app.cli.add_command(ledger_cli)
    app.cli.add_command(models_cli)
