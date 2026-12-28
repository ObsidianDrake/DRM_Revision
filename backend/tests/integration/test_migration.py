import json
import sqlite3
from datetime import datetime

import pytest
from app.core.config import load
from app.database import models as m
from app.database.schema import CandidateError, upgrade
from app.legacy.migrate import run_migration as migrate_snapshot
from app.legacy.sample import create_sample
from app.legacy.source import checksum
from app.legacy.transform import split_modified
from sqlalchemy import create_engine, event, func, inspect, select, update
from sqlalchemy.exc import IntegrityError, OperationalError

from ..resources import ROOT


def run_migration(engine, path, **kwargs):
    return migrate_snapshot(engine, path, config=load(ROOT / "config.example.yml"), **kwargs)


def test_protect_unrelated_database():
    engine = create_engine("sqlite://")
    with engine.begin() as c:
        c.exec_driver_sql("CREATE TABLE projects (old_id integer)")
    with pytest.raises(CandidateError):
        upgrade(engine)
    assert inspect(engine).get_table_names() == ["projects"]


def test_constraints(engine):
    upgrade(engine)
    with engine.begin() as c:
        c.execute(m.Node.__table__.insert(), dict(code="Delta", sort_order=1))
        c.execute(m.Project.__table__.insert(), dict(node_id=1, name="A"))
    with pytest.raises(IntegrityError), engine.begin() as c:
        c.execute(m.Project.__table__.insert(), dict(node_id=1, name="A"))
    with pytest.raises(IntegrityError), engine.begin() as c:
        c.execute(m.ProjectHead.__table__.insert(), dict(project_id=1, revision_id=404))
    with pytest.raises((IntegrityError, OperationalError)) as exc, engine.begin() as c:
        c.execute(m.Project.__table__.insert(), dict(node_id=1, name=" "))
    if isinstance(exc.value, OperationalError):
        assert exc.value.orig.args[0] == 4025


def test_legacy(engine, tmp_path):
    path = tmp_path / "sample.sqlite"
    create_sample(path)
    old = checksum(path)
    files = tmp_path / "files"
    files.mkdir()
    (files / "V2_vs_V3.CPreport").write_bytes(b"attachment" * 550000)
    with engine.begin() as c:
        c.execute(
            m.Principal.__table__.insert(),
            dict(actor_kind="human", subject_key="test", provider="test", display_name="Test"),
        )
        c.execute(
            m.PrincipalAlias.__table__.insert(),
            dict(source_scope="legacy", principal_id=1, alias_text="sample-a"),
        )
    report = run_migration(engine, path, source_zone="Asia/Taipei", reports_dir=files)
    assert report["counts"]["rule"] == dict(source=9, excluded=0, isolated=1, mapped=8)
    assert report["attachments_verified"] == 1
    assert report["target_counts"]["revision_file_chunks"] > 0
    assert report["duplicate_name_groups"] == 1
    assert report["issues"]["unsigned_reviewer"] == 1
    assert report["issues"]["unsplit_modified"] == 1
    assert report["issues"]["total_mismatch"] == 1
    assert report["target_counts"]["tool_work"] == 8
    assert report["target_counts"]["owner_work"] == 13
    with engine.connect() as c:
        assert c.scalar(select(m.Revision.imported_at).where(m.Revision.id == 1)) == datetime(
            2026, 12, 1, 2
        )
        assert (
            c.scalar(
                select(m.OwnerWork.owner_id).where(
                    m.OwnerWork.work_id == 1, m.OwnerWork.owner_no == 1
                )
            )
            == 1
        )
        assert (
            c.scalar(
                select(m.OwnerWork.qa_checked).where(
                    m.OwnerWork.work_id == 2, m.OwnerWork.owner_no == 2
                )
            )
            == 1
        )
        assert c.scalar(select(m.ToolWork.reviewed_by).where(m.ToolWork.id == 2)) is None
        assert (
            c.scalar(
                select(m.ChangeSide.body).where(
                    m.ChangeSide.change_id == 2, m.ChangeSide.side_code == "old"
                )
            )
            == "Length < 5.9"
        )
        assert (
            c.scalar(select(m.Annotation.body).where(m.Annotation.change_id == 1))
            == "中文\nsecond line"
        )
        assert c.scalar(select(m.Annotation.body).where(m.Annotation.change_id == 5)) == ""
        assert (
            c.scalar(
                select(func.count())
                .select_from(m.Revision)
                .where(m.Revision.content_state == "empty")
            )
            == 2
        )
        assert (
            json.loads(c.scalar(select(m.LegacyRow.raw_record).where(m.LegacyRow.change_id == 2)))[
                "reviewer"
            ]
            == "not-signed"
        )
    assert checksum(path) == old
    assert run_migration(engine, path, source_zone="Asia/Taipei", reports_dir=files)["added"] == 0
    with pytest.raises(CandidateError):
        run_migration(engine, path)
    with engine.begin() as c:
        c.execute(update(m.OwnerWork).values(status_code=3))
    with pytest.raises(CandidateError):
        run_migration(engine, path, source_zone="Asia/Taipei", reports_dir=files)


