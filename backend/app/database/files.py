"""Keep the first block inline so existing revision files remain readable."""

from hashlib import sha256

from sqlalchemy import insert, select

from .models import RevisionFile, RevisionFileChunk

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
    for number, data in enumerate(iter(lambda: stream.read(BLOCK_BYTES), b""), 1):
        conn.execute(
            insert(RevisionFileChunk.__table__).values(file_id=file_id, chunk_no=number, data=data)
        )
        digest.update(data)
        written += len(data)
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
