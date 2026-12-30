import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from app.database import models as m
from sqlalchemy import event, func, select

from ..resources import ROOT
from .uploads import RAW, params, upload

JSON = (ROOT / "samples/Demo.ChangeSet.json").read_bytes()


def test_import_and_repeat(api):
    assert api.get("nodes").json()["nodes"][0]["projects"] == []
    output = upload(api)
    assert not output["duplicate"]
    assert upload(api)["duplicate"]
    assert api.post("imports", params=params(), content=RAW + b"\n").status_code == 409
    pid, rid = output["project_id"], output["revision_id"]
    assert upload(api, params(pid)) == dict(output, duplicate=True)
    second = upload(api, {**params(pid), "filename": "sample.json"}, JSON)["revision_id"]
    project = api.get(f"projects/{pid}/revisions").json()
    assert project["name"] == "Test" and project["current"] == second
    assert len(project["revisions"]) == 2
    first = api.get("revisions/" + rid).json()
    assert first["counts"] == dict(new=2, modified=2, removed=2)
    assert first["state"] == "incomplete"
    assert [t["due_on"] for t in first["tools"]] == ["2026-12-23", "2026-12-25"]
    file = first["files"][0]["id"]
    assert api.get(f"revisions/{rid}/files/{file}").content == RAW
    assert api.get(f"revisions/{second}/files/{file}").status_code == 404
    page = api.get(f"revisions/{rid}/changes?limit=1&change_type=modified&status=0").json()
    assert page["total"] == 2 and len(page["items"]) == 1
    cid = page["items"][0]["id"]
    details = api.get(f"revisions/{rid}/changes/{cid}").json()
    assert details["sides"]["old"]["body"].endswith("5.9")
    assert api.get(f"revisions/{second}/changes/{cid}").status_code == 404
    items = api.get(f"revisions/{second}/changes").json()["items"]
    assert [c["kind"] for c in items] == ["rule", "der", "mtsk"]
    assert all(len(c["work"]) == 2 for c in items)


def test_work_and_history(api):
    rid = upload(api)["revision_id"]
    base = f"revisions/{rid}/"
    item = api.get(base + "changes?limit=1").json()["items"][0]
    url = base + "work/" + item["work"][0]["id"]

    def change(field, value, pos=None):
        return api.patch(url, json=dict(field=field, value=value, position=pos, version=1))

    assert change("second", "required").status_code == 200
    assert change("owner", "Tester", 1).status_code == 200
    assert change("status", 1, 1).status_code == 200
    assert change("status", 3, 1).status_code == 409
    assert change("status", 2, 2).status_code == 200
    assert change("qa", True, 2).status_code == 200
    assert change("review", True).status_code == 200
    assert change("review", False, 2).status_code == 422
    note = base + "changes/" + item["id"] + "/note"
    assert api.patch(note, json={"body": "註解\nNote", "version": 0}).json()["version"] == 1
    assert api.patch(note, json={"body": "later", "version": 0}).status_code == 409
    assert api.patch(note, json={"body": "", "version": 1}).json()["version"] == 2
    current = api.get(base + "changes/" + item["id"]).json()
    primary_tool, secondary_tool = sorted(current["work"], key=lambda x: x["tool_id"])
    assert [o["status"] for o in primary_tool["owners"]] == [1, 2]
    assert primary_tool["reviewed"] and primary_tool["owners"][1]["qa"]
    assert secondary_tool["owners"][0]["status"] == 0 and not secondary_tool["reviewed"]
    assert current["annotations"][0]["body"] == ""
    assert len(api.get(base + "history").json()) == 9


def test_invalid_stale_empty_and_tool_snapshot(api):
    bad = api.post("imports", params=params(), content=b"garbage")
    assert bad.status_code == 422 and bad.json()["error"]["line"] == 1
    assert (
        api.post("imports", params={**params(), "filename": "bad.zip"}, content=RAW).status_code
        == 422
    )
    stale = dict(json.loads(params()["target"]), node_version=42)
    assert (
        api.post(
            "imports", params={**params(), "target": json.dumps(stale)}, content=RAW
        ).status_code
        == 409
    )
    assert api.get("nodes").json()["nodes"][0]["projects"] == []
    result = upload(api)
    project = result["project_id"]
    empty = b"## DRM1: A (MD5 : xxx)\n## DRM2: B (MD5 : yyy)\n[1-1]\n[1-2]\n"
    request = params(project)
    assert (
        api.put(
            "nodes/1", json=dict(code="Alpha", tools={"1": False}, order=2, version=1)
        ).status_code
        == 200
    )
    assert api.post("imports", params=request, content=empty).status_code in (409, 422)
    target = json.dumps(dict(node_id=1, project_id=project, deadlines={"1": "2026-12-24"}))
    new = upload(api, dict(target=target, filename="empty.CPreport"), empty)
    assert api.get("revisions/" + new["revision_id"]).json()["state"] == "empty"
    assert len(api.get("revisions/" + result["revision_id"]).json()["tools"]) == 2
    assert api.get("revisions/" + new["revision_id"] + "/changes").json()["total"] == 0


