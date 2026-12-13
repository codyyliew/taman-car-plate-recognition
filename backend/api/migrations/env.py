from alembic import context
from sqlalchemy import Connection

from backend.db import make_engine
from backend.schema import Base


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = make_engine()
    with engine.connect() as connection:
        run_migrations(connection)
    engine.dispose()


run_migrations_online()
