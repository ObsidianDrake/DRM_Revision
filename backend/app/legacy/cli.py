"""Command-line options for the company's offline Legacy snapshot."""

import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from sqlalchemy.exc import SQLAlchemyError

from app.database.schema import CandidateError

from .inspection import inspect_copy
from .migrate import run_migration
from .sample import create_sample
from .source import encode


def add_commands(commands, common):
    sample = commands.add_parser("legacy-sample", help="建立合成 Legacy 複本")
    sample.add_argument("--source", type=Path, required=True)
    sample.add_argument("--extra-rules", type=int, default=0, help="合成資料額外 Rule 數")
    for action, help_text in (
        ("legacy-check", "離線檢查 SQLite 複本，無須連線 MariaDB"),
        ("legacy-import", "試跑 Legacy 遷移與對帳"),
        ("legacy-verify", "唯讀核對已完成的 Legacy 遷移"),
    ):
        local = action == "legacy-check"
        command = commands.add_parser(action, parents=[] if local else [common], help=help_text)
        if not local:
            command.add_argument("--target-db", required=True, help="與工作區不同的候選庫")
            command.add_argument("--source-zone", help="舊資料時間所屬 IANA 時區")
        command.add_argument("--source", type=Path, required=True, help="離線 Legacy SQLite 複本")
        command.add_argument("--reports-dir", type=Path, help="舊報告檔的唯讀複本目錄")
        command.add_argument("--report-dir", type=Path, help="對帳結果輸出目錄")


def sample(args):
    create_sample(args.source, args.extra_rules)
    print(f"已建立合成資料 {args.source}")


def _report(directory, action, report):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    prefix = "legacy" if action == "legacy-import" else action
    path = directory / datetime.utcnow().strftime(f"{prefix}-%Y%m%d-%H%M%S-%f.json")
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "w", encoding="utf-8"
    ) as f:
        json.dump(report, f, default=encode, ensure_ascii=False, indent=2)
    print(f"檢查報告 {path}")


def process(args, config=None, engine=None):
    directory = (
        args.report_dir or (config.storage_dir if config else Path("storage")) / "migration-reports"
    )
    try:
        if args.action == "legacy-check":
            result = inspect_copy(args.source, args.reports_dir)
        else:
            result = run_migration(
                engine,
                args.source,
                source_zone=args.source_zone,
                reports_dir=args.reports_dir,
                config=config,
                require_accepted=args.action == "legacy-verify",
            )
    except CandidateError as exc:
        _report(directory, args.action, dict(status="blocked", error=str(exc)))
        raise
    except (ValueError, OSError, sqlite3.Error, SQLAlchemyError, ZoneInfoNotFoundError) as exc:
        _report(directory, args.action, dict(status="blocked", error=type(exc).__name__))
        raise
    _report(directory, args.action, result)
    if args.action == "legacy-check":
        if result["status"] == "blocked":
            raise CandidateError("來源結構與交接版本不符，請先核對報告中的 schema。")
        status = "有差異待人工核對" if result["status"] == "review" else "未發現差異"
        revisions = result["revisions"]
        print(
            f"唯讀檢查{status}。Revision {result['rows']['revision']}，Rule {result['rows']['rule']}，"
            f"缺少上層 {sum(result['missing_parents'].values())}，"
            f"總數不符 {len(revisions['total_mismatch'])}，已處理數不符 {len(revisions['finish_mismatch'])}。"
        )
    else:
        mode = "唯讀對帳完成" if result["verify_only"] else "遷移對帳完成"
        print(
            f"{mode}。舊資料列新增 {result['added']}，略過 {result['skipped']}，"
            f"隔離 {len(result['isolated'])}，核對附件 {result['attachments_verified']}。"
        )
