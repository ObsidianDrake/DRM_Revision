"""Configuration and authorization-independent scope checks for the development workspace."""

import json
from datetime import datetime
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import EDATool
from app.core.errors import Problem
from app.database import models as m
from app.database.schema import CandidateError, exclusive, validate


def audit(
    db,
    target,
    field,
    old,
    new,
    version,
    *,
    project=None,
    revision=None,
    change=None,
    action="UPDATE",
    source="api",
    operation=None,
    number=1,
):
    db.add(
        m.AuditEvent(
            operation_id=operation or uuid4().bytes,
            event_no=number,
            happened_at=datetime.utcnow(),
            source_kind=source,
            action_code=action,
            project_id=project,
            revision_id=revision,
            change_id=change,
            target_key=target,
            field_name=field,
            old_value=json.dumps(old, ensure_ascii=False) if action == "UPDATE" else None,
            new_value=json.dumps(new, ensure_ascii=False),
            result_version=version,
        )
    )


def prepare_workspace(engine, eda_tools: list[EDATool]):
    with exclusive(engine) as conn:
        validate(conn)
        state = conn.scalar(select(m.MigrationRun.run_state))
        if state and state != "accepted":
            raise CandidateError("Legacy 遷移尚未通過對帳，不能啟用工作區。")
        conn.commit()
        with Session(conn) as db, db.begin():
            if (
                db.scalar(
                    select(m.WorkflowPolicy.id).where(m.WorkflowPolicy.policy_code == "pending")
                )
                is None
            ):
                db.add(
                    m.WorkflowPolicy(
                        policy_code="pending",
                        policy_version=1,
                        format_version=1,
                        definition='{"mode":"pending"}',
                        created_at=datetime.utcnow(),
                    )
                )
            sync_tools(db, eda_tools)


def sync_tools(db, eda_tools: list[EDATool]):
    """Reconcile by stable code. Keep IDs, node links and historical snapshots intact."""
    existing = {tool.code: tool for tool in db.scalars(select(m.Tool).with_for_update())}
    configured = {item.code: item.name for item in eda_tools}
    for code, name in configured.items():
        if code not in existing:
            tool = m.Tool(code=code, display_name=name)
            db.add(tool)
            db.flush()
            audit(
                db,
                f"tool/{tool.id}",
                "settings",
                None,
                dict(code=code, name=name, enabled=True),
                tool.version,
                action="CREATE",
                source="system",
            )
    changed = []
    for code, tool in existing.items():
        enabled = code in configured
        name = configured.get(code, tool.display_name)
        if tool.enabled == enabled and tool.display_name == name:
            continue
        before = dict(code=code, name=tool.display_name, enabled=bool(tool.enabled))
        tool.enabled = int(enabled)
        tool.display_name = name
        tool.version += 1
        changed.append(tool.id)
        audit(
            db,
            f"tool/{tool.id}",
            "settings",
            before,
            dict(code=code, name=name, enabled=enabled),
            tool.version,
            source="system",
        )
    if changed:
        # Reject stale settings forms and uploads that used the previous tool list.
        affected = select(m.NodeTool.node_id).where(
            m.NodeTool.enabled == 1, m.NodeTool.tool_id.in_(changed)
        )
        db.execute(
            update(m.Node)
            .where(m.Node.id.in_(affected))
            .values(version=m.Node.version + 1)
            .execution_options(synchronize_session=False)
        )


def get_node(db, node_id, lock=False):
    node = db.get(m.Node, node_id, with_for_update=lock)
    if not node:
        raise Problem(404, "node_not_found", "找不到 Node")
    return node


def get_project(db, project_id, lock=False):
    project = db.get(m.Project, project_id, with_for_update=lock)
    if not project or project.deleted_at:
        raise Problem(404, "project_not_found", "找不到 Project")
    return project


def get_revision(db, revision_id, write=False):
    query = (
        select(m.Revision)
        .join(m.Project)
        .where(m.Project.deleted_at.is_(None), m.Revision.id == revision_id)
    )
    if write:
        query = query.with_for_update(read=True)
    rev = db.scalar(query)
    if rev is None:
        raise Problem(404, "revision_not_found", "找不到 Revision")
    if write and (rev.archived_at or rev.source_kind == "legacy"):
        raise Problem(409, "read_only", "封存及 Legacy 版本只供查閱")
    return rev