def test_audit_failure_rolls_back(api, engine):
    request = params()

    def fail(conn, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO audit_events") and "IMPORT" in str(parameters):
            raise RuntimeError("injected")

    event.listen(engine, "before_cursor_execute", fail)
    response = api.post("imports", params=request, content=RAW + b" " * (1024 * 1024))
    event.remove(engine, "before_cursor_execute", fail)
    assert response.status_code == 500 and "injected" not in response.text
    with engine.connect() as c:
        for model in (
            m.Project,
            m.Revision,
            m.RuleChange,
            m.RevisionFile,
            m.RevisionFileChunk,
            m.RevisionFileSpan,
            m.OwnerWork,
        ):
            assert c.scalar(select(func.count()).select_from(model)) == 0


def test_concurrent_requests(api, engine):
    if engine.dialect.name == "sqlite":
        pytest.skip("MariaDB row lock test")
    request = params()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda _: api.post("imports", params=request, content=RAW), range(2))
        )
        assert sorted(r.json()["duplicate"] for r in results) == [False, True]
        rid = results[0].json()["revision_id"]
        row = api.get(f"revisions/{rid}/changes").json()["items"][0]
        url = f"revisions/{rid}/work/" + row["work"][0]["id"]
        responses = list(
            pool.map(
                lambda value: api.patch(
                    url, json=dict(field="status", value=value, position=1, version=1)
                ),
                [1, 2],
            )
        )
        assert sorted(r.status_code for r in responses) == [200, 409]


def test_different_projects_and_repeated_names(api):
    raw = RAW.replace(b"M2.R.19.t", b"Rule with spaces").replace(b"VIA.C.0.tm", b"Rule with spaces")
    first = upload(api, params(), raw)
    second = upload(
        api,
        dict(
            filename="other.CPreport",
            target=json.dumps(
                dict(
                    node_id=2, project_name="Test", deadlines={"1": "2027-01-01", "2": "2027-01-02"}
                )
            ),
        ),
        raw,
    )
    page = api.get("revisions/" + first["revision_id"] + "/changes?q=Rule%20with%20spaces").json()
    assert page["total"] == 2
    assert len({item["id"] for item in page["items"]}) == 2
    work = page["items"][0]["work"][0]["id"]
    patch = dict(field="owner", position=1, version=1, value="Developer")
    assert (
        api.patch(f"revisions/{second['revision_id']}/work/{work}", json=patch).status_code == 404
    )
    assert api.patch(f"revisions/{first['revision_id']}/work/{work}", json=patch).status_code == 200
    assert (
        api.get("revisions/" + second["revision_id"] + "/changes").json()["items"][2]["work"][0][
            "owners"
        ][0]["name"]
        is None
    )
    assert api.post("imports", params=params(second["project_id"]), content=raw).status_code == 422


def test_full_sized_revision(api):
    header = b"## DRM1: A (MD5 : sample)\n## DRM2: B (MD5 : sample)\n[1-1]\n[1-2]\n"
    detail = "minimum spacing across metal layers " * 12
    raw = header + b"".join(
        f"[New]\nRule.{i}    description < {i} {detail}\n".encode() for i in range(14677)
    )
    rid = upload(api, params(), raw)["revision_id"]
    result = api.get(f"revisions/{rid}/changes?offset=14650&limit=50").json()
    assert result["total"] == 14677
    assert len(result["items"]) == 27 and result["items"][-1]["name"] == "Rule.14676"
    assert len(result["items"][-1]["work"]) == 2
    assert "description <" not in json.dumps(result)
    assert api.get(f"revisions/{rid}/changes?limit=201").status_code == 422


def test_invalid_exchange_and_auto_ignored(api):
    options = dict(**params())
    options["filename"] = "bad.json"
    for raw in (
        b"{}",
        JSON.replace(b'"removed": 1', b'"removed": 4'),
        JSON.replace(b'"old":', b'"wrong":', 1),
    ):
        assert api.post("imports", params=options, content=raw).status_code == 422
    raw = RAW.replace(b"Old: M3.L.0.T    Minimum edge length >=", b"Unrelated formatting")
    rid = upload(api, params(), raw)["revision_id"]
    assert api.get("revisions/" + rid).json()["counts"]["modified"] == 2
    assert (
        api.post(
            "imports",
            params=params(),
            content=RAW.replace(b"New: M3.L.0.T", b"New: OTHER", 1),
        ).status_code
        == 422
    )
