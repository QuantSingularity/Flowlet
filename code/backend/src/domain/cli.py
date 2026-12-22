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


def register_cli(app) -> None:
    app.cli.add_command(ledger_cli)
