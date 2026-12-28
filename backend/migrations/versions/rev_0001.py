"""Initial DRM workspace schema."""

from alembic import op
from sqlalchemy import (
    BINARY,
    VARBINARY,
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects import mysql

revision = "rev_0001"
down_revision = None
branch_labels = None
depends_on = None

ID = BigInteger().with_variant(Integer(), "sqlite")
FLAG = SmallInteger().with_variant(mysql.TINYINT(), "mysql")
INSTANT = DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")
DOCUMENT = Text().with_variant(mysql.LONGTEXT(), "mysql")
FILE_BYTES = LargeBinary().with_variant(mysql.LONGBLOB(), "mysql")
OPTIONS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_bin", "mysql_engine": "InnoDB"}


def upgrade():
    op.create_table(
        "principals",
        Column("id", ID, primary_key=True),
        Column("actor_kind", String(16), nullable=False),
        Column("provider", String(32), nullable=False),
        Column("subject_key", String(128), nullable=False),
        Column("display_name", Text, nullable=False),
        Column("enabled", FLAG, nullable=False, server_default=text("1")),
        Column("version", ID, nullable=False, server_default=text("1")),
        UniqueConstraint("provider", "subject_key", name="uq_principal_subject"),
        CheckConstraint("actor_kind IN ('human','service')"),
        CheckConstraint("enabled IN (0,1)"),
        **OPTIONS,
    )
    op.create_table(
        "principal_aliases",
        Column("id", ID, primary_key=True),
        Column("principal_id", ID, nullable=False),
        Column("source_scope", String(32), nullable=False),
        Column("alias_text", String(128), nullable=False),
        UniqueConstraint("source_scope", "alias_text", "principal_id", name="uq_alias_candidate"),
        ForeignKeyConstraint(["principal_id"], ["principals.id"], name="fk_alias_principal"),
        **OPTIONS,
    )
    op.create_table(
        "nodes",
        Column("id", ID, primary_key=True),
        Column("code", String(128), nullable=False),
        Column("sort_order", Integer, nullable=False),
        Column("enabled", FLAG, nullable=False, server_default=text("1")),
        Column("version", ID, nullable=False, server_default=text("1")),
        UniqueConstraint("code", name="uq_node_code"),
        CheckConstraint("enabled IN (0,1)"),
        **OPTIONS,
    )
    op.create_table(
        "node_aliases",
        Column("alias_code", String(128), primary_key=True),
        Column("node_id", ID, nullable=False),
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_node_alias_node"),
        **OPTIONS,
    )
    op.create_table(
        "tools",
        Column("id", ID, primary_key=True),
        Column("code", String(64), nullable=False),
        Column("display_name", String(128), nullable=False),
        Column("enabled", FLAG, nullable=False, server_default=text("1")),
        Column("version", ID, nullable=False, server_default=text("1")),
        UniqueConstraint("code", name="uq_tool_code"),
        CheckConstraint("enabled IN (0,1)"),
        **OPTIONS,
    )
    op.create_table(
        "workflow_policies",
        Column("id", ID, primary_key=True),
        Column("policy_code", String(64), nullable=False),
        Column("policy_version", Integer, nullable=False),
        Column("format_version", Integer, nullable=False),
        Column("definition", DOCUMENT, nullable=False),
        Column("created_at", INSTANT, nullable=False),
        UniqueConstraint("policy_code", "policy_version", name="uq_policy_revision"),
        **OPTIONS,
    )
    op.create_table(
        "node_tools",
        Column("node_id", ID, primary_key=True, autoincrement=False),
        Column("tool_id", ID, primary_key=True, autoincrement=False),
        Column("policy_id", ID, nullable=False),
        Column("allow_second", FLAG, nullable=False),
        Column("sort_order", Integer, nullable=False),
        Column("enabled", FLAG, nullable=False, server_default=text("1")),
        Column("version", ID, nullable=False, server_default=text("1")),
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_nt_node"),
        ForeignKeyConstraint(["tool_id"], ["tools.id"], name="fk_nt_tool"),
        ForeignKeyConstraint(["policy_id"], ["workflow_policies.id"], name="fk_nt_policy"),
        CheckConstraint("allow_second IN (0,1)"),
        CheckConstraint("enabled IN (0,1)"),
        **OPTIONS,
    )
    op.create_table(
        "projects",
        Column("id", ID, primary_key=True),
        Column("node_id", ID, nullable=False),
        Column("name", String(160), nullable=False),
        Column("active_marker", FLAG, server_default=text("1")),
        Column("created_at", INSTANT),
        Column("deleted_at", INSTANT),
        Column("version", ID, nullable=False, server_default=text("1")),
        UniqueConstraint("node_id", "name", "active_marker", name="uq_live_project"),
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_project_node"),
        CheckConstraint("LENGTH(TRIM(name)) > 0"),
        CheckConstraint(
            "(deleted_at IS NULL AND active_marker IS NOT NULL AND active_marker = 1) OR (deleted_at IS NOT NULL AND active_marker IS NULL)"
        ),
        **OPTIONS,
    )
    op.create_table(
        "revisions",
        Column("id", ID, primary_key=True),
        Column("project_id", ID, nullable=False),
        Column("source_kind", String(16), nullable=False),
        Column("import_key", VARBINARY(128).with_variant(LargeBinary(), "sqlite"), nullable=False),
        Column("request_digest", BINARY(32).with_variant(LargeBinary(), "sqlite"), nullable=False),
        Column("document_ref", Text),
        Column("from_label", Text),
        Column("to_label", Text),
        Column("source_manifest", DOCUMENT, nullable=False),
        Column("content_state", String(16), nullable=False),
        Column("imported_at", INSTANT),
        Column("recorded_at", INSTANT, nullable=False),
        Column("imported_by", ID),
        Column("archived_at", INSTANT),
        Column("version", ID, nullable=False, server_default=text("1")),
        UniqueConstraint("project_id", "import_key", name="uq_revision_import"),
        UniqueConstraint("project_id", "id", name="uq_revision_parent"),
        ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_revision_project"),
        ForeignKeyConstraint(["imported_by"], ["principals.id"], name="fk_revision_actor"),
        CheckConstraint("source_kind IN ('web','api','legacy')"),
        CheckConstraint("content_state IN ('changes','empty','incomplete')"),
        **OPTIONS,
    )
    op.create_index("ix_revision_time", "revisions", ["project_id", "imported_at", "id"])
    op.create_table(
        "project_heads",
        Column("project_id", ID, primary_key=True, autoincrement=False),
        Column("revision_id", ID, nullable=False),
        Column("version", ID, nullable=False, server_default=text("1")),
        ForeignKeyConstraint(
            ["project_id", "revision_id"],
            ["revisions.project_id", "revisions.id"],
            name="fk_head_revision",
        ),
        **OPTIONS,
    )
    op.create_table(
        "revision_files",
        Column("id", ID, primary_key=True),
        Column("revision_id", ID, nullable=False),
        Column("file_role", String(32), nullable=False),
        Column("file_name", Text, nullable=False),
        Column("byte_size", ID, nullable=False),
        Column("sha256", BINARY(32).with_variant(LargeBinary(), "sqlite"), nullable=False),
        Column("file_bytes", FILE_BYTES, nullable=False),
        ForeignKeyConstraint(["revision_id"], ["revisions.id"], name="fk_file_revision"),
        CheckConstraint("byte_size >= 0"),
        **OPTIONS,
    )
    op.create_index("ix_files_revision", "revision_files", ["revision_id", "file_role"])
    op.create_table(
        "revision_tools",
        Column("revision_id", ID, primary_key=True, autoincrement=False),
        Column("tool_id", ID, primary_key=True, autoincrement=False),
        Column("tool_label", String(128), nullable=False),
        Column("allow_second", FLAG, nullable=False),
        Column("sort_order", Integer, nullable=False),
        Column("policy_id", ID, nullable=False),
        Column("due_on", Date),
        Column("version", ID, nullable=False, server_default=text("1")),
        ForeignKeyConstraint(["revision_id"], ["revisions.id"], name="fk_rt_revision"),
        ForeignKeyConstraint(["tool_id"], ["tools.id"], name="fk_rt_tool"),
        ForeignKeyConstraint(["policy_id"], ["workflow_policies.id"], name="fk_rt_policy"),
        CheckConstraint("allow_second IN (0,1)"),
        **OPTIONS,
    )
    op.create_index("ix_rt_due", "revision_tools", ["tool_id", "due_on", "revision_id"])
    op.create_table(
        "rule_changes",
        Column("id", ID, primary_key=True),
        Column("revision_id", ID, nullable=False),
        Column("source_key", VARBINARY(128).with_variant(LargeBinary(), "sqlite"), nullable=False),
        Column("source_location", Text),
        Column("sort_order", Integer, nullable=False),
        Column("display_name", Text, nullable=False),
        Column("item_kind", String(16), nullable=False),
        Column("change_type", String(16), nullable=False),
        Column("is_implicit", FLAG),
        Column("unsplit_text", DOCUMENT),
        UniqueConstraint("revision_id", "source_key", name="uq_change_source"),
        UniqueConstraint("revision_id", "id", name="uq_change_parent"),
        ForeignKeyConstraint(["revision_id"], ["revisions.id"], name="fk_change_revision"),
        CheckConstraint("item_kind IN ('rule','der','mtsk','unknown')"),
        CheckConstraint("change_type IN ('new','modified','removed')"),
        CheckConstraint("is_implicit IS NULL OR is_implicit IN (0,1)"),
        CheckConstraint("unsplit_text IS NULL OR change_type = 'modified'"),
        **OPTIONS,
    )
    op.create_index("ix_change_page", "rule_changes", ["revision_id", "sort_order", "id"])
    op.create_index(
        "ix_change_type", "rule_changes", ["revision_id", "change_type", "sort_order", "id"]
    )
    op.create_index(
        "ix_change_name",
        "rule_changes",
        ["revision_id", "display_name"],
        mysql_length={"display_name": 128},
    )
    op.create_table(
        "change_sides",
        Column("change_id", ID, primary_key=True, autoincrement=False),
        Column("side_code", String(3), primary_key=True),
        Column("rule_name", Text, nullable=False),
        Column("body", DOCUMENT),
        Column("description", DOCUMENT),
        Column("operator_text", Text),
        Column("value_text", DOCUMENT),
        Column("raw_text", DOCUMENT),
        ForeignKeyConstraint(["change_id"], ["rule_changes.id"], name="fk_side_change"),
        CheckConstraint("side_code IN ('old','new')"),
        **OPTIONS,
    )
    op.create_table(
        "tool_work",
        Column("id", ID, primary_key=True),
        Column("revision_id", ID, nullable=False),
        Column("change_id", ID, nullable=False),
        Column("tool_id", ID, nullable=False),
        Column("second_state", String(16), nullable=False),
        Column("structure_version", ID, nullable=False, server_default=text("1")),
        Column("reviewed", FLAG, nullable=False, server_default=text("0")),
        Column("reviewed_by", ID),
        Column("reviewed_at", INSTANT),
        Column("review_version", ID, nullable=False, server_default=text("1")),
        UniqueConstraint("change_id", "tool_id", name="uq_work_change_tool"),
        ForeignKeyConstraint(
            ["revision_id", "change_id"],
            ["rule_changes.revision_id", "rule_changes.id"],
            name="fk_work_change",
        ),
        ForeignKeyConstraint(
            ["revision_id", "tool_id"],
            ["revision_tools.revision_id", "revision_tools.tool_id"],
            name="fk_work_tool",
        ),
        ForeignKeyConstraint(["reviewed_by"], ["principals.id"], name="fk_work_reviewer"),
        CheckConstraint("second_state IN ('none','required','unknown')"),
        CheckConstraint("reviewed IN (0,1)"),
        CheckConstraint("reviewed = 1 OR (reviewed_by IS NULL AND reviewed_at IS NULL)"),
        **OPTIONS,
    )
    op.create_index("ix_work_change", "tool_work", ["revision_id", "change_id"])
    op.create_index(
        "ix_work_review", "tool_work", ["revision_id", "tool_id", "reviewed", "change_id"]
    )
    op.create_table(
        "owner_work",
        Column("work_id", ID, primary_key=True, autoincrement=False),
        Column("owner_no", FLAG, primary_key=True),
        Column("owner_id", ID),
        Column("owner_label", Text),
        Column("assignment_version", ID, nullable=False, server_default=text("1")),
        Column("status_code", FLAG, nullable=False, server_default=text("0")),
        Column("editor_id", ID),
        Column("status_at", INSTANT),
        Column("status_version", ID, nullable=False, server_default=text("1")),
        Column("qa_checked", FLAG, nullable=False, server_default=text("0")),
        Column("qa_by", ID),
        Column("qa_at", INSTANT),
        Column("qa_version", ID, nullable=False, server_default=text("1")),
        ForeignKeyConstraint(["work_id"], ["tool_work.id"], name="fk_owner_work"),
        ForeignKeyConstraint(["owner_id"], ["principals.id"], name="fk_owner_assignee"),
        ForeignKeyConstraint(["editor_id"], ["principals.id"], name="fk_owner_editor"),
        ForeignKeyConstraint(["qa_by"], ["principals.id"], name="fk_owner_qa"),
        CheckConstraint("owner_no IN (1,2)"),
        CheckConstraint("status_code IN (0,1,2,3,4)"),
        CheckConstraint("qa_checked IN (0,1)"),
        CheckConstraint("qa_checked = 1 OR (qa_by IS NULL AND qa_at IS NULL)"),
        **OPTIONS,
    )
    op.create_index("ix_owner_queue", "owner_work", ["owner_id", "status_code", "work_id"])
    op.create_table(
        "annotations",
        Column("change_id", ID, primary_key=True, autoincrement=False),
        Column("target_key", String(128), primary_key=True),
        Column("annotation_kind", String(8), primary_key=True),
        Column("body", DOCUMENT, nullable=False),
        Column("version", ID, nullable=False, server_default=text("1")),
        ForeignKeyConstraint(["change_id"], ["rule_changes.id"], name="fk_annotation_change"),
        CheckConstraint("annotation_kind IN ('note','comment')"),
        **OPTIONS,
    )
    op.create_table(
        "rule_categories",
        Column("id", ID, primary_key=True),
        Column("name", String(128), nullable=False),
        Column("sort_order", Integer, nullable=False),
        Column("enabled", FLAG, nullable=False, server_default=text("1")),
        Column("version", ID, nullable=False, server_default=text("1")),
        UniqueConstraint("name", name="uq_category_name"),
        CheckConstraint("enabled IN (0,1)"),
        **OPTIONS,
    )
    op.create_table(
        "change_categories",
        Column("change_id", ID, primary_key=True, autoincrement=False),
        Column("category_id", ID),
        Column("version", ID, nullable=False, server_default=text("1")),
        ForeignKeyConstraint(["change_id"], ["rule_changes.id"], name="fk_category_change"),
        ForeignKeyConstraint(["category_id"], ["rule_categories.id"], name="fk_category_option"),
        **OPTIONS,
    )
    op.create_table(
        "teams",
        Column("id", ID, primary_key=True),
        Column("code", String(128), nullable=False),
        Column("version", ID, nullable=False, server_default=text("1")),
        UniqueConstraint("code", name="uq_team_code"),
        **OPTIONS,
    )
    op.create_table(
        "team_members",
        Column("team_id", ID, primary_key=True, autoincrement=False),
        Column("principal_id", ID, primary_key=True, autoincrement=False),
        ForeignKeyConstraint(["team_id"], ["teams.id"], name="fk_member_team"),
        ForeignKeyConstraint(["principal_id"], ["principals.id"], name="fk_member_actor"),
        **OPTIONS,
    )
    op.create_index("ix_member_teams", "team_members", ["principal_id", "team_id"])
    op.create_table(
        "team_scopes",
        Column("team_id", ID, primary_key=True, autoincrement=False),
        Column("node_id", ID, primary_key=True, autoincrement=False),
        Column("tool_id", ID, primary_key=True, autoincrement=False),
        Column("capability", String(32), primary_key=True),
        ForeignKeyConstraint(["team_id"], ["teams.id"], name="fk_scope_team"),
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_scope_node"),
        ForeignKeyConstraint(["tool_id"], ["tools.id"], name="fk_scope_tool"),
        **OPTIONS,
    )
    op.create_table(
        "audit_events",
        Column("id", ID, primary_key=True),
        Column("operation_id", BINARY(16).with_variant(LargeBinary(), "sqlite"), nullable=False),
        Column("event_no", Integer, nullable=False),
        Column("happened_at", INSTANT, nullable=False),
        Column("actor_id", ID),
        Column("source_kind", String(16), nullable=False),
        Column("action_code", String(24), nullable=False),
        Column("project_id", ID),
        Column("revision_id", ID),
        Column("change_id", ID),
        Column("target_key", String(160), nullable=False),
        Column("field_name", String(64), nullable=False),
        Column("old_value", DOCUMENT),
        Column("new_value", DOCUMENT),
        Column("result_version", ID, nullable=False),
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
        **OPTIONS,
    )
    op.create_index("ix_event_project", "audit_events", ["project_id", "id"])
    op.create_index("ix_event_revision", "audit_events", ["revision_id", "id"])
    op.create_index("ix_event_change", "audit_events", ["change_id", "id"])
    op.create_index("ix_event_target", "audit_events", ["target_key", "id"])
    op.create_index("ix_event_actor", "audit_events", ["actor_id", "happened_at"])
    op.create_table(
        "migration_runs",
        Column("id", ID, primary_key=True),
        Column("snapshot_digest", BINARY(32).with_variant(LargeBinary(), "sqlite"), nullable=False),
        Column("plan_digest", BINARY(32).with_variant(LargeBinary(), "sqlite"), nullable=False),
        Column("manifest", DOCUMENT, nullable=False),
        Column("run_state", String(16), nullable=False),
        Column("started_at", INSTANT, nullable=False),
        Column("finished_at", INSTANT),
        UniqueConstraint("snapshot_digest", "plan_digest", name="uq_run_inputs"),
        CheckConstraint("run_state IN ('loading','checking','accepted','failed')"),
        **OPTIONS,
    )
    op.create_table(
        "legacy_rows",
        Column("run_id", ID, primary_key=True, autoincrement=False),
        Column("source_table", String(16), primary_key=True),
        Column("source_id", ID, primary_key=True, autoincrement=False),
        Column("raw_record", DOCUMENT, nullable=False),
        Column("disposition", String(16), nullable=False),
        Column("issues", DOCUMENT),
        Column("node_id", ID),
        Column("project_id", ID),
        Column("revision_id", ID),
        Column("change_id", ID),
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
        **OPTIONS,
    )
    op.create_index("ix_legacy_result", "legacy_rows", ["run_id", "source_table", "disposition"])


def downgrade():
    op.drop_table("legacy_rows")
    op.drop_table("migration_runs")
    op.drop_table("audit_events")
    op.drop_table("team_scopes")
    op.drop_table("team_members")
    op.drop_table("teams")
    op.drop_table("change_categories")
    op.drop_table("rule_categories")
    op.drop_table("annotations")
    op.drop_table("owner_work")
    op.drop_table("tool_work")
    op.drop_table("change_sides")
    op.drop_table("rule_changes")
    op.drop_table("revision_tools")
    op.drop_table("revision_files")
    op.drop_table("project_heads")
    op.drop_table("revisions")
    op.drop_table("projects")
    op.drop_table("node_tools")
    op.drop_table("workflow_policies")
    op.drop_table("tools")
    op.drop_table("node_aliases")
    op.drop_table("nodes")
    op.drop_table("principal_aliases")
    op.drop_table("principals")
