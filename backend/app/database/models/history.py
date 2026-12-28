from sqlalchemy import (
    BINARY,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
)

from .base import DOCUMENT, ID, INSTANT, OPTIONS, Base


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = Column(ID, primary_key=True)
    operation_id = Column(BINARY(16).with_variant(LargeBinary(), "sqlite"), nullable=False)
    event_no = Column(Integer, nullable=False)
    happened_at = Column(INSTANT, nullable=False)
    actor_id = Column(ID)
    source_kind = Column(String(16), nullable=False)
    action_code = Column(String(24), nullable=False)
    project_id = Column(ID)
    revision_id = Column(ID)
    change_id = Column(ID)
    target_key = Column(String(160), nullable=False)
    field_name = Column(String(64), nullable=False)
    old_value = Column(DOCUMENT)
    new_value = Column(DOCUMENT)
    result_version = Column(ID, nullable=False)
    __table_args__ = (
        UniqueConstraint("operation_id", "event_no", name="uq_event_operation"),
        ForeignKeyConstraint(["actor_id"], ["principals.id"], name="fk_event_actor"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_event_project"),
        ForeignKeyConstraint(
            ["project_id", "revision_id"],
            ["revisions.project_id", "revisions.id"],
            name="fk_event_revision",
        ),
        ForeignKeyConstraint(
            ["revision_id", "change_id"],
            ["rule_changes.revision_id", "rule_changes.id"],
            name="fk_event_change",
        ),
        CheckConstraint("revision_id IS NULL OR project_id IS NOT NULL"),
        CheckConstraint("change_id IS NULL OR revision_id IS NOT NULL"),
        CheckConstraint("source_kind IN ('web','api','import','migration','system')"),
        Index("ix_event_project", "project_id", "id"),
        Index("ix_event_revision", "revision_id", "id"),
        Index("ix_event_change", "change_id", "id"),
        Index("ix_event_target", "target_key", "id"),
        Index("ix_event_actor", "actor_id", "happened_at"),
        OPTIONS,
    )


class MigrationRun(Base):
    __tablename__ = "migration_runs"
    id = Column(ID, primary_key=True)
    snapshot_digest = Column(BINARY(32).with_variant(LargeBinary(), "sqlite"), nullable=False)
    plan_digest = Column(BINARY(32).with_variant(LargeBinary(), "sqlite"), nullable=False)
    manifest = Column(DOCUMENT, nullable=False)
    run_state = Column(String(16), nullable=False)
    started_at = Column(INSTANT, nullable=False)
    finished_at = Column(INSTANT)
    __table_args__ = (
        UniqueConstraint("snapshot_digest", "plan_digest", name="uq_run_inputs"),
        CheckConstraint("run_state IN ('loading','checking','accepted','failed')"),
        OPTIONS,
    )


class LegacyRow(Base):
    __tablename__ = "legacy_rows"
    run_id = Column(ID, primary_key=True, autoincrement=False)
    source_table = Column(String(16), primary_key=True)
    source_id = Column(ID, primary_key=True, autoincrement=False)
    raw_record = Column(DOCUMENT, nullable=False)
    disposition = Column(String(16), nullable=False)
    issues = Column(DOCUMENT)
    node_id = Column(ID)
    project_id = Column(ID)
    revision_id = Column(ID)
    change_id = Column(ID)
    __table_args__ = (
        UniqueConstraint("run_id", "project_id", name="uq_legacy_project"),
        UniqueConstraint("run_id", "revision_id", name="uq_legacy_revision"),
        UniqueConstraint("run_id", "change_id", name="uq_legacy_change"),
        ForeignKeyConstraint(["run_id"], ["migration_runs.id"], name="fk_legacy_run"),
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_legacy_node"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_legacy_project"),
        ForeignKeyConstraint(["revision_id"], ["revisions.id"], name="fk_legacy_revision"),
        ForeignKeyConstraint(["change_id"], ["rule_changes.id"], name="fk_legacy_change"),
        CheckConstraint("source_table IN ('node','project','revision','rule')"),
        CheckConstraint("disposition IN ('mapped','isolated')"),
        CheckConstraint("node_id IS NULL OR source_table = 'node'"),
        CheckConstraint("project_id IS NULL OR source_table = 'project'"),
        CheckConstraint("revision_id IS NULL OR source_table = 'revision'"),
        CheckConstraint("change_id IS NULL OR source_table = 'rule'"),
        CheckConstraint(
            "(disposition = 'mapped' AND COALESCE(node_id, project_id, revision_id, change_id) IS NOT NULL) OR (disposition = 'isolated' AND issues IS NOT NULL AND COALESCE(node_id, project_id, revision_id, change_id) IS NULL)"
        ),
        Index("ix_legacy_result", "run_id", "source_table", "disposition"),
        OPTIONS,
    )
