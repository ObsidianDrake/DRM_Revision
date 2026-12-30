"""Keep the first block inline so existing revision files remain readable."""

from hashlib import sha256

from sqlalchemy import func, insert, select

from app.core.errors import Problem

from .models import RevisionFile, RevisionFileChunk
from .preview_index import index_file

BLOCK_BYTES = 512 * 1024


def store_file(conn, revision_id, name, stream, size, checksum):
    stream.seek(0)
    first = stream.read(BLOCK_BYTES)
    result = conn.execute(
        insert(RevisionFile.__table__).values(
            revision_id=revision_id,
            file_role="report",
            file_name=name,
            byte_size=size,
            sha256=checksum,
            file_bytes=first,
        )
    )
    file_id = result.inserted_primary_key[0]
    digest = sha256(first)
    written = len(first)

    def stored_blocks():
        nonlocal written
        yield first
        for number, data in enumerate(iter(lambda: stream.read(BLOCK_BYTES), b""), 1):
            conn.execute(
                insert(RevisionFileChunk.__table__).values(
                    file_id=file_id, chunk_no=number, data=data
                )
            )
            digest.update(data)
            written += len(data)
            yield data

    index_file(conn, file_id, stored_blocks())
    if written != size or digest.digest() != checksum:
        raise ValueError("File changed while storing the original")


def read_file(conn, file):
    yield file.file_bytes
    if len(file.file_bytes) == file.byte_size:
        return
    stmt = (
        select(RevisionFileChunk.data)
        .where(RevisionFileChunk.file_id == file.id)
        .order_by(RevisionFileChunk.chunk_no)
        .execution_options(yield_per=1)
    )
    with conn.execute(stmt) as rows:
        yield from rows.scalars()


def read_window(db, revision_id, file_id, offset, limit):
    """Read a bounded byte window from either inline or chunked originals."""
    file = RevisionFile
    scope = (file.revision_id == revision_id, file.id == file_id)
    meta = db.execute(select(file.byte_size, func.length(file.file_bytes)).where(*scope)).first()
    if meta is None:
        raise Problem(404, "file_not_found", "找不到原始檔案")
    size, inline = meta
    if offset > size:
        raise Problem(422, "invalid_offset", "預覽位置超出檔案範圍")
    end = min(offset + limit, size)
    parts = []
    while offset < end:
        if offset < inline:
            column, where, start, block_size = file.file_bytes, scope, offset, inline
        else:
            chunk = RevisionFileChunk
            number, start = divmod(offset - inline, BLOCK_BYTES)
            column, block_size = chunk.data, BLOCK_BYTES
            where = (chunk.file_id == file_id, chunk.chunk_no == number + 1)
        count = min(end - offset, block_size - start)
        part = db.scalar(select(func.substr(column, start + 1, count)).where(*where))
        if part is None or len(part) != count:
            raise Problem(500, "incomplete_file", "原始檔案資料不完整")
        parts.append(part)
        offset += count
    return b"".join(parts), end == size
