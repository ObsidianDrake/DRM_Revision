from sqlalchemy import URL, create_engine

from app.core.config import Database


def connect(db: Database):
    url = URL.create(
        "mysql+pymysql",
        db.username,
        db.password.get_secret_value(),
        db.host,
        db.port,
        db.name,
        query={"charset": "utf8mb4"},
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=db.pool_size,
        max_overflow=db.max_overflow,
        pool_timeout=db.pool_timeout,
        pool_recycle=db.pool_recycle,
        hide_parameters=True,
        connect_args={"connect_timeout": 5, "read_timeout": 30, "write_timeout": 30},
    )


def create_database(engine):
    # Database.name is validated before it is used as a SQL identifier.
    server = create_engine(engine.url._replace(database=None), connect_args={"connect_timeout": 5})
    try:
        with server.begin() as conn:
            conn.exec_driver_sql(
                f"CREATE DATABASE IF NOT EXISTS `{engine.url.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_bin"
            )
    finally:
        server.dispose()
