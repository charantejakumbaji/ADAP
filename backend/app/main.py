"""Run with python -m uvicorn app.main:create_app --factory."""
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import accounts, auth, profiles, tasks
from app.connectors import ConnectorRegistry, GmailConnector, MockGmailConnector
from app.core.config import Settings
from app.core.errors import ApiError, error_response, register_errors
from app.db.session import get_db, make_engine
from app.services.gmail_consent import GmailConsent
from app.services.mailbox_keys import MailboxKeys
from app.services.manual_extraction import ManualExtractor
from app.services.sync_runner import LocalJobRunner, SyncService

logger = logging.getLogger("adap")
PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings)
    sessions = sessionmaker(engine, expire_on_commit=False)
    gmail = GmailConnector(settings.gmail_client_id, settings.gmail_client_secret, settings.gmail_redirect_uri)
    connectors = ConnectorRegistry()
    connectors.register("gmail", gmail)
    connectors.register("demo", MockGmailConnector())
    keys = MailboxKeys.from_settings(settings) if settings.gmail_enabled else None
    sync_service = SyncService(sessions, settings, connectors, keys)
    runner = LocalJobRunner(sync_service)

    # Access logs can contain OAuth callback query strings. Log only safe event names.
    for name in ("uvicorn.access", "httpx", "httpcore", "sqlalchemy.engine", "google.auth"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.sync_worker_enabled:
            runner.start()
        try:
            yield
        finally:
            if settings.sync_worker_enabled:
                await runner.stop()
            engine.dispose()

    app = FastAPI(title="ADAP AI", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = sessions
    app.state.gmail = gmail
    app.state.gmail_consent = GmailConsent()
    app.state.sync_service = sync_service
    app.state.manual_extractor = ManualExtractor.configured(settings.testing)
    app.state.job_runner = runner
    register_errors(app)

    @app.middleware("http")
    async def protect_requests(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if (request.headers.get("origin") != settings.frontend_origin
                    or request.headers.get("x-requested-with") != "ADAP"):
                return error_response(ApiError(403, "CSRF_FAILED", "Reload the app and try again."))
        try:
            response = await call_next(request)
        except Exception as exc:
            # An unhandled traceback could include provider secrets, SQL or personal data.
            logger.error("Request failed (%s)", type(exc).__name__)
            return error_response(ApiError(500, "INTERNAL_ERROR", "Request failed. Please retry."))
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Requested-With", "X-CSRF-Token"],
    )

    @app.get("/health", include_in_schema=False)
    @app.get(f"{PREFIX}/health")
    def health(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    app.include_router(auth.router, prefix=PREFIX)
    app.include_router(profiles.router, prefix=PREFIX)
    app.include_router(accounts.router, prefix=PREFIX)
    app.include_router(tasks.router, prefix=PREFIX)
    return app
