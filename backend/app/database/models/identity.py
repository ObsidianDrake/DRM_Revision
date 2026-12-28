from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)

from .base import FLAG, ID, OPTIONS, Base


class Principal(Base):
    __tablename__ = "principals"
    id = Column(ID, primary_key=True)
    actor_kind = Column(String(16), nullable=False)
    provider = Column(String(32), nullable=False)
    subject_key = Column(String(128), nullable=False)
    display_name = Column(Text, nullable=False)
    enabled = Column(FLAG, nullable=False, server_default=text("1"))
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("provider", "subject_key", name="uq_principal_subject"),
        CheckConstraint("actor_kind IN ('human','service')"),
        CheckConstraint("enabled IN (0,1)"),
        OPTIONS,
    )


class PrincipalAlias(Base):
    __tablename__ = "principal_aliases"
    id = Column(ID, primary_key=True)
    principal_id = Column(ID, nullable=False)
    source_scope = Column(String(32), nullable=False)
    alias_text = Column(String(128), nullable=False)
    __table_args__ = (
        UniqueConstraint("source_scope", "alias_text", "principal_id", name="uq_alias_candidate"),
        ForeignKeyConstraint(["principal_id"], ["principals.id"], name="fk_alias_principal"),
        OPTIONS,
    )


class Team(Base):
    __tablename__ = "teams"
    id = Column(ID, primary_key=True)
    code = Column(String(128), nullable=False)
    version = Column(ID, nullable=False, server_default=text("1"))
    __table_args__ = (
        UniqueConstraint("code", name="uq_team_code"),
        OPTIONS,
    )


class TeamMember(Base):
    __tablename__ = "team_members"
    team_id = Column(ID, primary_key=True, autoincrement=False)
    principal_id = Column(ID, primary_key=True, autoincrement=False)
    __table_args__ = (
        ForeignKeyConstraint(["team_id"], ["teams.id"], name="fk_member_team"),
        ForeignKeyConstraint(["principal_id"], ["principals.id"], name="fk_member_actor"),
        Index("ix_member_teams", "principal_id", "team_id"),
        OPTIONS,
    )


class TeamScope(Base):
    __tablename__ = "team_scopes"
    team_id = Column(ID, primary_key=True, autoincrement=False)
    node_id = Column(ID, primary_key=True, autoincrement=False)
    tool_id = Column(ID, primary_key=True, autoincrement=False)
    capability = Column(String(32), primary_key=True)
    __table_args__ = (
        ForeignKeyConstraint(["team_id"], ["teams.id"], name="fk_scope_team"),
        ForeignKeyConstraint(["node_id"], ["nodes.id"], name="fk_scope_node"),
        ForeignKeyConstraint(["tool_id"], ["tools.id"], name="fk_scope_tool"),
        OPTIONS,
    )
