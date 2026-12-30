"""Bounded lists and on-demand reads for revision data."""

import json
from collections import defaultdict

from sqlalchemy import case, func, select

from app.core.errors import Problem
from app.database import models as m

from .catalog import get_project, get_revision

NOTE_PREVIEW_CHARS = 200


def summary(rev):
    return dict(
        id=str(rev.id),
        project_id=str(rev.project_id),
        document=rev.document_ref,
        from_label=rev.from_label,
        to_label=rev.to_label,
        state=rev.content_state,
        source=rev.source_kind,
        imported_at=rev.imported_at,
        archived=rev.archived_at is not None,
    )


def versions(db, pid):
    project = get_project(db, pid)
    head = db.get(m.ProjectHead, pid)
    items = db.scalars(
        select(m.Revision)
        .where(m.Revision.project_id == pid)
        .order_by(m.Revision.recorded_at.desc(), m.Revision.id.desc())
    )
    return dict(
        id=str(pid),
        name=project.name,
        node_id=str(project.node_id),
        current=str(head.revision_id) if head else None,
        revisions=[summary(r) for r in items],
    )


def details(db, rid):
    rev = get_revision(db, rid)
    info = json.loads(rev.source_manifest)
    metadata = info.get("metadata", {})
    tools = db.scalars(
        select(m.RevisionTool)
        .where(m.RevisionTool.revision_id == rid)
        .order_by(m.RevisionTool.sort_order)
    )
    files = db.execute(
        select(m.RevisionFile.id, m.RevisionFile.file_name, m.RevisionFile.byte_size).where(
            m.RevisionFile.revision_id == rid
        )
    )
    counts = db.execute(
        select(m.RuleChange.change_type, func.count())
        .where(m.RuleChange.revision_id == rid)
        .group_by(m.RuleChange.change_type)
    )
    return dict(
        **summary(rev),
        report=metadata.get("report"),
        reports=metadata.get("reports", {}),
        warnings=info.get("warnings", []),
        counts=dict(counts.all()),
        tools=[
            dict(
                id=str(t.tool_id),
                name=t.tool_label,
                allow_second=bool(t.allow_second),
                due_on=t.due_on,
                version=t.version,
            )
            for t in tools
        ],
        files=[dict(id=str(f.id), name=f.file_name, size=f.byte_size) for f in files],
    )


def work_rows(db, ids):
    rows = defaultdict(list)
    by_work = {}
    for w in db.scalars(
        select(m.ToolWork).where(m.ToolWork.change_id.in_(ids)).order_by(m.ToolWork.id)
    ):
        work = dict(
            id=str(w.id),
            tool_id=str(w.tool_id),
            second_state=w.second_state,
            structure_version=w.structure_version,
            reviewed=bool(w.reviewed),
            review_version=w.review_version,
            owners=[],
        )
        rows[w.change_id].append(work)
        by_work[w.id] = work
    for o in db.scalars(
        select(m.OwnerWork)
        .where(m.OwnerWork.work_id.in_(list(by_work)))
        .order_by(m.OwnerWork.owner_no)
    ):
        by_work[o.work_id]["owners"].append(
            dict(
                position=o.owner_no,
                name=o.owner_label,
                principal_id=str(o.owner_id) if o.owner_id else None,
                status=o.status_code,
                qa=bool(o.qa_checked),
                assignment_version=o.assignment_version,
                status_version=o.status_version,
                qa_version=o.qa_version,
            )
        )
    return rows


def page(db, rid, offset, limit, q, change_type, tool_ids, status):
    get_revision(db, rid)
    c = m.RuleChange
    where = [c.revision_id == rid]
    if q:
        where.append(c.display_name.contains(q, autoescape=True))
    if change_type:
        where.append(c.change_type == change_type)
    if status is not None or tool_ids is not None:
        query = select(m.ToolWork.id).where(m.ToolWork.change_id == c.id)
        if tool_ids is not None:
            query = query.where(m.ToolWork.tool_id.in_(tool_ids))
        if status is not None:
            query = query.join(m.OwnerWork).where(m.OwnerWork.status_code == status)
        where.append(query.exists())
    total = db.scalar(select(func.count()).select_from(c).where(*where))
    results = db.execute(
        select(c.id, c.display_name, c.item_kind, c.change_type, c.is_implicit)
        .where(*where)
        .order_by(c.sort_order, c.id)
        .offset(offset)
        .limit(limit)
    ).all()
    ids = [r.id for r in results]
    work = work_rows(db, ids)
    # Keep the original presence flag for API clients. Only the shared rule note
    # belongs in the grid, and a long legacy note must not inflate the whole page.
    a = m.Annotation
    preview = case((a.target_key == "change", func.substr(a.body, 1, NOTE_PREVIEW_CHARS + 1)))
    annotated = set()
    notes = {}
    for cid, body in db.execute(
        select(a.change_id, preview).where(a.change_id.in_(ids), a.body != "")
    ):
        annotated.add(cid)
        if body is not None:
            notes[cid] = body[:NOTE_PREVIEW_CHARS] + ("…" if len(body) > NOTE_PREVIEW_CHARS else "")
    return dict(
        total=total,
        offset=offset,
        items=[
            dict(
                id=str(r.id),
                name=r.display_name,
                kind=r.item_kind,
                change=r.change_type,
                implicit=r.is_implicit,
                has_annotation=r.id in annotated,
                note_preview=notes.get(r.id, ""),
                work=work[r.id],
            )
            for r in results
        ],
    )


def change(db, rid, cid):
    get_revision(db, rid)
    c = db.get(m.RuleChange, cid)
    if not c or c.revision_id != rid:
        raise Problem(404, "change_not_found", "找不到異動項目")
    sides = db.scalars(select(m.ChangeSide).where(m.ChangeSide.change_id == cid))
    annotations = db.scalars(select(m.Annotation).where(m.Annotation.change_id == cid))
    return dict(
        id=str(cid),
        name=c.display_name,
        change=c.change_type,
        kind=c.item_kind,
        unsplit=c.unsplit_text,
        location=json.loads(c.source_location) if (c.source_location or "").startswith("{") else {},
        sides={
            s.side_code: dict(
                name=s.rule_name,
                body=s.body
                if s.body is not None
                else (
                    " ".join(
                        part for part in (s.description, s.operator_text, s.value_text) if part
                    )
                    or s.raw_text
                    or ""
                ),
            )
            for s in sides
        },
        work=work_rows(db, [cid])[cid],
        annotations=[
            dict(target=n.target_key, kind="note", body=n.body, version=n.version)
            for n in annotations
        ],
    )


def history(db, rid, before, limit, change_id=None):
    get_revision(db, rid)
    q = select(m.AuditEvent).where(m.AuditEvent.revision_id == rid)
    if change_id is not None:
        if not db.scalar(
            select(m.RuleChange.id).where(
                m.RuleChange.revision_id == rid, m.RuleChange.id == change_id
            )
        ):
            raise Problem(404, "change_not_found", "找不到異動項目")
        q = q.where(m.AuditEvent.change_id == change_id)
    if before:
        q = q.where(m.AuditEvent.id < before)
    return [
        dict(
            id=str(e.id),
            target=e.target_key,
            action=e.action_code,
            source=e.source_kind,
            field=e.field_name,
            old=json.loads(e.old_value) if e.old_value else None,
            new=json.loads(e.new_value) if e.new_value else None,
            time=e.happened_at,
            version=e.result_version,
            actor=str(e.actor_id) if e.actor_id else None,
        )
        for e in db.scalars(q.order_by(m.AuditEvent.id.desc()).limit(limit))
    ]
