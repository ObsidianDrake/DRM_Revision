from sqlalchemy import (
    VARBINARY,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)

from .base import DOCUMENT, FLAG, ID, INSTANT, OPTIONS, Base


class RuleChange(Base):
    __tablename__ = "rule_changes"
    id = Column(ID, primary_key=True)
    revision_id = Column(ID, nullable=False)
    source_key = Column(VARBINARY(128).with_variant(LargeBinary(), "sqlite"), nullable=False)
    source_location = Column(Text)
    sort_order = Column(Integer, nullable=False)
    display_name = Column(Text, nullable=False)
    item_kind = Column(String(16), nullable=False)
    change_type = Column(String(16), nullable=False)
    is_implicit = Column(FLAG)
    unsplit_text = Column(DOCUMENT)
    __table_args__ = (
        UniqueConstraint("revision_id", "source_key", name="uq_change_source"),
        UniqueConstraint("revision_id", "id", name="uq_change_parent"),
        ForeignKeyConstraint(["revision_id"], ["revisions.id"], name="fk_change_revision"),
        CheckConstraint("item_kind IN ('rule','der','mtsk','unknown')"),
        CheckConstraint("change_type IN ('new','modified','removed')"),
        CheckConstraint("is_implicit IS NULL OR is_implicit IN (0,1)"),
        CheckConstraint("unsplit_text IS NULL OR change_type = 'modified'"),
        Index("ix_change_page", "revision_id", "sort_order", "id"),
        Index("ix_change_type", "revision_id", "change_type", "sort_order", "id"),
        Index("ix_change_name", "revision_id", "display_name", mysql_length={"display_name": 128}),
        OPTIONS,
    )


class ChangeSide(Base):
    __tablename__ = "change_sides"
    change_id = Column(ID, primary_key=True, autoincrement=False)
    side_code = Column(String(3), primary_key=True)
    rule_name = Column(Text, nullable=False)
    body = Column(DOCUMENT)
    description = Column(DOCUMENT)
    operator_text = Column(Text)
    value_text = Column(DOCUMENT)
    raw_text = Column(DOCUMENT)
    __table_args__ = (
        ForeignKeyConstraint(["change_id"], ["rule_changes.id"], name="fk_side_change"),
        CheckConstraint("side_code IN ('old','new')"),
        OPTIONS,
    )


class ToolWork(Base):
    __tablename__ = "tool_work"
    id = Column(ID, primary_key=True)
    revision_id = Column(ID, nullable=False)
    change_id = Column(ID, nullable=False)
    tool_id = Column(ID, nullable=False)
    second_state = Column(String(16), nullable=False)
    structure_version = Column(ID, nullable=False, server_default=text("1"))
    reviewed = Column(FLAG, nullable=False, server_default=text("0"))
    reviewed_by = Column(ID)
    reviewed_at = Column(INSTANT)
    review_version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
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
        Index("ix_work_change", "revision_id", "change_id"),
        Index("ix_work_review", "revision_id", "tool_id", "reviewed", "change_id"),
        OPTIONS,
    )


class OwnerWork(Base):
    __tablename__ = "owner_work"
    work_id = Column(ID, primary_key=True, autoincrement=False)
    owner_no = Column(FLAG, primary_key=True)
    owner_id = Column(ID)
    owner_label = Column(Text)
    assignment_version = Column(ID, nullable=False, server_default=text("1"))
    status_code = Column(FLAG, nullable=False, server_default=text("0"))
    editor_id = Column(ID)
    status_at = Column(INSTANT)
    status_version = Column(ID, nullable=False, server_default=text("1"))
    qa_checked = Column(FLAG, nullable=False, server_default=text("0"))
    qa_by = Column(ID)
    qa_at = Column(INSTANT)
    qa_version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        ForeignKeyConstraint(["work_id"], ["tool_work.id"], name="fk_owner_work"),
        ForeignKeyConstraint(["owner_id"], ["principals.id"], name="fk_owner_assignee"),
        ForeignKeyConstraint(["editor_id"], ["principals.id"], name="fk_owner_editor"),
        ForeignKeyConstraint(["qa_by"], ["principals.id"], name="fk_owner_qa"),
        CheckConstraint("owner_no IN (1,2)"),
        CheckConstraint("status_code IN (0,1,2,3,4)"),
        CheckConstraint("qa_checked IN (0,1)"),
        CheckConstraint("qa_checked = 1 OR (qa_by IS NULL AND qa_at IS NULL)"),
        Index("ix_owner_queue", "owner_id", "status_code", "work_id"),
        OPTIONS,
    )


class Annotation(Base):
    __tablename__ = "annotations"
    change_id = Column(ID, primary_key=True, autoincrement=False)
    target_key = Column(String(128), primary_key=True)
    annotation_kind = Column(String(8), primary_key=True)
    body = Column(DOCUMENT, nullable=False)
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        ForeignKeyConstraint(["change_id"], ["rule_changes.id"], name="fk_annotation_change"),
        CheckConstraint("annotation_kind IN ('note','comment')"),
        OPTIONS,
    )


class ChangeCategory(Base):
    __tablename__ = "change_categories"
    change_id = Column(ID, primary_key=True, autoincrement=False)
    category_id = Column(ID)
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        ForeignKeyConstraint(["change_id"], ["rule_changes.id"], name="fk_category_change"),
        ForeignKeyConstraint(["category_id"], ["rule_categories.id"], name="fk_category_option"),
        OPTIONS,
    )
