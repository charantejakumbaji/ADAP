"""Run with python -m uvicorn app.main:create_app --factory."""
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import auth, profiles
from app.core.config import Settings
from app.core.errors import ApiError, error_response, register_errors
from app.db.session import get_db, make_engine

logger = logging.getLogger("adap")
PREFIX = "/api/v1"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = make_engine(settings)

    # Access logs can contain OAuth callback query strings. Log only safe event names.
    for name in ("uvicorn.access", "httpx", "httpcore", "sqlalchemy.engine", "google.auth"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(title="ADAP AI", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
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
    return app
