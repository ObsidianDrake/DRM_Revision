"""Keep existing originals intact and allow additional file chunks."""

from alembic import op
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
)
from sqlalchemy.dialects import mysql

revision = "rev_0002"
down_revision = "rev_0001"
branch_labels = None
depends_on = None


def upgrade():
    identifier = BigInteger().with_variant(Integer(), "sqlite")
    op.create_table(
        "revision_file_chunks",
        Column("file_id", identifier, primary_key=True, autoincrement=False),
        Column("chunk_no", identifier, primary_key=True, autoincrement=False),
        Column("data", LargeBinary().with_variant(mysql.LONGBLOB(), "mysql"), nullable=False),
        ForeignKeyConstraint(["file_id"], ["revision_files.id"], name="fk_chunk_file"),
        CheckConstraint("chunk_no > 0"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_bin",
        mysql_engine="InnoDB",
    )


def downgrade():
    if op.get_bind().exec_driver_sql("SELECT 1 FROM revision_file_chunks LIMIT 1").first():
        raise RuntimeError("Cannot remove file chunks while large originals are stored.")
    op.drop_table("revision_file_chunks")
