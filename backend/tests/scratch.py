"""Shared, disposable database for isolated API and browser tests."""

from contextlib import contextmanager
from pathlib import Path
from typing import Optional
from uuid import uuid4

from app.core.config import load
from app.database.connection import connect
from app.database.schema import upgrade
from sqlalchemy import create_engine, event


@contextmanager
def scratch_database(tmp_path: Path, local: Optional[str]):
    if local:
        config = load(Path(local)).database
        name = "drm_scratch_" + uuid4().hex
        config.name = name
        engine = connect(config)
        server = create_engine(engine.url._replace(database=None))
        with server.begin() as conn:
            conn.exec_driver_sql(
                f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_bin"
            )
    else:
        engine = create_engine(f"sqlite:///{tmp_path}/candidate.sqlite")

        @event.listens_for(engine, "connect")
        def foreign_keys(connection, record):
            connection.execute("PRAGMA foreign_keys=ON")

    try:
        upgrade(engine)
        yield engine
    finally:
        engine.dispose()
        if local:
            with server.begin() as conn:
                conn.exec_driver_sql(f"DROP DATABASE `{name}`")
            server.dispose()
