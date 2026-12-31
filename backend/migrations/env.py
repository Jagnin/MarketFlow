"""Run migrations with the same connection as the local application."""

from alembic import context

from app.accounts import models as account_models  # noqa: F401
from app.assets import models as asset_models  # noqa: F401
from app.assets import templates as asset_templates  # noqa: F401
from app.briefings import models as briefing_models  # noqa: F401
from app.calendar import models as calendar_models  # noqa: F401
from app.campaigns import models as campaign_models  # noqa: F401
from app.db import Base
from app.feeds import models as feed_models  # noqa: F401
from app.intelligence import models as intelligence_models  # noqa: F401
from app.jobs import models as job_models  # noqa: F401
from app.library import models  # noqa: F401
from app.planning import models as planning_models  # noqa: F401
from app.projects import models as project_models  # noqa: F401
from app.prompts import models as prompt_models  # noqa: F401
from app.publishing import models as publishing_models  # noqa: F401
from app.review import models as review_models  # noqa: F401
from app.system import models as system_models  # noqa: F401
from app.writing import models as writing_models  # noqa: F401

connection = context.config.attributes["connection"]
sqlite = connection.dialect.name == "sqlite"
context.configure(
    connection=connection,
    target_metadata=Base.metadata,
    transactional_ddl=True if sqlite else None,
)
with context.begin_transaction():
    # sqlite3 can defer BEGIN past ALTER TABLE, even inside a SQLAlchemy
    # transaction. Keep the full migration chain and its version row atomic.
    if sqlite and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    context.run_migrations()
