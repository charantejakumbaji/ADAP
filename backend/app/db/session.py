from collections.abc import Iterator
from time import sleep

from fastapi import Request
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings


def make_engine(settings: Settings) -> Engine:
    url = settings.connection_url()
    if settings.testing:
        engine = create_engine(
            url, poolclass=StaticPool, connect_args={"check_same_thread": False},
            hide_parameters=True,
        )

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

        return engine

    return create_engine(
        url, pool_pre_ping=True, pool_recycle=120, pool_size=3, max_overflow=2,
        pool_timeout=8, hide_parameters=True,
        connect_args={"connect_timeout": 6, "prepare_threshold": None},
    )


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as db:
        # Wake a sleeping compute. Only retry checkout, never replay a user's write.
        try:
            db.connection()
        except OperationalError:
            db.rollback()
            sleep(0.4)
            db.connection()
        yield db
