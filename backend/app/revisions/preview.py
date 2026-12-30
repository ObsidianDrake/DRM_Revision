"""Byte-compatible sequential reads and random access to stored report text."""

from codecs import utf_8_decode

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.errors import Problem
from app.database.files import BLOCK_BYTES, read_window
from app.database.models import RevisionFile
from app.database.models import RevisionFileSpan as Span
from app.database.preview_index import PAGE_BYTES, index_file, rows_in

from .catalog import get_revision


def decode(raw, final=True):
    try:
        text, consumed = utf_8_decode(raw, "strict", final)
    except UnicodeDecodeError:
        raise Problem(422, "preview_unavailable", "無法以 UTF-8 預覽，請下載原檔檢視。") from None
    if "\x00" in text:
        raise Problem(422, "preview_unavailable", "此檔案不支援文字預覽，請下載原檔檢視。")
    return text, consumed


def preview(db, revision_id, file_id, offset):
    get_revision(db, revision_id)
    raw, final = read_window(db, revision_id, file_id, offset, PAGE_BYTES)
    if not final:
        # Prefer complete lines. A single JSON line may span many pages.
        line_end = raw.rfind(b"\n", len(raw) // 2)
        if line_end >= 0:
            raw = raw[: line_end + 1]
        elif raw.endswith(b"\r"):
            raw = raw[:-1]
    text, consumed = decode(raw, final)
    return dict(text=text, next_offset=None if final else offset + consumed)


def ensure_index(db, revision_id, file_id):
    """Backfill one pre-upgrade file atomically. Never materialize a legacy LONGBLOB."""
    file = RevisionFile
    scope = (file.id == file_id, file.revision_id == revision_id)
    tail = (
        select(Span)
        .join(file, Span.file_id == file.id)
        .where(*scope)
        .order_by(Span.first_row.desc())
        .limit(1)
    )
    existing = db.scalar(tail)
    if existing is not None:
        return existing

    # Discard the read-only snapshot before waiting for another builder. At
    # REPEATABLE READ the first consistent read must happen AFTER the file lock.
    db.rollback()
    size = db.scalar(select(file.byte_size).where(*scope).with_for_update())
    if size is None:
        raise Problem(404, "file_not_found", "找不到原始檔案")
    get_revision(db, revision_id)
    if db.scalar(tail) is None:
        blocks = (
            read_window(db, revision_id, file_id, offset, BLOCK_BYTES)[0]
            for offset in range(0, size, BLOCK_BYTES)
        )
        try:
            index_file(db.connection(), file_id, blocks)
        except IntegrityError:
            # SQLite ignores FOR UPDATE. Accept only an already published index.
            db.rollback()
            winner = db.scalar(tail)
            if winner is None:
                raise
            return winner
    db.commit()
    return db.scalar(tail)


def indexed_preview(db, revision_id, file_id, row, line):
    get_revision(db, revision_id)
    end = ensure_index(db, revision_id, file_id)
    query = select(Span).where(Span.file_id == file_id)
    if line is not None:
        # A very long physical line may span multiple windows. Use its first row.
        query = query.where(Span.last_line >= line).order_by(Span.last_line, Span.first_row)
    else:
        query = query.where(Span.first_row <= row).order_by(Span.first_row.desc())
    span = db.scalar(query.limit(1))
    if span is None or (row is not None and row > end.last_row):
        raise Problem(422, "invalid_position", "預覽位置超出檔案範圍")
    raw, _ = read_window(db, revision_id, file_id, span.byte_offset, span.byte_count)
    rows = [decode(part)[0] for part in rows_in(raw)] or [""]
    if len(rows) != span.last_row - span.first_row + 1:
        raise Problem(500, "incomplete_file", "原始檔案與預覽索引不符")
    return dict(
        rows=rows,
        first_row=span.first_row,
        first_line=span.first_line,
        total_rows=end.last_row,
        total_lines=end.last_line,
    )
