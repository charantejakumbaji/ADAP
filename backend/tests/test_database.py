"""Exercise the migration, connection policy and recovery with no external DB."""
from io import StringIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.session import make_engine


def test_postgresql_task_sql_offline():
    output = StringIO()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"), output_buffer=output)
    command.upgrade(config, "0002_gmail_sync:0003_task_history", sql=True)
    sql = output.getvalue()
    assert sql.count("CREATE TABLE") == 4
    assert "facts JSONB" in sql and "review_reasons TEXT[]" in sql
    assert "jsonb_typeof(evidence)" in sql
    assert sql.index("CREATE UNIQUE INDEX uq_account_owner_id") < sql.index("CREATE TABLE tasks")
    assert "REFERENCES extractions (user_id, account_id, task_id, id)" in sql


def test_migration_round_trip_and_metadata_agreement():
    settings = Settings(_env_file=None, testing=True, test_database_url="sqlite:///:memory:")
    engine = make_engine(settings)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        assert set(inspect(connection).get_table_names()) == {
            "users", "auth_identities", "student_profiles", "user_preferences", "alembic_version",
            "connected_accounts", "communications", "sync_runs",
            "ai_runs", "tasks", "extractions", "task_revisions",
        }
        command.check(config)
        command.downgrade(config, "0002_gmail_sync")
        assert "tasks" not in inspect(connection).get_table_names()
        assert "communications" in inspect(connection).get_table_names()
        command.upgrade(config, "head")
        command.check(config)
        command.downgrade(config, "0001_identity_profiles")
        assert "users" in inspect(connection).get_table_names()
        assert "connected_accounts" not in inspect(connection).get_table_names()
        command.downgrade(config, "base")
        assert inspect(connection).get_table_names() == ["alembic_version"]
    engine.dispose()


@pytest.mark.parametrize("unsafe", ["", "sqlite:///development.db", "postgresql://host/dev?sslmode=require"])
def test_test_mode_never_falls_back_to_development(unsafe):
    settings = Settings(_env_file=None, testing=True, test_database_url=unsafe)
    with pytest.raises(ValueError, match="TEST_DATABASE_URL"):
        make_engine(settings)


def test_neon_routes_and_tls_without_opening_connections():
    direct = "postgresql://user@branch.region.neon.tech/db?sslmode=require"
    pooled = direct.replace("branch.", "branch-pooler.")
    settings = Settings(_env_file=None, testing=False, database_url=pooled, database_url_direct=direct)
    assert settings.connection_url().host == "branch-pooler.region.neon.tech"
    assert settings.connection_url(migrations=True).host == "branch.region.neon.tech"
    for invalid in [direct, pooled.replace("require", "disable"), pooled.split("?")[0]]:
        with pytest.raises(ValueError):
            settings.model_copy(update={"database_url": invalid}).connection_url()
    with pytest.raises(ValueError):
        settings.model_copy(update={"database_url_direct": pooled}).connection_url(migrations=True)


def test_first_request_retries_checkout_once(client, monkeypatch):
    factory = client.app.state.session_factory
    original = factory.class_.connection
    failure = OperationalError(None, None, Exception("synthetic connection failure"))
    outcomes = Mock(side_effect=[failure, None, failure, failure])

    def checkout(session, *args, **kwargs):
        outcomes()
        return original(session, *args, **kwargs)

    monkeypatch.setattr(factory.class_, "connection", checkout)
    monkeypatch.setattr("app.db.session.sleep", lambda delay: None)
    assert client.get("health").json() == {"status": "ok"}
    failed = client.get("health")
    assert failed.status_code == 503
    assert "synthetic" not in failed.text
    assert outcomes.call_count == 4
