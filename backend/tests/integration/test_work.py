import json
from datetime import datetime

import pytest
from alembic import command
from app.api.application import create_app
from app.core.config import load
from app.database import models as m
from app.database.schema import configuration, upgrade
from app.legacy.migrate import run_migration
from app.legacy.sample import create_sample
from app.revisions.catalog import prepare_workspace
from fastapi.testclient import TestClient
from sqlalchemy import event, inspect, select, text, update

from ..resources import ROOT
from .uploads import RAW, params, upload


def test_empty_note_retry_checks_version_without_creating_an_annotation_or_history(api):
    base = "revisions/" + upload(api)["revision_id"]
    cid = api.get(base + "/changes?limit=1").json()["items"][0]["id"]
    change = base + "/changes/" + cid
    history = base + "/history?change_id=" + cid
    empty = dict(body="", version=0)
    assert api.patch(change + "/note", json=empty).json() == dict(value="", version=0)
    assert api.get(change).json()["annotations"] == []
    assert api.get(history).json() == []
    assert api.patch(change + "/note", json=dict(body="Saved", version=0)).is_success
    assert api.patch(change + "/note", json=empty).status_code == 409
    assert [e["new"] for e in api.get(history).json()] == ["Saved"]


def test_list_previews_only_the_shared_note_without_changing_full_annotations(api, engine):
    base = "revisions/" + upload(api)["revision_id"] + "/changes"
    first, other = api.get(base + "?limit=2").json()["items"]
    assert first["note_preview"] == "" and not first["has_annotation"]
    path = base + "/" + first["id"]
    # When the UI is built, the static mount rejects unmatched PATCH requests with 405.
    removed = api.patch(path + "/comment", json=dict(body="Old comment", version=0))
    assert removed.status_code in (404, 405)
    with engine.begin() as conn:
        conn.execute(
            m.Annotation.__table__.insert(),
            dict(
                change_id=int(other["id"]),
                target_key="work/" + other["work"][0]["id"] + "/review",
                body="Tool note",
            ),
        )
    body = "第一行\n" + "完整註記" * 100
    assert api.patch(path + "/note", json=dict(body=body, version=0)).is_success
    page = api.get(base + "?limit=2").json()["items"]
    assert all(row["has_annotation"] for row in page)
    assert [r["note_preview"] for r in page] == [body[:200] + "…", ""]
    notes = api.get(path).json()["annotations"]
    assert notes == [dict(target="change", kind="note", body=body, version=1)]
    assert api.patch(path + "/note", json=dict(body="", version=1)).is_success
    cleared = api.get(base + "?limit=1").json()["items"][0]
    assert cleared["note_preview"] == "" and not cleared["has_annotation"]


def test_upgrade_drops_comments_preserving_notes_versions_and_history(api, engine):
    base = "revisions/" + upload(api)["revision_id"]
    rows = api.get(base + "/changes?limit=3").json()["items"]
    first, second, third = [int(row["id"]) for row in rows]
    path = base + "/changes/" + str(first) + "/note"
    body = "第一行\nSecond line  "
    assert api.patch(path, json=dict(version=0, body=body)).is_success
    history = api.get(base + "/history").json()
    with engine.begin() as conn:
        command.downgrade(configuration(conn), "rev_0003")
        conn.execute(
            text(
                "INSERT INTO annotations (change_id, target_key, annotation_kind, body, version) "
                "VALUES (:cid, :target, :kind, :body, :version)"
            ),
            [
                dict(cid=first, target="change", kind="comment", body="Old", version=2),
                dict(cid=first, target="work/1/review", kind="note", body="Review", version=5),
                dict(cid=second, target="change", kind="comment", body="", version=3),
                dict(cid=third, target="change", kind="note", body="", version=7),
            ],
        )
    upgrade(engine)
    upgrade(engine)
    schema = inspect(engine)
    assert schema.get_pk_constraint("annotations")["constrained_columns"] == [
        "change_id",
        "target_key",
    ]
    assert {c["name"] for c in schema.get_columns("annotations")} == {
        "change_id",
        "target_key",
        "body",
        "version",
    }
    with engine.connect() as conn:
        assert set(conn.execute(select(m.Annotation.__table__))) == {
            (first, "change", body, 1),
            (first, "work/1/review", "Review", 5),
            (third, "change", "", 7),
        }
    assert api.get(base + "/history").json() == history
    assert api.get(base + "/changes?limit=1").json()["items"][0]["note_preview"] == body
    assert api.patch(path, json=dict(version=1, body="Next")).json()["version"] == 2
    assert api.patch(base + f"/changes/{third}/note", json=dict(version=7, body="Back")).is_success


