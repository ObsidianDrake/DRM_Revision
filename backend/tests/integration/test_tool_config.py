from app.core.config import EDATool
from app.database import models as m
from app.revisions.catalog import prepare_workspace
from sqlalchemy import func, select

from .uploads import upload


def test_empty_workspace_never_invents_nodes(engine):
    tools = [EDATool(code="example", name="Example")]
    prepare_workspace(engine, tools)
    prepare_workspace(engine, tools)
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(m.Node)) == 0
        assert conn.scalar(select(func.count()).select_from(m.NodeAlias)) == 0
        assert conn.scalar(select(func.count()).select_from(m.WorkflowPolicy)) == 1
        assert conn.scalars(select(m.Tool.display_name)).all() == ["Example"]
        assert conn.scalar(select(func.count()).select_from(m.AuditEvent)) == 1


def test_tool_sync_preserves_ids_and_revision_snapshots(api, engine):
    original = api.app.state.config.eda_tools
    rid = upload(api)["revision_id"]
    before = api.get("nodes").json()
    node = before["nodes"][0]
    first, second = original
    renamed = EDATool(code=first.code, name="Tool Revised")
    extra = EDATool(code="another", name="Tool Extra")
    prepare_workspace(engine, [renamed, extra])
    current = api.get("nodes").json()
    assert current["tools"] == [
        {"id": before["tools"][0]["id"], "name": renamed.name},
        {"id": "3", "name": extra.name},
    ]
    updated = current["nodes"][0]
    assert updated["version"] == node["version"] + 1
    assert [t["name"] for t in updated["tools"]] == [renamed.name]
    assert [t["name"] for t in api.get("revisions/" + rid).json()["tools"]] == [
        first.name,
        second.name,
    ]
    request = dict(code=node["name"], order=node["order"], tools={"1": False, "3": True})
    url = "nodes/" + node["id"]
    assert api.put(url, json=dict(request, version=node["version"])).status_code == 409
    assert api.put(url, json=dict(request, version=updated["version"])).status_code == 200
    prepare_workspace(engine, [renamed, second, extra])
    restored = api.get("nodes").json()
    assert restored["tools"][1] == before["tools"][1]
    assert {t["name"] for t in restored["nodes"][0]["tools"]} == {
        renamed.name,
        second.name,
        extra.name,
    }
    prepare_workspace(engine, [renamed, second, extra])
    assert api.get("nodes").json() == restored
