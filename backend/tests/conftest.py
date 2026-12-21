"""Each test gets a private SQLite database. Never read the developer's .env file."""

from contextlib import ExitStack

import pytest
from fastapi.testclient import TestClient


TEST_DATABASE = "sqlite+pysqlite:///:memory:"
ORIGIN = "http://localhost:5173"


@pytest.fixture
def client_factory(monkeypatch):
    # Set the test environment before importing the app, even for module-level defaults.
    monkeypatch.setenv("TESTING", "true")
    monkeypatch.setenv("TEST_DATABASE_URL", TEST_DATABASE)
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL_DIRECT", "")

    from app.core.config import Settings
    from app.db.models import Base
    from app.main import create_app

    with ExitStack() as cleanup:
        def make_client(app=None, **overrides):
            # A second client can share the app but has its own cookie jar.
            if app is None:
                options = {
                    "demo_enabled": True,
                    "login_attempts": 10,
                    "google_client_id": "",
                    "google_client_secret": "",
                    "gmail_client_id": "",
                    "gmail_client_secret": "",
                    "gmail_redirect_uri": "",
                    "sync_worker_enabled": False,
                    **overrides,
                }
                settings = Settings(
                    _env_file=None,
                    testing=True,
                    frontend_origin=ORIGIN,
                    cookie_secure=False,
                    **options,
                )
                app = create_app(settings)
                engine = app.state.engine
                cleanup.callback(engine.dispose)
                if str(engine.url) != TEST_DATABASE:
                    pytest.fail("Refusing to create tables outside the in-memory test database.")
                Base.metadata.create_all(engine)

            client = TestClient(
                app,
                base_url="http://testserver/api/v1/",
                headers={"Origin": ORIGIN, "X-Requested-With": "ADAP"},
                follow_redirects=False,
            )
            return cleanup.enter_context(client)

        yield make_client


@pytest.fixture
def client(client_factory):
    return client_factory()


@pytest.fixture
def credentials():
    return {"email": "student@example.org", "password": "Only-for-tests-2027!"}


@pytest.fixture
def account(client, credentials):
    response = client.post("auth/register", json=credentials)
    assert response.status_code == 201
    user = response.json()
    client.headers["X-CSRF-Token"] = user["csrf_token"]
    return user
