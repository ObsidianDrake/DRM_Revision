"""Retire comments. Retain each note's target, text and optimistic lock version."""

from alembic import op
from sqlalchemy import CheckConstraint, Column, String

revision = "rev_0004"
down_revision = "rev_0003"
branch_labels = None
depends_on = None


def upgrade():
    # A comment and note can share the new key, even when both bodies are empty.
    op.execute("DELETE FROM annotations WHERE annotation_kind = 'comment'")
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("annotations", recreate="always") as batch:
            batch.drop_column("annotation_kind")
    else:
        # Replace the PK in one ALTER so the change_id FK always has an index.
        op.execute(
            "ALTER TABLE annotations DROP PRIMARY KEY, DROP COLUMN annotation_kind, "
            "ADD PRIMARY KEY (change_id, target_key)"
        )


def downgrade():
    # Restore the old schema and identify existing rows as notes. Deleted comments
    # can only be recovered from a backup.
    if op.get_bind().dialect.name == "sqlite":
        op.add_column(
            "annotations",
            Column("annotation_kind", String(8), nullable=False, server_default="note"),
        )
        with op.batch_alter_table(
            "annotations",
            recreate="always",
            naming_convention={"pk": "pk_annotations"},
            table_args=(CheckConstraint("annotation_kind IN ('note','comment')"),),
        ) as batch:
            batch.alter_column("annotation_kind", server_default=None)
            batch.drop_constraint("pk_annotations", type_="primary")
            batch.create_primary_key(
                "pk_annotations", ["change_id", "target_key", "annotation_kind"]
            )
    else:
        op.execute(
            "ALTER TABLE annotations ADD COLUMN annotation_kind VARCHAR(8) NOT NULL "
            "DEFAULT 'note' AFTER target_key, DROP PRIMARY KEY, "
            "ADD PRIMARY KEY (change_id, target_key, annotation_kind), "
            "ADD CHECK (annotation_kind IN ('note','comment'))"
        )
        op.execute("ALTER TABLE annotations ALTER COLUMN annotation_kind DROP DEFAULT")
