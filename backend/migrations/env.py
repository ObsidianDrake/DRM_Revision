from alembic import context
from app.database.models import Base

context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=Base.metadata,
    version_table="revision_schema_version",
    compare_type=True,
)
with context.begin_transaction():
    context.run_migrations()
