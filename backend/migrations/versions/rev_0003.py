"""Add a rebuildable, sparse index without rewriting stored originals."""

from alembic import op
from sqlalchemy import BigInteger, Column, ForeignKeyConstraint, Integer

revision = "rev_0003"
down_revision = "rev_0002"
branch_labels = None
depends_on = None


def upgrade():
    identifier = BigInteger().with_variant(Integer(), "sqlite")
    op.create_table(
        "revision_file_spans",
        Column("file_id", identifier, primary_key=True, autoincrement=False),
        Column("first_row", identifier, primary_key=True, autoincrement=False),
        Column("last_row", identifier, nullable=False),
        Column("first_line", identifier, nullable=False),
        Column("last_line", identifier, nullable=False),
        Column("byte_offset", identifier, nullable=False),
        Column("byte_count", Integer, nullable=False),
        ForeignKeyConstraint(
            ["file_id"], ["revision_files.id"], name="fk_span_file", ondelete="CASCADE"
        ),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_bin",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_span_line", "revision_file_spans", ["file_id", "last_line", "first_row"])


def downgrade():
    op.drop_table("revision_file_spans")
