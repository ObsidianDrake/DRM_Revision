from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    text,
)

from .base import DOCUMENT, FLAG, ID, INSTANT, OPTIONS, Base


class Node(Base):
    __tablename__ = "nodes"
    id = Column(ID, primary_key=True)
    code = Column(String(128), nullable=False)
    sort_order = Column(Integer, nullable=False)
    enabled = Column(FLAG, nullable=False, server_default=text("1"))
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("code", name="uq_node_code"),
        CheckConstraint("enabled IN (0,1)"),
        OPTIONS,
    )


class NodeAlias(Base):
    __tablename__ = "node_aliases"
    alias_code = Column(String(128), primary_key=True)
    node_id = Column(ID, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_node_alias_node"),
        OPTIONS,
    )


class Tool(Base):
    __tablename__ = "tools"
    id = Column(ID, primary_key=True)
    code = Column(String(64), nullable=False)
    display_name = Column(String(128), nullable=False)
    enabled = Column(FLAG, nullable=False, server_default=text("1"))
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("code", name="uq_tool_code"),
        CheckConstraint("enabled IN (0,1)"),
        OPTIONS,
    )


class WorkflowPolicy(Base):
    __tablename__ = "workflow_policies"
    id = Column(ID, primary_key=True)
    policy_code = Column(String(64), nullable=False)
    policy_version = Column(Integer, nullable=False)
    format_version = Column(Integer, nullable=False)
    definition = Column(DOCUMENT, nullable=False)
    created_at = Column(INSTANT, nullable=False)
    __table_args__ = (
        UniqueConstraint("policy_code", "policy_version", name="uq_policy_revision"),
        OPTIONS,
    )


class NodeTool(Base):
    __tablename__ = "node_tools"
    node_id = Column(ID, primary_key=True, autoincrement=False)
    tool_id = Column(ID, primary_key=True, autoincrement=False)
    policy_id = Column(ID, nullable=False)
    allow_second = Column(FLAG, nullable=False)
    sort_order = Column(Integer, nullable=False)
    enabled = Column(FLAG, nullable=False, server_default=text("1"))
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_nt_node"),
        ForeignKeyConstraint(["tool_id"], ["tools.id"], name="fk_nt_tool"),
        ForeignKeyConstraint(["policy_id"], ["workflow_policies.id"], name="fk_nt_policy"),
        CheckConstraint("allow_second IN (0,1)"),
        CheckConstraint("enabled IN (0,1)"),
        OPTIONS,
    )


class RuleCategory(Base):
    __tablename__ = "rule_categories"
    id = Column(ID, primary_key=True)
    name = Column(String(128), nullable=False)
    sort_order = Column(Integer, nullable=False)
    enabled = Column(FLAG, nullable=False, server_default=text("1"))
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("name", name="uq_category_name"),
        CheckConstraint("enabled IN (0,1)"),
        OPTIONS,
    )
