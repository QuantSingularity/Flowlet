"""Alembic migrations build every src/domain table exactly as the models define it."""

import os

import sqlalchemy as sa
from flask_migrate import downgrade, upgrade

from app import create_app
from src.models.database import db

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_upgrade_creates_domain_tables_and_downgrades(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    monkeypatch.setenv("FLOWLET_SKIP_CREATE_ALL", "1")
    from src.config.settings import TestingConfig

    monkeypatch.setattr(TestingConfig, "SQLALCHEMY_DATABASE_URI", url)
    app = create_app("testing")
    directory = os.path.join(HERE, "migrations")
    with app.app_context():
        upgrade(directory=directory)
        insp = sa.inspect(db.engine)
        domain = [
            m.local_table
            for m in db.Model.registry.mappers
            if m.class_.__module__.startswith("src.domain")
        ]
        assert len(domain) >= 30
        for table in domain:
            cols = {c["name"] for c in insp.get_columns(table.name)}
            assert cols == {c.name for c in table.columns}, table.name
        downgrade(directory=directory, revision="002_fraud_alerts")
        assert "payments" not in sa.inspect(db.engine).get_table_names()
        upgrade(directory=directory)
        assert "payments" in sa.inspect(db.engine).get_table_names()
