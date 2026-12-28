import json

from app.database import models as m
from sqlalchemy import func, select

from ..resources import ROOT
from .uploads import params, upload

RAW = (ROOT / "samples/DRM.Reports.json").read_bytes()


def options(project=None):
    return {**params(project), "filename": "DRM.Reports.json"}


def test_json_paths_and_changes_persist_as_one_revision(api, engine):
    original = json.loads(RAW)
    result = upload(api, options(), RAW)
    rid = result["revision_id"]
    pid = result["project_id"]
    base = f"revisions/{rid}"
    info = api.get(base).json()
    assert info["report"] == original["report"] and info["reports"] == original["reports"]
    assert info["counts"] == {"modified": 2, "new": 1, "removed": 1}
    assert len(info["files"]) == 1
    file = info["files"][0]
    assert file["name"] == "DRM.Reports.json"
    assert api.get(base + "/files/" + file["id"]).content == RAW
    page = api.get(base + "/changes").json()
    assert page["total"] == 4
    assert [row["name"] for row in page["items"]] == [r["name"] for r in original["rules"][:4]]
    assert api.get(base + "/changes?q=M5.W.1").json()["total"] == 0
    assert api.get(base + "/changes?change_type=modified").json()["total"] == 2
    for index, row in enumerate(page["items"]):
        detail = api.get(base + "/changes/" + row["id"]).json()
        assert detail["location"] == {"rule_index": index}
        assert {k: side["body"] for k, side in detail["sides"].items()} == {
            k: value
            for k, value in original["rules"][index]["description"].items()
            if value is not None
        }
    assert api.get(base + "/history").json()[0]["new"]["counts"] == info["counts"]
    assert upload(api, options(pid), RAW) == dict(result, duplicate=True)
    with engine.connect() as conn:
        for table, count in (
            (m.Revision, 1),
            (m.RevisionFile, 1),
            (m.RuleChange, 4),
            (m.ToolWork, 8),
            (m.OwnerWork, 8),
        ):
            assert conn.scalar(select(func.count()).select_from(table)) == count


def test_same_only_creates_no_tasks(api):
    data = json.loads(RAW)
    data["rules"] = data["rules"][-1:]
    output = upload(api, options(), json.dumps(data).encode())
    base = "revisions/" + output["revision_id"]
    assert api.get(base).json()["state"] == "empty"
    assert api.get(base + "/changes").json()["total"] == 0


def test_invalid_json_never_creates_project(api):
    data = json.loads(RAW)
    data["rules"][3]["description"]["old"] = None
    invalid = json.dumps(data).encode()
    result = api.post("imports", params=options(), content=invalid)
    assert result.status_code == 422
    assert "rules[3].description.old" in result.json()["error"]["message"]
    assert api.get("nodes").json()["nodes"][0]["projects"] == []
