from hashlib import sha256
from tempfile import TemporaryFile
from typing import Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Problem
from app.database.files import read_file
from app.database.models import RevisionFile
from app.revisions import catalog, editing, importing, queries
from app.revisions.preview import indexed_preview, preview

from .dependencies import session

router = APIRouter(prefix="/api/v1")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=128)
    order: int = Field(ge=0, le=1000000)
    tools: dict[str, StrictBool]
    version: Optional[int] = None


class NodeChange(Settings):
    id: Optional[int] = Field(default=None, gt=0)


class NodeChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")
    changes: list[NodeChange] = Field(min_length=1)


@router.get("/nodes")
def nodes(request: Request, db: Session = Depends(session)):
    return catalog.tree(db, request.app.state.config.upload_limit_bytes)


@router.post("/nodes", status_code=201)
def create_node(data: Settings, db: Session = Depends(session)):
    with db.begin():
        return catalog.configure(db, None, data.code, data.order, data.tools, None)


@router.patch("/nodes")
def change_nodes(data: NodeChanges, db: Session = Depends(session)):
    with db.begin():
        return catalog.configure_many(db, data.changes)


@router.put("/nodes/{node_id}")
def change_node(node_id: int, data: Settings, db: Session = Depends(session)):
    with db.begin():
        return catalog.configure(db, node_id, data.code, data.order, data.tools, data.version)


@router.get("/projects/{project_id}/revisions")
def revisions(project_id: int, db: Session = Depends(session)):
    return queries.versions(db, project_id)


@router.get("/revisions/{revision_id}")
def revision(revision_id: int, db: Session = Depends(session)):
    return queries.details(db, revision_id)


@router.get("/revisions/{revision_id}/changes")
def page(
    revision_id: int,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    q: str = Query("", max_length=512),
    change_type: Optional[Literal["new", "modified", "removed"]] = None,
    tool_ids: Optional[list[int]] = Query(None, alias="tool_id"),
    status: Optional[int] = Query(None, ge=0, le=4),
    db: Session = Depends(session),
):
    return queries.page(db, revision_id, offset, limit, q.strip(), change_type, tool_ids, status)


@router.get("/revisions/{revision_id}/changes/{change_id}")
def change(revision_id: int, change_id: int, db: Session = Depends(session)):
    return queries.change(db, revision_id, change_id)


@router.patch("/revisions/{revision_id}/work/{work_id}")
def edit(
    request: Request,
    revision_id: int,
    work_id: int,
    data: editing.Edit,
    db: Session = Depends(session),
):
    return editing.edit(db, revision_id, work_id, data, source=edit_source(request))


def edit_source(request: Request):
    # The client hint is for audit context only, never identity or access control.
    return "web" if request.headers.get("X-DRM-Client") == "web" else "api"


@router.patch("/revisions/{revision_id}/changes/{change_id}/{kind}")
def annotate(
    request: Request,
    revision_id: int,
    change_id: int,
    kind: Literal["comment", "note"],
    data: editing.Note,
    db: Session = Depends(session),
):
    return editing.annotate(db, revision_id, change_id, kind, data, source=edit_source(request))


@router.get("/revisions/{revision_id}/history")
def history(
    revision_id: int,
    before: Optional[int] = Query(None, gt=0),
    change_id: Optional[int] = Query(None, gt=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(session),
):
    return queries.history(db, revision_id, before, limit, change_id)


@router.get("/revisions/{revision_id}/files/{file_id}/preview")
def preview_file(
    revision_id: int,
    file_id: int,
    response: Response,
    offset: Optional[int] = Query(None, ge=0),
    row: Optional[int] = Query(None, ge=1, le=2**63 - 1),
    line: Optional[int] = Query(None, ge=1, le=2**63 - 1),
    db: Session = Depends(session),
):
    response.headers["Cache-Control"] = "no-store"
    if sum(value is not None for value in (offset, row, line)) > 1:
        raise Problem(422, "invalid_position", "請只指定一種預覽位置")
    if row is not None or line is not None:
        return indexed_preview(db, revision_id, file_id, row, line)
    return preview(db, revision_id, file_id, offset or 0)


@router.get("/revisions/{revision_id}/files/{file_id}")
def download(revision_id: int, file_id: int, db: Session = Depends(session)):
    catalog.get_revision(db, revision_id)
    file = db.scalar(
        select(RevisionFile).where(
            RevisionFile.revision_id == revision_id, RevisionFile.id == file_id
        )
    )
    if not file:
        raise Problem(404, "file_not_found", "找不到原始檔案")
    return StreamingResponse(
        content=read_file(db.connection(), file),
        media_type="application/octet-stream",
        headers={
            "Content-Length": str(file.byte_size),
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(file.file_name, safe=""),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post("/imports")
async def upload(request: Request, filename: str, target: str, db: Session = Depends(session)):
    try:
        selection = importing.Target.model_validate_json(target)
    except ValidationError:
        raise Problem(422, "invalid_target", "請核對專案名稱、Node 和日期格式") from None
    config = request.app.state.config
    limit = config.upload_limit_bytes
    size = 0
    digest = sha256()
    try:
        config.storage_dir.mkdir(parents=True, exist_ok=True)
        with TemporaryFile(dir=config.storage_dir) as stream:
            async for chunk in request.stream():
                size += len(chunk)
                if limit and size > limit:
                    raise Problem(413, "file_too_large", "檔案超過管理員設定的大小限制")
                digest.update(chunk)
                await run_in_threadpool(stream.write, chunk)
            if not size:
                raise Problem(422, "invalid_file", "請選擇一份非空白檔案")
            source = importing.Upload(filename, stream, size, digest.digest())
            return await run_in_threadpool(
                importing.process, db, source, selection, config.storage_dir
            )
    except OSError:
        raise Problem(
            507, "storage_error", "無法暫存匯入資料，請確認伺服器磁碟空間及權限"
        ) from None
