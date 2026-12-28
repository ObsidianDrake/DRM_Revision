"""Manage the DRM workspace schema and serialize migration runs."""

from contextlib import contextmanager

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from app.core.paths import MIGRATIONS
from app.database.models import Base

VERSION_TABLE = "revision_schema_version"


class CandidateError(Exception):
    """A safe operator-facing message, without connection or source data."""


def configuration(conn):
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    cfg.attributes["connection"] = conn
    return cfg


@contextmanager
def exclusive(engine):
    """Serialize schema changes and migrations, including across process boundaries."""
    with engine.connect() as conn:
        if conn.dialect.name == "sqlite":
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            conn.commit()
            yield conn
            return
        name = "drm-revision:" + conn.engine.url.database
        if conn.scalar(text("SELECT GET_LOCK(:name, 0)"), {"name": name}) != 1:
            raise CandidateError("目標庫正在建表或遷移。")
        conn.commit()
        try:
            yield conn
        finally:
            conn.rollback()
            if not conn.invalidated:
                conn.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": name})


def validate(conn):
    cfg = configuration(conn)
    tables = set(inspect(conn).get_table_names())
    if VERSION_TABLE not in tables:
        raise CandidateError(
            "資料表與工作區結構不符。請確認 database.name，首次使用請在空庫執行 init-db。"
        )
    if (
        conn.scalar(text("SELECT version_num FROM revision_schema_version"))
        != ScriptDirectory.from_config(cfg).get_current_head()
    ):
        raise CandidateError("請先執行 migrate 更新資料庫結構。")
    if tables != set(Base.metadata.tables) | {VERSION_TABLE}:
        raise CandidateError("資料表與工作區結構不符，請確認 database.name。")
    command.check(cfg)


def upgrade(engine):
    with exclusive(engine) as conn:
        tables = set(inspect(conn).get_table_names())
        if tables and (VERSION_TABLE not in tables or "alembic_version" in tables):
            raise CandidateError(
                "此資料庫含有其他結構，已拒絕寫入。請確認 database.name 或使用空庫。"
            )
        if VERSION_TABLE in tables and not conn.scalar(
            text("SELECT version_num FROM revision_schema_version")
        ):
            raise CandidateError("工作區結構尚未建立完成，請先檢查或改用新空庫。")
        conn.commit()
        command.upgrade(configuration(conn), "head")
        conn.commit()
        validate(conn)