def test_broken_relations_and_status(engine, tmp_path):
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    with sqlite3.connect(path) as source:
        source.execute("UPDATE project SET node=NULL WHERE id=3")
        source.execute("UPDATE rule SET done=7 WHERE id=2")
    report = run_migration(engine, path)
    assert report["counts"]["project"]["isolated"] == 1
    assert report["counts"]["revision"]["isolated"] == 1
    assert report["counts"]["rule"]["isolated"] == 3
    assert report["issues"]["invalid_done"] == 1


def test_no_automatic_claim_and_uncertain_dates(engine, tmp_path):
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    with sqlite3.connect(path) as source:
        source.execute("UPDATE revision SET create_date='2026-12-01T02:00:00+00:00' WHERE id=1")
        source.execute("UPDATE revision SET create_date='unknown' WHERE id=2")
    with engine.begin() as c:
        for n in (1, 2):
            actor = c.execute(
                m.Principal.__table__.insert(),
                dict(actor_kind="human", subject_key=str(n), provider="test", display_name="Test"),
            ).inserted_primary_key[0]
            c.execute(
                m.PrincipalAlias.__table__.insert(),
                dict(source_scope="legacy", principal_id=actor, alias_text="sample-a"),
            )
    report = run_migration(engine, path)
    assert report["issues"]["ambiguous_owner"] == 1
    assert report["issues"]["auto_editor"] == 1
    assert report["issues"]["unknown_timezone"] > 0
    assert report["issues"]["invalid_timestamp"] == 1
    assert report["target_counts"]["revision_tools"] == 6
    with engine.connect() as c:
        assert c.scalar(select(func.count(m.OwnerWork.owner_id))) == 0
        assert c.scalar(select(func.count(m.OwnerWork.editor_id))) == 0
        assert c.scalar(select(func.count(m.Revision.imported_at))) == 1
        assert c.scalar(select(m.Revision.imported_at).where(m.Revision.id == 1)) == datetime(
            2026, 12, 1, 2
        )
        assert c.scalar(select(m.Revision.imported_at).where(m.Revision.id == 2)) is None


@pytest.mark.parametrize("failure", ["change_sides", "revision_files", "audit_events"])
def test_resume_revision(engine, tmp_path, failure):
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    (tmp_path / "V2_vs_V3.CPreport").write_bytes(b"sample file")

    def fail(conn, cursor, statement, parameters, context, many):
        if not statement.startswith("INSERT INTO " + failure):
            return
        if (
            failure == "revision_files"
            or (failure == "change_sides" and "0.04" in str(parameters))
            or (failure == "audit_events" and "revision/2" in str(parameters))
        ):
            raise RuntimeError("injected")

    event.listen(engine, "before_cursor_execute", fail)
    with pytest.raises(RuntimeError, match="injected"):
        run_migration(engine, path, reports_dir=tmp_path)
    event.remove(engine, "before_cursor_execute", fail)
    with engine.connect() as c:
        assert c.scalar(select(m.MigrationRun.run_state)) == "failed"
        for model in (m.Revision, m.ToolWork, m.RuleChange):
            assert c.scalar(select(func.count()).select_from(model)) == 1
        assert c.scalar(select(func.count()).select_from(m.RevisionFile)) == 0
    report = run_migration(engine, path, reports_dir=tmp_path)
    assert report["skipped"] == 10
    assert report["attachments_verified"] == 1
    assert run_migration(engine, path, reports_dir=tmp_path)["added"] == 0


def test_refuse_changed_schema(engine, tmp_path):
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    with sqlite3.connect(path) as source:
        source.execute("ALTER TABLE rule ADD COLUMN unknown TEXT")
    with pytest.raises(CandidateError):
        run_migration(engine, path)


def test_do_not_guess_sides():
    assert split_modified("[Old] A < B <br>[New] A > B") == ("A < B", "A > B")
    assert split_modified("[Old] a<br>[New] <span>broken") is None
    assert split_modified("[Old] a<br>[New] c<br>[New] d") is None


def test_legacy_tool_and_alias_mapping_are_external(engine, tmp_path):
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    config = load(ROOT / "config.example.yml")
    config.legacy_tool_code = config.eda_tools[-1].code
    config.legacy_node_aliases = {"Alpha": "Converted"}
    migrate_snapshot(engine, path, config=config)
    with engine.connect() as conn:
        assert conn.scalars(select(m.RevisionTool.tool_label).distinct()).all() == [
            config.eda_tools[-1].name
        ]
        assert conn.scalar(select(m.Node.code).join(m.NodeAlias)) == "Converted"
        assert conn.scalar(select(m.NodeAlias.alias_code)) == "Alpha"
        assert (
            conn.scalar(select(m.RevisionTool.allow_second).where(m.RevisionTool.revision_id == 1))
            == 1
        )
        assert (
            conn.scalar(select(m.RevisionTool.allow_second).where(m.RevisionTool.revision_id == 3))
            == 0
        )
    config.legacy_node_aliases = {}
    with pytest.raises(CandidateError):
        migrate_snapshot(engine, path, config=config)