def test_history_filters_by_rule_and_revision(api):
    raw = RAW.replace(b"M2.R.19.t", b"Repeated").replace(b"VIA.C.0.tm", b"Repeated")
    result = upload(api, raw=raw)
    base = "revisions/" + result["revision_id"]
    first, other = api.get(base + "/changes?q=Repeated").json()["items"]
    headers = {"X-DRM-Client": "web"}
    for row in (first, other):
        path = base + "/changes/" + row["id"] + "/note"
        assert api.patch(
            path, json={"body": "第一行\nNext", "version": 0}, headers=headers
        ).is_success
    note = base + "/changes/" + first["id"] + "/note"
    assert api.patch(note, json={"body": "", "version": 1}).is_success
    history = base + "/history?change_id=" + first["id"]
    rows = api.get(history).json()
    assert len(rows) == 2
    assert rows[0]["new"] == "" and rows[1]["new"] == rows[0]["old"] == "第一行\nNext"
    assert [r["version"] for r in rows] == [2, 1]
    assert [r["source"] for r in rows] == ["api", "web"]
    assert all(r["actor"] is None for r in rows)
    assert api.get(history + "&limit=1").json() == rows[:1]
    assert api.get(history + "&before=" + rows[0]["id"]).json() == rows[1:]
    second = upload(api, params(result["project_id"]), RAW)["revision_id"]
    assert api.get(f"revisions/{second}/history?change_id=" + first["id"]).status_code == 404


def test_owner_positions_and_filtered_work(api):
    base = "revisions/" + upload(api)["revision_id"]
    row = api.get(base + "/changes").json()["items"][0]
    first, second = sorted(row["work"], key=lambda work: work["tool_id"])
    path = base + "/work/" + first["id"]
    assert first["second_state"] == "unknown"
    for version, value in enumerate(("none", "required"), start=1):
        assert api.patch(path, json=dict(field="second", value=value, version=version)).is_success
    blocked = api.patch(path, json=dict(field="second", value="none", version=3))
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "second_in_use"
    assert api.patch(
        path,
        json=dict(field="status", value=4, position=2, version=1),
        headers={"X-DRM-Client": "web"},
    ).is_success
    assert api.get(base + "/history").json()[0]["source"] == "web"
    for work, count in ((first, 1), (second, 0)):
        filtered = api.get(base + "/changes?status=4&tool_id=" + work["tool_id"]).json()
        assert filtered["total"] == count
    # A status on any visible tool should match, regardless of parameter order.
    for ids, expected in [(["1", "2"], 1), (["2", "1"], 1), (["2", "3"], 0)]:
        filtered = api.get(base + "/changes", params={"status": 4, "tool_id": ids}).json()
        assert filtered["total"] == expected
    assert api.get(base + "/changes?tool_id=invalid&tool_id=1").status_code == 422
    target = json.dumps(dict(node_id=4, project_name="Single", deadlines={"1": "2027-01-01"}))
    other = upload(api, dict(target=target, filename="sample.CPreport"))
    path = "revisions/" + other["revision_id"]
    work = api.get(path + "/changes").json()["items"][0]["work"][0]
    assert (
        api.patch(
            path + "/work/" + work["id"], json=dict(field="second", value="required", version=1)
        ).status_code
        == 422
    )


@pytest.fixture
def migrated_workspace(engine, tmp_path):
    config = load(ROOT / "config.example.yml")
    path = tmp_path / "legacy.sqlite"
    create_sample(path)
    report = run_migration(engine, path, config=config)
    prepare_workspace(engine, config.eda_tools)
    revisions = {r["source_id"]: r["target_id"] for r in report["revisions"]}
    with TestClient(create_app(config, engine), base_url="http://testserver/api/v1/") as api:
        yield api, revisions


