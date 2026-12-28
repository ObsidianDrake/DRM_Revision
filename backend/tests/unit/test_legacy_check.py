import json
import sqlite3
from contextlib import closing
from stat import S_IMODE

import pytest
from app.database.schema import CandidateError
from app.legacy.inspection import inspect_copy
from app.legacy.sample import create_sample
from app.legacy.source import checksum, snapshot
from app.legacy.structure import BASELINE
from app.runtime import cli


def test_offline_check_needs_no_config_or_database(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "connect", lambda _: pytest.fail("Unexpected connection"))
    path = tmp_path / "source copy.sqlite"
    create_sample(path)
    files = tmp_path / "files"
    files.mkdir()
    (files / "V2_vs_V3.CPreport").write_bytes(b"private attachment")
    before = checksum(path)
    cli.main(["legacy-check", "--source", str(path), "--reports-dir", str(files)])
    (output,) = (tmp_path / "storage/migration-reports").glob("legacy-check-*.json")
    assert S_IMODE(output.stat().st_mode) == 0o600
    text = output.read_text()
    for value in ("sample-a", "Rule A", "Length", "V2_vs_V3.CPreport", "private attachment"):
        assert value not in text
    report = json.loads(text)
    assert report["snapshot_digest"] == before.hex() == checksum(path).hex()
    assert report["status"] == "review"
    assert report["schema"]["compatible"] is True
    assert len(report["schema"]["triggers"]["missing"]) == 7
    assert report["rows"] == {"node": 4, "project": 4, "revision": 6, "rule": 9}
    assert report["missing_parents"] == {"project": 0, "revision": 0, "rule": 1}
    assert report["duplicate_name_groups"] == 1
    assert report["revisions"]["empty"] == {"Done": 1, "Activate": 1}
    assert report["revisions"]["total_mismatch"] == [6]
    assert report["revisions"]["finish_mismatch"] == []
    assert report["project_progress_mismatch"] == [1, 4]
    assert report["distributions"]["review_flags"] == {
        "unsigned_reviewer": 1,
        "second_qa_without_status": 1,
        "second_evidence": 5,
        "unsplit_modified": 1,
    }
    assert report["attachments"]["matched"] == 1
    assert len(report["attachments"]["issues"]) == 5
    assert {i["reason"] for i in report["attachments"]["issues"]} == {
        "ambiguous_file",
        "missing_file",
    }


def test_reference_and_changed_trigger(tmp_path):
    path = tmp_path / "reference.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(BASELINE.read_text())
    assert inspect_copy(path)["status"] == "ok"
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        DROP TRIGGER update_rule_time;
        CREATE TRIGGER update_rule_time AFTER UPDATE ON rule BEGIN SELECT 1; END;
        CREATE INDEX custom_index ON rule (revision, done);
        CREATE VIEW listing AS SELECT id FROM rule;
        """)
    report = inspect_copy(path)
    assert report["status"] == "review"
    assert report["schema"]["triggers"]["changed"] == ["update_rule_time"]
    assert report["schema"]["indexes"]["extra"] == ["custom_index"]
    assert report["schema"]["views"] == ["listing"]


def test_schema_drift_has_actionable_diagnostics_and_blocks_import(tmp_path):
    path = tmp_path / "copy.sqlite"
    create_sample(path)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        DROP TABLE node;
        CREATE TABLE node(id TEXT, name TEXT);
        ALTER TABLE rule ADD COLUMN changed TEXT;
        CREATE TABLE leftover(id INTEGER);
        """)
    with pytest.raises(SystemExit) as failure:
        cli.main(["legacy-check", "--source", str(path), "--report-dir", str(tmp_path)])
    assert failure.value.code == 2
    (output,) = tmp_path.glob("legacy-check-*.json")
    report = json.loads(output.read_text())
    assert report["status"] == "blocked" and "rows" not in report
    schema = report["schema"]
    assert schema["tables"]["extra"] == ["leftover"]
    assert schema["columns"]["node"]["changed"] == ["id"]
    assert schema["columns"]["rule"]["extra"] == ["changed"]
    with pytest.raises(CandidateError), snapshot(path):
        pytest.fail("The importer must also reject incompatible layouts")


@pytest.mark.parametrize("extension", ["-wal", "-journal", "invalid"])
def test_unusable_copy_leaves_a_sanitized_failure_report(tmp_path, extension):
    path = tmp_path / "copy.sqlite"
    if extension == "invalid":
        path.write_bytes(b"not a database")
    else:
        create_sample(path)
        (tmp_path / (path.name + extension)).touch()
    before = checksum(path)
    with pytest.raises(SystemExit) as failure:
        cli.main(["legacy-check", "--source", str(path), "--report-dir", str(tmp_path)])
    assert failure.value.code == 2
    assert checksum(path) == before
    (output,) = tmp_path.glob("legacy-check-*.json")
    assert json.loads(output.read_text())["status"] == "blocked"


def test_bad_codes_and_orphaned_hierarchy(tmp_path):
    path = tmp_path / "copy.sqlite"
    create_sample(path)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        UPDATE project SET node=NULL WHERE id=3;
        UPDATE revision SET project=999 WHERE id=1;
        UPDATE rule SET done=7, qa=7 WHERE id=6;
        UPDATE revision SET finish_rules=0 WHERE id=1;
        """)
    report = inspect_copy(path)
    assert report["missing_parents"] == {"project": 1, "revision": 1, "rule": 1}
    assert report["distributions"]["invalid_rules"] == {"invalid_done": 1}
    assert report["distributions"]["done"]["invalid"] == 1
    assert report["distributions"]["qa"]["invalid"] == 1
    assert report["revisions"]["finish_mismatch"] == [1, 2]
