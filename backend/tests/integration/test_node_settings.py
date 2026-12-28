from app.database import models as m
from sqlalchemy import func, select


def nodes(api):
    return api.get("nodes").json()["nodes"]


def change(node, **overrides):
    return {
        "id": node["id"],
        "code": node["name"],
        "version": node["version"],
        "order": node["order"],
        "tools": {t["id"]: t["allow_second"] for t in node["tools"]},
        **overrides,
    }


def audit_count(engine):
    with engine.connect() as conn:
        return conn.scalar(select(func.count()).select_from(m.AuditEvent))


def test_create_reorder_and_configure_together(api, engine):
    first, second, third, last = nodes(api)
    initial = audit_count(engine)
    changes = [
        change(second, order=1, tools={"2": True}),
        change(first, order=2),
        {"code": " Echo ", "order": 5, "tools": {"1": False}},
    ]
    result = api.patch("nodes", json={"changes": changes})
    assert result.status_code == 200 and result.json()["updated"] == 3
    updated = nodes(api)
    assert [row["name"] for row in updated] == ["Beta", "Alpha", "Gamma", "Delta", "Echo"]
    assert change(updated[0])["tools"] == {"2": True}
    assert updated[0]["version"] == second["version"] + 1
    assert updated[1]["version"] == first["version"] + 1
    assert updated[2:4] == [third, last]
    assert audit_count(engine) == initial + 3


def test_stale_node_rolls_back_other_rows_and_audit(api, engine):
    before = nodes(api)
    first, second = before[:2]
    api.put(
        "nodes/" + second["id"],
        json={
            "code": second["name"],
            "version": second["version"],
            "order": 2,
            "tools": {"2": False},
        },
    ).raise_for_status()
    latest = nodes(api)
    initial = audit_count(engine)
    result = api.patch("nodes", json={"changes": [change(first, order=2), change(second, order=1)]})
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "version_conflict"
    assert second["name"] in result.json()["error"]["message"]
    assert nodes(api) == latest
    assert audit_count(engine) == initial


def test_invalid_batch_does_not_partially_apply(api, engine):
    before = nodes(api)
    initial = audit_count(engine)
    first = change(before[0], tools={"1": False})
    for changes in (
        [],
        [first, first],
        [first, change(before[1], version=None)],
        [first, change(before[1], tools={})],
        [first, change(before[1], tools={"unknown": True})],
        [first, {"code": " ", "tools": {"1": False}, "order": 5}],
        [first, {"code": "Alpha", "tools": {"1": False}, "order": 5}],
    ):
        result = api.patch("nodes", json={"changes": changes})
        assert result.status_code in (409, 422)
        assert nodes(api) == before
    assert audit_count(engine) == initial