@pytest.mark.parametrize("source_id", [1, 2], ids=["Done", "Activate"])
def test_edit_migrated_work_and_annotations(engine, migrated_workspace, source_id):
    api, revisions = migrated_workspace
    base = f"revisions/{revisions[source_id]}"
    summary = api.get(base).json()
    assert summary["source"] == "legacy" and not summary["archived"]
    row = api.get(base + "/changes").json()["items"][0]
    work = row["work"][0]
    owner = work["owners"][0]
    url = base + "/work/" + work["id"]
    change = base + "/changes/" + row["id"]
    edit = dict(field="owner", position=1, value="New owner", version=owner["assignment_version"])
    assert api.patch(url, json=edit).is_success
    stale = api.patch(url, json={**edit, "value": "Stale"})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "version_conflict"
    notes = api.get(change).json()["annotations"]
    assert row["note_preview"] == ("中文\nsecond line" if source_id == 1 else "")
    version = next((n["version"] for n in notes if n["kind"] == "note"), 0)
    assert api.patch(change + "/note", json=dict(body="Updated", version=version)).is_success
    assert api.get(base + "/changes").json()["items"][0]["note_preview"] == "Updated"

    saved = api.get(change).json()
    assert saved["work"][0]["owners"][0]["name"] == "New owner"
    assert saved["annotations"][0]["body"] == "Updated"
    history = api.get(base + "/history?change_id=" + row["id"]).json()
    assert [h["field"] for h in history] == ["note", "owner_label"]
    assert history[1]["old"] == owner["name"] and history[1]["new"] == "New owner"
    assert api.get(base).json()["source"] == "legacy"
    with engine.connect() as conn:
        raw = conn.scalar(
            select(m.LegacyRow.raw_record).where(m.LegacyRow.change_id == int(row["id"]))
        )
        assert json.loads(raw)["owner"] == owner["name"]


def test_confirm_existing_migrated_second_owner(migrated_workspace):
    api, revisions = migrated_workspace
    base = f"revisions/{revisions[1]}"
    row = api.get(base + "/changes").json()["items"][0]
    work = row["work"][0]
    assert work["second_state"] == "unknown" and len(work["owners"]) == 2
    url = base + "/work/" + work["id"]
    edit = dict(field="second", version=work["structure_version"])
    blocked = api.patch(url, json=dict(edit, value="none"))
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "second_in_use"
    assert api.patch(url, json=dict(edit, value="required")).is_success
    saved = api.get(base + "/changes/" + row["id"]).json()["work"][0]
    assert saved["second_state"] == "required" and saved["owners"] == work["owners"]


@pytest.mark.parametrize("source", ["api", "legacy"])
def test_archived_work_and_annotations_are_readonly(api, engine, source):
    rid = upload(api)["revision_id"]
    base = "revisions/" + rid
    row = api.get(base + "/changes").json()["items"][0]
    with engine.begin() as conn:
        conn.execute(
            update(m.Revision)
            .where(m.Revision.id == int(rid))
            .values(archived_at=datetime.utcnow(), source_kind=source)
        )
    for path, data in (
        ("/work/" + row["work"][0]["id"], dict(field="review", value=True, version=1)),
        ("/changes/" + row["id"] + "/note", dict(body="test", version=0)),
    ):
        response = api.patch(base + path, json=data)
        assert response.status_code == 409 and response.json()["error"]["code"] == "read_only"


def test_failed_work_audit_rolls_back(api, engine):
    base = "revisions/" + upload(api)["revision_id"]
    row = api.get(base + "/changes").json()["items"][0]

    def fail(conn, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO audit_events"):
            raise RuntimeError("Audit unavailable")

    event.listen(engine, "before_cursor_execute", fail)
    try:
        response = api.patch(
            base + "/work/" + row["work"][0]["id"],
            json=dict(field="owner", position=1, value="Tester", version=1),
        )
        assert response.status_code == 500
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert api.get(base + "/changes").json()["items"][0] == row
    assert api.get(base + "/history?change_id=" + row["id"]).json() == []
