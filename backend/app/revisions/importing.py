"""Parse once outside the transaction, then commit the complete revision atomically."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from itertools import islice
from tempfile import TemporaryFile
from typing import BinaryIO, Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import insert, literal, select
from sqlalchemy.exc import IntegrityError

from app.core.errors import Problem
from app.database import models as m
from app.database.files import store_file
from app.reports.parsers.changeset import parse
from app.reports.parsers.staging import StagedItems

from .catalog import audit, get_node, get_project, node_tools


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    node_id: int = Field(gt=0)
    node_version: Optional[int] = Field(default=None, gt=0)
    project_name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    project_id: Optional[int] = Field(default=None, gt=0)
    deadlines: dict[str, date]
    source: str = Field(default="api", pattern="^(web|api)$")


@dataclass
class Upload:
    name: str
    stream: BinaryIO
    size: int
    checksum: bytes


def signature(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).digest()


def duplicate_project(project):
    return Problem(
        409,
        "duplicate_project",
        "此 Node 已有同名 Project。再次按匯入可將檔案加入該 Project。",
        project_id=str(project.id),
    )


def target_project(db, target):
    if (target.project_name is None) == (target.project_id is None):
        raise Problem(422, "invalid_target", "請指定新專案名稱或既有 Project")
    node = get_node(db, target.node_id, lock=True)
    if not node.enabled:
        raise Problem(422, "disabled_node", "Node 已停用")
    if target.project_id:
        project = get_project(db, target.project_id, lock=True)
        if project.node_id != node.id:
            raise Problem(422, "invalid_target", "Project 不屬於此 Node")
    else:
        project = db.scalar(
            select(m.Project).where(
                m.Project.name == target.project_name,
                m.Project.node_id == node.id,
                m.Project.deleted_at.is_(None),
            )
        )
    return node, project


def process(db, upload, target, directory):
    with TemporaryFile(dir=directory) as staged:
        upload.stream.seek(0)
        changes = parse(upload.name, upload.stream, StagedItems(staged))
        return create_revision(db, upload, target, changes)


def create_revision(db, upload, target, changes):
    request_digest = signature(
        [
            target.model_dump(mode="json", exclude={"node_version"}),
            upload.checksum.hex(),
            upload.name,
        ]
    )
    try:
        with db.begin():
            node, project = target_project(db, target)
            if project:
                prior = db.scalar(
                    select(m.Revision).where(
                        m.Revision.project_id == project.id,
                        m.Revision.import_key == upload.checksum,
                    )
                )
                if prior and (target.project_id or prior.request_digest == request_digest):
                    return result(prior, True)
                if target.project_name:
                    raise duplicate_project(project)
            if target.node_version is not None and target.node_version != node.version:
                raise Problem(
                    409, "node_changed", "Node 設定已變更，請重新整理頁面並核對工具與期限"
                )
            tools = node_tools(db, node.id)
            if not tools or {tool["id"] for tool in tools} != set(target.deadlines):
                raise Problem(422, "invalid_deadlines", "請為每個工具設定到期日")
            for tool in tools:
                tool["due_on"] = target.deadlines[tool["id"]].isoformat()
            head = db.get(m.ProjectHead, project.id) if project else None
            if project is None:
                project = m.Project(
                    node_id=node.id, name=target.project_name, created_at=datetime.utcnow()
                )
                db.add(project)
                db.flush()
                audit(
                    db,
                    f"project/{project.id}",
                    "name",
                    None,
                    project.name,
                    1,
                    project=project.id,
                    action="CREATE",
                    source=target.source,
                )
            return persist(db, project, head, changes, tools, target, upload, request_digest)
    except IntegrityError as exc:
        if (
            "uq_live_project" in str(exc.orig)
            or "uq_revision_import" in str(exc.orig)
            or "UNIQUE constraint failed: projects." in str(exc.orig)
        ):
            raise Problem(
                409, "concurrent_import", "另一個請求已建立相同專案或版本，請重新整理後再試"
            ) from None
        raise


def result(revision, duplicate):
    return dict(
        project_id=str(revision.project_id), revision_id=str(revision.id), duplicate=duplicate
    )


def persist(db, project, head, changes, tools, target, upload, request_digest):
    now = datetime.utcnow()
    manifest = dict(
        format_version=1,
        parser=changes.parser,
        filename=upload.name,
        metadata=changes.metadata,
        counts=changes.counts,
        warnings=changes.warnings,
    )
    revision = m.Revision(
        project_id=project.id,
        source_kind=target.source,
        import_key=upload.checksum,
        request_digest=request_digest,
        document_ref=changes.document,
        from_label=changes.before,
        to_label=changes.after,
        source_manifest=json.dumps(manifest, ensure_ascii=False),
        content_state=changes.state,
        imported_at=now,
        recorded_at=now,
    )
    db.add(revision)
    db.flush()
    rid = revision.id
    store_file(db.connection(), rid, upload.name, upload.stream, upload.size, upload.checksum)
    for tool in tools:
        db.add(
            m.RevisionTool(
                revision_id=rid,
                tool_id=int(tool["id"]),
                tool_label=tool["name"],
                sort_order=tool["sort_order"],
                allow_second=int(tool["allow_second"]),
                policy_id=tool["policy_id"],
                due_on=target.deadlines[tool["id"]],
            )
        )
    db.flush()
    store_changes(db, rid, changes.items)
    previous = head.revision_id if head else None
    if head:
        head.revision_id = rid
        head.version += 1
    else:
        db.add(m.ProjectHead(project_id=project.id, revision_id=rid))
    audit(
        db,
        f"revision/{rid}",
        "snapshot",
        None,
        dict(
            tools=tools,
            previous_head=previous,
            counts=changes.counts,
            sha256=upload.checksum.hex(),
            state=changes.state,
        ),
        1,
        project=project.id,
        revision=rid,
        action="IMPORT",
        source=target.source,
    )
    return result(revision, False)


def store_changes(db, rid, items):
    if not items:
        return
    iterator = iter(items)
    for start in range(0, len(items), 250):
        batch = list(islice(iterator, 250))
        rows = []
        for i, item in enumerate(batch, start):
            locations = {
                k: s.line for k, s in (("old", item.old), ("new", item.new)) if s and s.line
            }
            if item.rule_index is not None:
                locations["rule_index"] = item.rule_index
            rows.append(
                dict(
                    revision_id=rid,
                    source_key=f"item:{i}".encode(),
                    source_location=json.dumps(locations),
                    sort_order=i,
                    display_name=item.name,
                    item_kind=item.kind,
                    change_type=item.change,
                    is_implicit=item.implicit,
                )
            )
        db.execute(insert(m.RuleChange.__table__), rows)
        ids = dict(
            db.execute(
                select(m.RuleChange.sort_order, m.RuleChange.id).where(
                    m.RuleChange.revision_id == rid,
                    m.RuleChange.sort_order.between(start, start + len(batch) - 1),
                )
            ).all()
        )
        sides = []
        for i, item in enumerate(batch, start):
            for key, side in (("old", item.old), ("new", item.new)):
                if side:
                    sides.append(
                        dict(
                            change_id=ids[i],
                            side_code=key,
                            rule_name=side.name,
                            body=side.body,
                            description=side.des,
                            operator_text=side.op,
                            value_text=side.value,
                            raw_text=side.raw,
                        )
                    )
        db.execute(insert(m.ChangeSide.__table__), sides)
    from sqlalchemy import case

    changes, tools = m.RuleChange, m.RevisionTool
    db.execute(
        insert(m.ToolWork.__table__).from_select(
            ["revision_id", "change_id", "tool_id", "second_state"],
            select(
                changes.revision_id,
                changes.id,
                tools.tool_id,
                case((tools.allow_second == 1, "unknown"), else_="none"),
            )
            .join(tools, tools.revision_id == changes.revision_id)
            .where(changes.revision_id == rid),
        )
    )
    db.execute(
        insert(m.OwnerWork.__table__).from_select(
            ["work_id", "owner_no"],
            select(m.ToolWork.id, literal(1)).where(m.ToolWork.revision_id == rid),
        )
    )
