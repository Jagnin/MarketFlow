"""Run migrations with the same connection as the local application."""

from alembic import context

from app.db import Base
from app.library import models  # noqa: F401

context.configure(connection=context.config.attributes["connection"], target_metadata=Base.metadata)
with context.begin_transaction():
    context.run_migrations()
