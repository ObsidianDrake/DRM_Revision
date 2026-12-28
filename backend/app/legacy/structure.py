"""Compare the offline schema with the shipped handoff definition, never running source SQL."""

import sqlite3
from contextlib import closing
from pathlib import Path

TABLES = ("node", "project", "revision", "rule")
BASELINE = Path(__file__).with_name("baseline.sql")


def _objects(db, kind):
    return {
        name: sql
        for name, sql in db.execute(
            "SELECT name, sql FROM sqlite_master WHERE type=? AND name NOT GLOB 'sqlite_*'",
            (kind,),
        )
    }


def _difference(expected, found):
    return {
        "missing": sorted(expected.keys() - found.keys()),
        "extra": sorted(found.keys() - expected.keys()),
        "changed": sorted(k for k in expected.keys() & found.keys() if expected[k] != found[k]),
    }


def _columns(db, table):
    # table_xinfo also exposes hidden/generated columns on recent SQLite releases.
    rows = db.execute(f"PRAGMA table_xinfo({table})").fetchall()
    if not rows:
        rows = db.execute(f"PRAGMA table_info({table})").fetchall()
    return {r[1]: (r[2].upper(), r[5], r[6] if len(r) > 6 else 0) for r in rows}


def inspect_schema(db):
    with closing(sqlite3.connect(":memory:")) as spec:
        spec.executescript(BASELINE.read_text(encoding="utf-8"))
        found = _objects(db, "table")
        tables = _difference(_objects(spec, "table"), found)
        columns = {}
        for table in TABLES:
            if table in found:
                diff = _difference(_columns(spec, table), _columns(db, table))
                if any(diff.values()):
                    columns[table] = diff
        # The frozen synthetic export intentionally lacks live triggers, defaults
        # and some indexes. Flag definition differences separately from data layout.
        report = {
            "tables": tables,
            "columns": columns,
            "indexes": _difference(_objects(spec, "index"), _objects(db, "index")),
            "triggers": _difference(_objects(spec, "trigger"), _objects(db, "trigger")),
            "views": sorted(_objects(db, "view")),
            "compatible": not (tables["extra"] or tables["missing"] or columns),
        }
        report["matches_reference"] = not (
            columns
            or report["views"]
            or any(any(report[k].values()) for k in ("tables", "indexes", "triggers"))
        )
        return report
