import json
from datetime import datetime

import pytest
from app.database import models as m
from sqlalchemy import event, update

from .uploads import RAW, params, upload


def test_history_filters_by_rule_and_revision(api):
    raw = RAW.replace(b"M2.R.19.t", b"Repeated").replace(b"VIA.C.0.tm", b"Repeated")
    result = upload(api, raw=raw)
    base = "revisions/" + result["revision_id"]
    first, other = api.get(base + "/changes?q=Repeated").json()["items"]
    headers = {"X-DRM-Client": "web"}
    for row in (first, other):
        path = base + "/changes/" + row["id"] + "/comment"
        assert api.patch(
            path, json={"body": "第一行\nNext", "version": 0}, headers=headers
        ).is_success
    comment = base + "/changes/" + first["id"] + "/comment"
    assert api.patch(comment, json={"body": "", "version": 1}).is_success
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


@pytest.mark.parametrize("archived", [True, False])
def test_readonly_work_and_annotations(api, engine, archived):
    rid = upload(api)["revision_id"]
    base = "revisions/" + rid
    row = api.get(base + "/changes").json()["items"][0]
    with engine.begin() as conn:
        values = dict(archived_at=datetime.utcnow()) if archived else dict(source_kind="legacy")
        conn.execute(update(m.Revision).where(m.Revision.id == int(rid)).values(**values))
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
