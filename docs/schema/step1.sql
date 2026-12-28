-- DRM_Revision, Step 1 design only. Target: an empty MariaDB 10.2.34 database.
-- Reference DDL only. Use Alembic for initialization and upgrades.
-- Times are UTC supplied by the service. Immutable rows have no edit counter.

CREATE TABLE principals (
    id BIGINT NOT NULL AUTO_INCREMENT,
    actor_kind VARCHAR(16) NOT NULL,
    provider VARCHAR(32) NOT NULL,
    subject_key VARCHAR(128) NOT NULL,
    display_name TEXT NOT NULL,
    enabled TINYINT NOT NULL DEFAULT 1,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_principal_subject (provider, subject_key),
    CHECK (actor_kind IN ('human','service')),
    CHECK (enabled IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE principal_aliases (
    id BIGINT NOT NULL AUTO_INCREMENT,
    principal_id BIGINT NOT NULL,
    source_scope VARCHAR(32) NOT NULL,
    alias_text VARCHAR(128) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_alias_candidate (source_scope, alias_text, principal_id),
    CONSTRAINT fk_alias_principal FOREIGN KEY (principal_id) REFERENCES principals (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE nodes (
    id BIGINT NOT NULL AUTO_INCREMENT,
    code VARCHAR(128) NOT NULL,
    sort_order INT NOT NULL,
    enabled TINYINT NOT NULL DEFAULT 1,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_node_code (code),
    CHECK (enabled IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE node_aliases (
    alias_code VARCHAR(128) NOT NULL,
    node_id BIGINT NOT NULL,
    PRIMARY KEY (alias_code),
    CONSTRAINT fk_node_alias_node FOREIGN KEY (node_id) REFERENCES nodes (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE tools (
    id BIGINT NOT NULL AUTO_INCREMENT,
    code VARCHAR(64) NOT NULL,
    display_name VARCHAR(128) NOT NULL,
    enabled TINYINT NOT NULL DEFAULT 1,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_tool_code (code),
    CHECK (enabled IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- Append-only. A new policy is a new row, even for a small rule change.
CREATE TABLE workflow_policies (
    id BIGINT NOT NULL AUTO_INCREMENT,
    policy_code VARCHAR(64) NOT NULL,
    policy_version INT NOT NULL,
    format_version INT NOT NULL,
    definition LONGTEXT NOT NULL,
    created_at DATETIME(6) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_policy_revision (policy_code, policy_version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE node_tools (
    node_id BIGINT NOT NULL,
    tool_id BIGINT NOT NULL,
    policy_id BIGINT NOT NULL,
    allow_second TINYINT NOT NULL,
    sort_order INT NOT NULL,
    enabled TINYINT NOT NULL DEFAULT 1,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (node_id, tool_id),
    CONSTRAINT fk_nt_node FOREIGN KEY (node_id) REFERENCES nodes (id),
    CONSTRAINT fk_nt_tool FOREIGN KEY (tool_id) REFERENCES tools (id),
    CONSTRAINT fk_nt_policy FOREIGN KEY (policy_id) REFERENCES workflow_policies (id),
    CHECK (allow_second IN (0,1)),
    CHECK (enabled IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE projects (
    id BIGINT NOT NULL AUTO_INCREMENT,
    node_id BIGINT NOT NULL,
    name VARCHAR(160) NOT NULL,
    active_marker TINYINT NULL DEFAULT 1,
    created_at DATETIME(6) NULL,
    deleted_at DATETIME(6) NULL,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_live_project (node_id, name, active_marker),
    CONSTRAINT fk_project_node FOREIGN KEY (node_id) REFERENCES nodes (id),
    CHECK (CHAR_LENGTH(TRIM(name)) > 0),
    CHECK ((deleted_at IS NULL AND active_marker IS NOT NULL AND active_marker = 1)
        OR (deleted_at IS NOT NULL AND active_marker IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE revisions (
    id BIGINT NOT NULL AUTO_INCREMENT,
    project_id BIGINT NOT NULL,
    source_kind VARCHAR(16) NOT NULL,
    import_key VARBINARY(128) NOT NULL,
    request_digest BINARY(32) NOT NULL,
    document_ref TEXT NULL,
    from_label TEXT NULL,
    to_label TEXT NULL,
    source_manifest LONGTEXT NOT NULL,
    content_state VARCHAR(16) NOT NULL,
    imported_at DATETIME(6) NULL,
    recorded_at DATETIME(6) NOT NULL,
    imported_by BIGINT NULL,
    archived_at DATETIME(6) NULL,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_revision_import (project_id, import_key),
    UNIQUE KEY uq_revision_parent (project_id, id),
    KEY ix_revision_time (project_id, imported_at, id),
    CONSTRAINT fk_revision_project FOREIGN KEY (project_id) REFERENCES projects (id),
    CONSTRAINT fk_revision_actor FOREIGN KEY (imported_by) REFERENCES principals (id),
    CHECK (source_kind IN ('web','api','legacy')),
    CHECK (content_state IN ('changes','empty','incomplete'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- The composite reference prevents a project from pointing to another project's revision.
CREATE TABLE project_heads (
    project_id BIGINT NOT NULL,
    revision_id BIGINT NOT NULL,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (project_id),
    CONSTRAINT fk_head_revision FOREIGN KEY (project_id, revision_id) REFERENCES revisions (project_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE revision_files (
    id BIGINT NOT NULL AUTO_INCREMENT,
    revision_id BIGINT NOT NULL,
    file_role VARCHAR(32) NOT NULL,
    file_name TEXT NOT NULL,
    byte_size BIGINT NOT NULL,
    sha256 BINARY(32) NOT NULL,
    file_bytes LONGBLOB NOT NULL,
    PRIMARY KEY (id),
    KEY ix_files_revision (revision_id, file_role),
    CONSTRAINT fk_file_revision FOREIGN KEY (revision_id) REFERENCES revisions (id),
    CHECK (byte_size >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE revision_tools (
    revision_id BIGINT NOT NULL,
    tool_id BIGINT NOT NULL,
    tool_label VARCHAR(128) NOT NULL,
    allow_second TINYINT NOT NULL,
    sort_order INT NOT NULL,
    policy_id BIGINT NOT NULL,
    due_on DATE NULL,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (revision_id, tool_id),
    KEY ix_rt_due (tool_id, due_on, revision_id),
    CONSTRAINT fk_rt_revision FOREIGN KEY (revision_id) REFERENCES revisions (id),
    CONSTRAINT fk_rt_tool FOREIGN KEY (tool_id) REFERENCES tools (id),
    CONSTRAINT fk_rt_policy FOREIGN KEY (policy_id) REFERENCES workflow_policies (id),
    CHECK (allow_second IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE rule_changes (
    id BIGINT NOT NULL AUTO_INCREMENT,
    revision_id BIGINT NOT NULL,
    source_key VARBINARY(128) NOT NULL,
    source_location TEXT NULL,
    sort_order INT NOT NULL,
    display_name TEXT NOT NULL,
    item_kind VARCHAR(16) NOT NULL,
    change_type VARCHAR(16) NOT NULL,
    is_implicit TINYINT NULL,
    unsplit_text LONGTEXT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_change_source (revision_id, source_key),
    UNIQUE KEY uq_change_parent (revision_id, id),
    KEY ix_change_page (revision_id, sort_order, id),
    KEY ix_change_type (revision_id, change_type, sort_order, id),
    KEY ix_change_name (revision_id, display_name(128)),
    CONSTRAINT fk_change_revision FOREIGN KEY (revision_id) REFERENCES revisions (id),
    CHECK (item_kind IN ('rule','der','mtsk','unknown')),
    CHECK (change_type IN ('new','modified','removed')),
    CHECK (is_implicit IS NULL OR is_implicit IN (0,1)),
    CHECK (unsplit_text IS NULL OR change_type = 'modified')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE change_sides (
    change_id BIGINT NOT NULL,
    side_code VARCHAR(3) NOT NULL,
    rule_name TEXT NOT NULL,
    body LONGTEXT NULL,
    description LONGTEXT NULL,
    operator_text TEXT NULL,
    value_text LONGTEXT NULL,
    raw_text LONGTEXT NULL,
    PRIMARY KEY (change_id, side_code),
    CONSTRAINT fk_side_change FOREIGN KEY (change_id) REFERENCES rule_changes (id),
    CHECK (side_code IN ('old','new'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- One row owns exactly one review state, shared by the owners of this tool only.
CREATE TABLE tool_work (
    id BIGINT NOT NULL AUTO_INCREMENT,
    revision_id BIGINT NOT NULL,
    change_id BIGINT NOT NULL,
    tool_id BIGINT NOT NULL,
    second_state VARCHAR(16) NOT NULL,
    structure_version BIGINT NOT NULL DEFAULT 1,
    reviewed TINYINT NOT NULL DEFAULT 0,
    reviewed_by BIGINT NULL,
    reviewed_at DATETIME(6) NULL,
    review_version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_work_change_tool (change_id, tool_id),
    KEY ix_work_change (revision_id, change_id),
    KEY ix_work_review (revision_id, tool_id, reviewed, change_id),
    CONSTRAINT fk_work_change FOREIGN KEY (revision_id, change_id) REFERENCES rule_changes (revision_id, id),
    CONSTRAINT fk_work_tool FOREIGN KEY (revision_id, tool_id) REFERENCES revision_tools (revision_id, tool_id),
    CONSTRAINT fk_work_reviewer FOREIGN KEY (reviewed_by) REFERENCES principals (id),
    CHECK (second_state IN ('none','required','unknown')),
    CHECK (reviewed IN (0,1)),
    CHECK (reviewed = 1 OR (reviewed_by IS NULL AND reviewed_at IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE owner_work (
    work_id BIGINT NOT NULL,
    owner_no TINYINT NOT NULL,
    owner_id BIGINT NULL,
    owner_label TEXT NULL,
    assignment_version BIGINT NOT NULL DEFAULT 1,
    status_code TINYINT NOT NULL DEFAULT 0,
    editor_id BIGINT NULL,
    status_at DATETIME(6) NULL,
    status_version BIGINT NOT NULL DEFAULT 1,
    qa_checked TINYINT NOT NULL DEFAULT 0,
    qa_by BIGINT NULL,
    qa_at DATETIME(6) NULL,
    qa_version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (work_id, owner_no),
    KEY ix_owner_queue (owner_id, status_code, work_id),
    CONSTRAINT fk_owner_work FOREIGN KEY (work_id) REFERENCES tool_work (id),
    CONSTRAINT fk_owner_assignee FOREIGN KEY (owner_id) REFERENCES principals (id),
    CONSTRAINT fk_owner_editor FOREIGN KEY (editor_id) REFERENCES principals (id),
    CONSTRAINT fk_owner_qa FOREIGN KEY (qa_by) REFERENCES principals (id),
    CHECK (owner_no IN (1,2)),
    CHECK (status_code IN (0,1,2,3,4)),
    CHECK (qa_checked IN (0,1)),
    CHECK (qa_checked = 1 OR (qa_by IS NULL AND qa_at IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE annotations (
    change_id BIGINT NOT NULL,
    target_key VARCHAR(128) NOT NULL,
    annotation_kind VARCHAR(8) NOT NULL,
    body LONGTEXT NOT NULL,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (change_id, target_key, annotation_kind),
    CONSTRAINT fk_annotation_change FOREIGN KEY (change_id) REFERENCES rule_changes (id),
    CHECK (annotation_kind IN ('note','comment'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE rule_categories (
    id BIGINT NOT NULL AUTO_INCREMENT,
    name VARCHAR(128) NOT NULL,
    sort_order INT NOT NULL,
    enabled TINYINT NOT NULL DEFAULT 1,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_category_name (name),
    CHECK (enabled IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE change_categories (
    change_id BIGINT NOT NULL,
    category_id BIGINT NULL,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (change_id),
    CONSTRAINT fk_category_change FOREIGN KEY (change_id) REFERENCES rule_changes (id),
    CONSTRAINT fk_category_option FOREIGN KEY (category_id) REFERENCES rule_categories (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- Membership is independent of the owner position on any given change.
CREATE TABLE teams (
    id BIGINT NOT NULL AUTO_INCREMENT,
    code VARCHAR(128) NOT NULL,
    version BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY (id),
    UNIQUE KEY uq_team_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE team_members (
    team_id BIGINT NOT NULL,
    principal_id BIGINT NOT NULL,
    PRIMARY KEY (team_id, principal_id),
    KEY ix_member_teams (principal_id, team_id),
    CONSTRAINT fk_member_team FOREIGN KEY (team_id) REFERENCES teams (id),
    CONSTRAINT fk_member_actor FOREIGN KEY (principal_id) REFERENCES principals (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE team_scopes (
    team_id BIGINT NOT NULL,
    node_id BIGINT NOT NULL,
    tool_id BIGINT NOT NULL,
    capability VARCHAR(32) NOT NULL,
    PRIMARY KEY (team_id, node_id, tool_id, capability),
    CONSTRAINT fk_scope_team FOREIGN KEY (team_id) REFERENCES teams (id),
    CONSTRAINT fk_scope_node FOREIGN KEY (node_id) REFERENCES nodes (id),
    CONSTRAINT fk_scope_tool FOREIGN KEY (tool_id) REFERENCES tools (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- One operation may change several fields. All rows commit with the business write.
CREATE TABLE audit_events (
    id BIGINT NOT NULL AUTO_INCREMENT,
    operation_id BINARY(16) NOT NULL,
    event_no INT NOT NULL,
    happened_at DATETIME(6) NOT NULL,
    actor_id BIGINT NULL,
    source_kind VARCHAR(16) NOT NULL,
    action_code VARCHAR(24) NOT NULL,
    project_id BIGINT NULL,
    revision_id BIGINT NULL,
    change_id BIGINT NULL,
    target_key VARCHAR(160) NOT NULL,
    field_name VARCHAR(64) NOT NULL,
    old_value LONGTEXT NULL,
    new_value LONGTEXT NULL,
    result_version BIGINT NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_event_operation (operation_id, event_no),
    KEY ix_event_project (project_id, id),
    KEY ix_event_revision (revision_id, id),
    KEY ix_event_change (change_id, id),
    KEY ix_event_target (target_key, id),
    KEY ix_event_actor (actor_id, happened_at),
    CONSTRAINT fk_event_actor FOREIGN KEY (actor_id) REFERENCES principals (id),
    CONSTRAINT fk_event_project FOREIGN KEY (project_id) REFERENCES projects (id),
    CONSTRAINT fk_event_revision FOREIGN KEY (project_id, revision_id) REFERENCES revisions (project_id, id),
    CONSTRAINT fk_event_change FOREIGN KEY (revision_id, change_id) REFERENCES rule_changes (revision_id, id),
    CHECK (revision_id IS NULL OR project_id IS NOT NULL),
    CHECK (change_id IS NULL OR revision_id IS NOT NULL),
    CHECK (source_kind IN ('web','api','import','migration','system'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- Migration evidence. Each run identifies one fixed source, scope and mapping.
CREATE TABLE migration_runs (
    id BIGINT NOT NULL AUTO_INCREMENT,
    snapshot_digest BINARY(32) NOT NULL,
    plan_digest BINARY(32) NOT NULL,
    manifest LONGTEXT NOT NULL,
    run_state VARCHAR(16) NOT NULL,
    started_at DATETIME(6) NOT NULL,
    finished_at DATETIME(6) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_run_inputs (snapshot_digest, plan_digest),
    CHECK (run_state IN ('loading','checking','accepted','failed'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE legacy_rows (
    run_id BIGINT NOT NULL,
    source_table VARCHAR(16) NOT NULL,
    source_id BIGINT NOT NULL,
    raw_record LONGTEXT NOT NULL,
    disposition VARCHAR(16) NOT NULL,
    issues LONGTEXT NULL,
    node_id BIGINT NULL,
    project_id BIGINT NULL,
    revision_id BIGINT NULL,
    change_id BIGINT NULL,
    PRIMARY KEY (run_id, source_table, source_id),
    UNIQUE KEY uq_legacy_project (run_id, project_id),
    UNIQUE KEY uq_legacy_revision (run_id, revision_id),
    UNIQUE KEY uq_legacy_change (run_id, change_id),
    KEY ix_legacy_result (run_id, source_table, disposition),
    CONSTRAINT fk_legacy_run FOREIGN KEY (run_id) REFERENCES migration_runs (id),
    CONSTRAINT fk_legacy_node FOREIGN KEY (node_id) REFERENCES nodes (id),
    CONSTRAINT fk_legacy_project FOREIGN KEY (project_id) REFERENCES projects (id),
    CONSTRAINT fk_legacy_revision FOREIGN KEY (revision_id) REFERENCES revisions (id),
    CONSTRAINT fk_legacy_change FOREIGN KEY (change_id) REFERENCES rule_changes (id),
    CHECK (source_table IN ('node','project','revision','rule')),
    CHECK (disposition IN ('mapped','isolated')),
    CHECK (node_id IS NULL OR source_table = 'node'),
    CHECK (project_id IS NULL OR source_table = 'project'),
    CHECK (revision_id IS NULL OR source_table = 'revision'),
    CHECK (change_id IS NULL OR source_table = 'rule'),
    CHECK ((disposition = 'mapped' AND COALESCE(node_id, project_id, revision_id, change_id) IS NOT NULL)
        OR (disposition = 'isolated' AND issues IS NOT NULL
            AND COALESCE(node_id, project_id, revision_id, change_id) IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;
