"""Alembic environment. The database URL comes from PAPERLINE_DATABASE_URL."""

from alembic import context
from sqlalchemy import create_engine

from paperline.persistence.models import Base
from paperline.settings import get_settings


def include_object(obj, name, type_, reflected, compare_to):  # type: ignore[no-untyped-def]
    # Alembic cannot compare indexes on expressions reliably.
    return not (type_ == "index" and name == "uq_users_email_lower")


def run() -> None:
    url = context.config.attributes.get("url") or get_settings().database_url.get_secret_value()
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_object=include_object,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run()
