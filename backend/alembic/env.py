"""Read the direct URL only. Never copy credentials into Alembic's config."""
from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import Settings
from app.db.models import Base

target_metadata = Base.metadata


def run_online():
    # Tests inject their own in-memory connection and do not read an env file.
    connection = context.config.attributes.get("connection")
    if connection is not None:
        migrate(connection)
        return
    url = Settings().connection_url(migrations=True)
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()


def migrate(connection):
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    run_online()
