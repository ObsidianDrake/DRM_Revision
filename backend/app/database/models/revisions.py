from sqlalchemy import (
    BINARY,
    VARBINARY,
    CheckConstraint,
    Column,
    Date,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)

from .base import DOCUMENT, FILE_BYTES, FLAG, ID, INSTANT, OPTIONS, Base


class Project(Base):
    __tablename__ = "projects"
    id = Column(ID, primary_key=True)
    node_id = Column(ID, nullable=False)
    name = Column(String(160), nullable=False)
    active_marker = Column(FLAG, server_default=text("1"))
    created_at = Column(INSTANT)
    deleted_at = Column(INSTANT)
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("node_id", "name", "active_marker", name="uq_live_project"),
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_project_node"),
        CheckConstraint("LENGTH(TRIM(name)) > 0"),
        CheckConstraint(
            "(deleted_at IS NULL AND active_marker IS NOT NULL AND active_marker = 1) OR (deleted_at IS NOT NULL AND active_marker IS NULL)"
        ),
        OPTIONS,
    )


class Revision(Base):
    __tablename__ = "revisions"
    id = Column(ID, primary_key=True)
    project_id = Column(ID, nullable=False)
    source_kind = Column(String(16), nullable=False)
    import_key = Column(VARBINARY(128).with_variant(LargeBinary(), "sqlite"), nullable=False)
    request_digest = Column(BINARY(32).with_variant(LargeBinary(), "sqlite"), nullable=False)
    document_ref = Column(Text)
    from_label = Column(Text)
    to_label = Column(Text)
    source_manifest = Column(DOCUMENT, nullable=False)
    content_state = Column(String(16), nullable=False)
    imported_at = Column(INSTANT)
    recorded_at = Column(INSTANT, nullable=False)
    imported_by = Column(ID)
    archived_at = Column(INSTANT)
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("project_id", "import_key", name="uq_revision_import"),
        UniqueConstraint("project_id", "id", name="uq_revision_parent"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_revision_project"),
        ForeignKeyConstraint(["imported_by"], ["principals.id"], name="fk_revision_actor"),
        CheckConstraint("source_kind IN ('web','api','legacy')"),
        CheckConstraint("content_state IN ('changes','empty','incomplete')"),
        Index("ix_revision_time", "project_id", "imported_at", "id"),
        OPTIONS,
    )


class ProjectHead(Base):
    __tablename__ = "project_heads"
    project_id = Column(ID, primary_key=True, autoincrement=False)
    revision_id = Column(ID, nullable=False)
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "revision_id"],
            ["revisions.project_id", "revisions.id"],
            name="fk_head_revision",
        ),
        OPTIONS,
    )


class RevisionFile(Base):
    __tablename__ = "revision_files"
    id = Column(ID, primary_key=True)
    revision_id = Column(ID, nullable=False)
    file_role = Column(String(32), nullable=False)
    file_name = Column(Text, nullable=False)
    byte_size = Column(ID, nullable=False)
    sha256 = Column(BINARY(32).with_variant(LargeBinary(), "sqlite"), nullable=False)
    file_bytes = Column(FILE_BYTES, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(["revision_id"], ["revisions.id"], name="fk_file_revision"),
        CheckConstraint("byte_size >= 0"),
        Index("ix_files_revision", "revision_id", "file_role"),
        OPTIONS,
    )


class RevisionFileChunk(Base):
    __tablename__ = "revision_file_chunks"
    file_id = Column(ID, primary_key=True, autoincrement=False)
    chunk_no = Column(ID, primary_key=True, autoincrement=False)
    data = Column(FILE_BYTES, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(["file_id"], ["revision_files.id"], name="fk_chunk_file"),
        CheckConstraint("chunk_no > 0"),
        OPTIONS,
    )


class RevisionFileSpan(Base):
    """One seek point per bounded window, including continuations of long lines."""

    __tablename__ = "revision_file_spans"
    file_id = Column(ID, primary_key=True, autoincrement=False)
    first_row = Column(ID, primary_key=True, autoincrement=False)
    last_row = Column(ID, nullable=False)
    first_line = Column(ID, nullable=False)
    last_line = Column(ID, nullable=False)
    byte_offset = Column(ID, nullable=False)
    byte_count = Column(Integer, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(
            ["file_id"], ["revision_files.id"], name="fk_span_file", ondelete="CASCADE"
        ),
        Index("ix_span_line", "file_id", "last_line", "first_row"),
        OPTIONS,
    )


class RevisionTool(Base):
    __tablename__ = "revision_tools"
    revision_id = Column(ID, primary_key=True, autoincrement=False)
    tool_id = Column(ID, primary_key=True, autoincrement=False)
    tool_label = Column(String(128), nullable=False)
    allow_second = Column(FLAG, nullable=False)
    sort_order = Column(Integer, nullable=False)
    policy_id = Column(ID, nullable=False)
    due_on = Column(Date)
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        ForeignKeyConstraint(["revision_id"], ["revisions.id"], name="fk_rt_revision"),
        ForeignKeyConstraint(["tool_id"], ["tools.id"], name="fk_rt_tool"),
        ForeignKeyConstraint(["policy_id"], ["workflow_policies.id"], name="fk_rt_policy"),
        CheckConstraint("allow_second IN (0,1)"),
        Index("ix_rt_due", "tool_id", "due_on", "revision_id"),
        OPTIONS,
    )
