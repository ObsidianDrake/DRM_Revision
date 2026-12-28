"""Read an offline copy and fingerprint the exact input, including selected attachments."""

import base64
import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from app.database.schema import CandidateError

from .structure import inspect_schema


def encode(value):
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode("ascii")}
    raise TypeError("Unexpected source type")


def dump(value):
    return json.dumps(
        value,
        default=encode,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def digest(value):
    return hashlib.sha256(dump(value).encode()).digest()


def checksum(path: Path):
    value = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            value.update(data)
    return value.digest()


def static_digest(path: Path):
    path = path.resolve(strict=True)
    if not path.is_file() or path.stat().st_size == 0:
        raise CandidateError("請指定完整的 SQLite 複本。")
    if any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal")):
        raise CandidateError("請使用已完成備份的離線 SQLite 複本，不能帶有未合併的日誌。")
    return checksum(path)


@contextmanager
def offline_copy(path: Path):
    path = path.resolve(strict=True)
    fingerprint = static_digest(path)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise CandidateError("Legacy 複本完整性檢查未通過。")
        yield db, fingerprint, inspect_schema(db)


@contextmanager
def snapshot(path: Path):
    with offline_copy(path) as (db, fingerprint, schema):
        if not schema["compatible"]:
            raise CandidateError(
                "Legacy 表、欄位、型別或主鍵有差異，請先執行 legacy-check 核對結構。"
            )
        yield db, fingerprint


def attachments(db, directory, size_limit):
    if directory is None:
        return {}
    if not directory.is_dir():
        raise CandidateError("附件目錄不存在。")
    result = {}
    for name, n in db.execute("SELECT report, COUNT(*) FROM revision GROUP BY report"):
        if (
            not isinstance(name, str)
            or not name
            or Path(name).name != name
            or "\\" in name
            or "\x00" in name
        ):
            continue
        path = directory / name
        if n != 1:
            result[name] = {"issue": "ambiguous_file"}
        elif path.is_symlink() or not path.is_file():
            result[name] = {"issue": "missing_file"}
        elif size_limit and path.stat().st_size > size_limit:
            raise CandidateError("附件超過大小上限，請確認外部設定與來源。")
        else:
            result[name] = {"sha256": checksum(path).hex(), "size": path.stat().st_size}
    return result
