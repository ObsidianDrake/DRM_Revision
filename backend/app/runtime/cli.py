"""One command set for the DRM service, workspace database and offline migrations."""

import argparse
import sqlite3
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from alembic.util.exc import CommandError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from yaml import YAMLError

from app.core.config import Database, load
from app.core.errors import StartupError
from app.core.logging import setup_logging
from app.database.connection import connect, create_database
from app.database.schema import CandidateError, exclusive, upgrade, validate
from app.legacy import cli as legacy

from .server import serve


def parser():
    cli = argparse.ArgumentParser(prog="DRM_Revision")
    commands = cli.add_subparsers(dest="action", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, default=Path("config.yml"))
    for action, description in (
        ("serve", "啟動 DRM 改版工作區"),
        ("init-db", "建立資料庫並套用遷移"),
        ("migrate", "套用資料庫遷移"),
        ("check-db", "核對資料庫結構"),
    ):
        command = commands.add_parser(action, parents=[common], help=description)
        command.add_argument("--target-db", help="覆寫本次操作的 database.name")
    legacy.add_commands(commands, common)
    return cli


def execute(args, config):
    db = config.database
    migration = args.action in ("legacy-import", "legacy-verify")
    if migration and args.target_db.casefold() == db.name.casefold():
        raise CandidateError("Legacy 試跑請用 --target-db 指定與工作區不同的獨立候選庫。")
    if args.target_db is not None:
        db = Database.model_validate({**db.model_dump(), "name": args.target_db})
    engine = connect(db)
    try:
        if args.action == "serve":
            setup_logging(config)
            return serve(config, engine)
        if migration:
            return legacy.process(args, config, engine)
        if args.action == "check-db":
            with exclusive(engine) as conn:
                validate(conn)
        else:
            if args.action == "init-db":
                create_database(engine)
            upgrade(engine)
        print(f"已驗證資料庫 {db.name}")
    finally:
        engine.dispose()


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    try:
        if args.action == "legacy-sample":
            return legacy.sample(args)
        if args.action == "legacy-check":
            return legacy.process(args)
        try:
            config = load(args.config)
        except (OSError, YAMLError):
            cli.error("設定檔無法讀取或內容不正確")
        execute(args, config)
    except ValidationError as exc:
        messages = [
            ".".join(str(key) for key in err["loc"]) + " " + err["msg"]
            for err in exc.errors(include_input=False)
        ]
        cli.error("設定檔或參數錯誤 " + "、".join(messages))
    except (CandidateError, StartupError) as exc:
        cli.error(str(exc))
    except (
        ValueError,
        ZoneInfoNotFoundError,
        CommandError,
        SQLAlchemyError,
        sqlite3.Error,
        OSError,
    ) as exc:
        cli.error(f"操作失敗（{type(exc).__name__}），請檢查資料庫、檔案及參數。")
