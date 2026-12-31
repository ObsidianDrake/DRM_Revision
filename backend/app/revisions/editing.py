"""Version-checked development workflow; authoritative completion policy is pending."""

from datetime import datetime
from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr
from sqlalchemy import select

from app.core.errors import Problem
from app.database import models as m

from .catalog import audit, get_revision


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: Literal["second", "owner", "status", "qa", "review"]
    position: Optional[Literal[1, 2]] = None
    version: int = Field(ge=1)
    value: Union[StrictInt, StrictBool, StrictStr, None]


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    body: str = Field(max_length=100000)


def conflict(value, version):
    raise Problem(
        409,
        "version_conflict",
        "欄位已變更，請核對最新內容",
        current=dict(value=value, version=version),
    )


def edit(db, rid, work_id, data, *, source="api"):
    with db.begin():
        revision = get_revision(db, rid, True)
        work = db.scalar(
            select(m.ToolWork)
            .where(m.ToolWork.id == work_id, m.ToolWork.revision_id == rid)
            .with_for_update()
        )
        if not work:
            raise Problem(404, "work_not_found", "此版本沒有指定的工作")
        field = data.field
        value = data.value
        target = f"work/{work.id}"
        invalid = Problem(422, "invalid_input", "請確認欄位、Owner 位置及輸入值")
        if field in ("owner", "status", "qa"):
            if data.position is None:
                raise invalid
            entry = db.get(m.OwnerWork, (work_id, data.position), with_for_update=True)
            if entry is None:
                raise Problem(404, "owner_not_found", "此工作沒有該 Owner 位置")
            target += f"/owner/{data.position}"
        else:
            if data.position is not None:
                raise invalid
            entry = work
        attr, counter = {
            "owner": ("owner_label", "assignment_version"),
            "status": ("status_code", "status_version"),
            "qa": ("qa_checked", "qa_version"),
            "review": ("reviewed", "review_version"),
            "second": ("second_state", "structure_version"),
        }[field]
        old, version = getattr(entry, attr), getattr(entry, counter)
        if field in ("qa", "review"):
            old = bool(old)
            if type(value) is not bool:
                raise invalid
        elif field == "owner":
            if value is not None and (
                not isinstance(value, str) or len(value) > 128 or "\0" in value
            ):
                raise invalid
            value = (value or "").strip() or None
        elif field == "status":
            if type(value) is not int or not 0 <= value <= 4:
                raise invalid
        elif (
            value not in ("none", "required")
            or not db.get(m.RevisionTool, (rid, work.tool_id)).allow_second
        ):
            raise invalid
        if version != data.version:
            conflict(old, version)
        if old == value:
            return dict(value=value, version=version)
        now = datetime.utcnow()
        if field == "second":
            # Migrated work can have a second owner while the requirement is still unknown.
            second = db.get(m.OwnerWork, (work_id, 2))
            if value == "none" and (old == "required" or second is not None):
                raise Problem(409, "second_in_use", "已有 2nd 工作，禁止移除原有資料")
            if value == "required" and second is None:
                db.add(m.OwnerWork(work_id=work_id, owner_no=2))
        elif field == "owner":
            entry.owner_id = None
        elif field == "status":
            entry.editor_id = None
            entry.status_at = now
        elif field == "qa":
            entry.qa_by = None
            entry.qa_at = now if value else None
        elif field == "review":
            work.reviewed_by = None
            work.reviewed_at = now if value else None
        setattr(entry, attr, value)
        setattr(entry, counter, version + 1)
        audit(
            db,
            target,
            attr,
            old,
            value,
            version + 1,
            project=revision.project_id,
            revision=rid,
            change=work.change_id,
            source=source,
        )
    return dict(value=value, version=version + 1)


def annotate(db, rid, cid, data, *, source="api"):
    with db.begin():
        revision = get_revision(db, rid, True)
        if not db.scalar(
            select(m.RuleChange.id)
            .where(m.RuleChange.revision_id == rid, m.RuleChange.id == cid)
            .with_for_update()
        ):
            raise Problem(404, "change_not_found", "找不到異動項目")
        # The change row already serializes writers. Take the first consistent
        # read after that lock. FOR UPDATE on a missing annotation would lock
        # a gap shared by unrelated first inserts.
        entry = db.get(m.Annotation, (cid, "change"))
        old, version = (entry.body, entry.version) if entry else (None, 0)
        if data.version != version:
            conflict(old, version)
        # Retrying an empty draft against a still-missing Note must not create history.
        if (old or "") == data.body:
            return dict(value=data.body, version=version)
        if not entry:
            entry = m.Annotation(change_id=cid, target_key="change")
            db.add(entry)
        entry.body = data.body
        entry.version = version + 1
        audit(
            db,
            f"change/{cid}",
            "note",
            old,
            data.body,
            version + 1,
            project=revision.project_id,
            revision=rid,
            change=cid,
            source=source,
        )
    return dict(value=data.body, version=version + 1)
