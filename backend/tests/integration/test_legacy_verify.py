import pytest
from app.core.config import load
from app.database import models as m
from app.database.schema import CandidateError
from app.legacy.inspection import inspect_copy
from app.legacy.migrate import run_migration
from app.legacy.reconcile import reconcile
from app.legacy.sample import create_sample
from app.legacy.source import attachments, snapshot
from sqlalchemy import event, select, update

from ..resources import ROOT


def test_verify_is_read_only_even_for_incomplete_or_missing_runs(engine, tmp_path):
    config = load(ROOT / "config.example.yml")
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    inventory = inspect_copy(path)

    def refuse_writes(conn, cursor, statement, *args):
        verb = statement.strip().split()[0].upper()
        assert verb not in {"INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "REPLACE", "ALTER"}

    def check():
        event.listen(engine, "before_cursor_execute", refuse_writes)
        try:
            return run_migration(engine, path, config=config, require_accepted=True)
        finally:
            event.remove(engine, "before_cursor_execute", refuse_writes)

    with pytest.raises(CandidateError, match="尚無完成"):
        check()
    first = run_migration(engine, path, config=config)
    result = check()
    assert result["verify_only"] and result["added"] == 0
    assert result["snapshot_digest"] == first["snapshot_digest"] == inventory["snapshot_digest"]
    for name, count in inventory["rows"].items():
        stats = result["counts"][name]
        assert count == stats["mapped"] + stats["isolated"] + stats["excluded"]
    assert result["revisions"] == first["revisions"]
    assert result["revisions"][0]["target_id"] is not None
    with engine.begin() as conn:
        conn.execute(update(m.MigrationRun).values(run_state="failed"))
    with pytest.raises(CandidateError, match="尚無完成"):
        check()
    with engine.connect() as conn:
        assert conn.scalar(select(m.MigrationRun.run_state)) == "failed"


def test_detect_modified_target_and_source(engine, tmp_path):
    config = load(ROOT / "config.example.yml")
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    run_migration(engine, path, config=config)
    with pytest.raises(CandidateError, match="遷移規則"):
        run_migration(engine, path, config=config, require_accepted=True, source_zone="UTC")
    with engine.begin() as conn:
        conn.execute(update(m.ChangeSide).values(body="changed"))
    with pytest.raises(CandidateError, match="目標內容"):
        run_migration(engine, path, config=config, require_accepted=True)


def test_reconcile_checks_actual_parent_side_and_attachment(engine, tmp_path):
    config = load(ROOT / "config.example.yml")
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    (tmp_path / "V2_vs_V3.CPreport").write_bytes(b"first")
    (tmp_path / "V0_vs_V1.CPreport").write_bytes(b"second")
    result = run_migration(engine, path, config=config, reports_dir=tmp_path)
    with snapshot(path) as (source, _), engine.connect() as conn:
        files = attachments(source, tmp_path, None)
        for stmt, message in (
            (update(m.ChangeSide).values(body="other"), "Rule 對帳失敗"),
            (update(m.Project).where(m.Project.id == 3).values(node_id=1), "所屬層級"),
            (
                update(m.RevisionFile).where(m.RevisionFile.revision_id == 2).values(revision_id=1),
                "附件內容",
            ),
        ):
            conn.execute(stmt)
            with pytest.raises(CandidateError, match=message):
                reconcile(conn, source, result["run_id"], files, {})
            conn.rollback()