def node_tools(db, node_id):
    rows = db.execute(
        select(m.NodeTool, m.Tool)
        .join(m.Tool)
        .where(m.NodeTool.node_id == node_id, m.NodeTool.enabled == 1, m.Tool.enabled == 1)
        .order_by(m.NodeTool.sort_order, m.Tool.id)
    )
    return [
        dict(
            id=str(tool.id),
            name=tool.display_name,
            allow_second=bool(link.allow_second),
            policy_id=link.policy_id,
            version=link.version,
            sort_order=link.sort_order,
        )
        for link, tool in rows
    ]


def configure_many(db, changes):
    """Apply one settings dialog in a single transaction, locking nodes in ID order."""
    existing = set()
    for change in changes:
        if (change.id is None) != (change.version is None) or change.id in existing:
            raise Problem(422, "invalid_node", "請為每個既有 Node 提供一筆設定和對應版本")
        if change.id is not None:
            existing.add(change.id)

    for change in sorted(changes, key=lambda row: (row.id is None, row.id)):
        try:
            configure(db, change.id, change.code, change.order, change.tools, change.version)
        except Problem as exc:
            raise Problem(
                exc.status, exc.error["code"], f"{change.code}｜{exc.error['message']}"
            ) from exc
    return {"updated": len(changes)}


def configure(db, node_id, code, order, settings, expected):
    code = code.strip()
    if not code or len(code) > 128 or not settings or db.get(m.NodeAlias, code):
        raise Problem(422, "invalid_node", "請使用正式 Node 名稱並選擇工具")
    available = {str(t.id): t.id for t in db.scalars(select(m.Tool).where(m.Tool.enabled == 1))}
    if not settings.keys() <= available.keys():
        raise Problem(422, "invalid_tools", "工具設定不存在")
    node = get_node(db, node_id, True) if node_id else m.Node(code=code, sort_order=order)
    before = None
    if node_id:
        if node.version != expected:
            raise Problem(409, "version_conflict", "Node 設定已變更，請重新載入")
        before = dict(order=node.sort_order, tools=node_tools(db, node.id))
        if code != node.code:
            raise Problem(422, "invalid_node", "既有 Node 的代碼不可修改")
        node.version += 1
        node.sort_order = order
    else:
        db.add(node)
        try:
            db.flush()
        except IntegrityError:
            raise Problem(409, "duplicate_node", "Node 已存在") from None
    policy = db.scalar(select(m.WorkflowPolicy.id).where(m.WorkflowPolicy.policy_code == "pending"))
    links = {
        link.tool_id: link
        for link in db.scalars(select(m.NodeTool).where(m.NodeTool.node_id == node.id))
    }
    for link in links.values():
        if str(link.tool_id) not in available:
            continue
        link.enabled = int(str(link.tool_id) in settings)
        link.version += 1
    for index, (tool_id, second) in enumerate(settings.items()):
        tid = available[tool_id]
        link = links.get(tid)
        if link is None:
            link = m.NodeTool(node_id=node.id, tool_id=tid, policy_id=policy)
            db.add(link)
        link.allow_second = int(second)
        link.sort_order = index
    db.flush()
    audit(
        db,
        f"node/{node.id}",
        "settings",
        before,
        dict(code=code, order=order, tools=node_tools(db, node.id)),
        node.version,
        action="UPDATE" if node_id else "CREATE",
    )
    return {"id": str(node.id), "version": node.version}


def tree(db, limit):
    nodes = {
        n.id: dict(
            id=str(n.id),
            name=n.code,
            order=n.sort_order,
            version=n.version,
            tools=[],
            projects=[],
            enabled=bool(n.enabled),
        )
        for n in db.scalars(select(m.Node).order_by(m.Node.sort_order, m.Node.id))
    }
    tools = {
        t.id: t.display_name
        for t in db.scalars(select(m.Tool).where(m.Tool.enabled == 1).order_by(m.Tool.id))
    }
    for link in db.scalars(
        select(m.NodeTool).where(m.NodeTool.enabled == 1).order_by(m.NodeTool.sort_order)
    ):
        if link.tool_id in tools:
            nodes[link.node_id]["tools"].append(
                dict(
                    id=str(link.tool_id),
                    name=tools[link.tool_id],
                    allow_second=bool(link.allow_second),
                )
            )
    for p in db.scalars(
        select(m.Project).where(m.Project.deleted_at.is_(None)).order_by(m.Project.name)
    ):
        nodes[p.node_id]["projects"].append(dict(id=str(p.id), name=p.name))
    return dict(
        nodes=list(nodes.values()),
        tools=[dict(id=str(k), name=v) for k, v in tools.items()],
        upload_limit_bytes=limit,
    )
