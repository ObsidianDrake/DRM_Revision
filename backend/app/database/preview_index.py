"""Sparse seek points derived from immutable originals. No decoded text is stored."""

import re
from itertools import islice

from sqlalchemy import insert

from .models import RevisionFileSpan

PAGE_BYTES = 64 * 1024
PAGE_ROWS = 2048
ROW_BYTES = 2048
BREAKS = (b"\r", b"\n", b"\xe2\x80\xa8", b"\xe2\x80\xa9")
SEPARATORS = re.compile(rb"(?<=\xe2\x80[\xa8\xa9])")


def fragments(line):
    # Keep a terminator with its preceding text, including CRLF at a cut.
    start = 0
    while len(line) - start > ROW_BYTES:
        end = start + ROW_BYTES
        if line.startswith(BREAKS, end) or line[end - 1 : end + 1] == b"\r\n":
            break
        # Legacy attachments may not be valid UTF-8. Never loop on malformed bytes.
        for _ in range(3):
            if line[end] & 0xC0 != 0x80:
                break
            end -= 1
        yield line[start:end]
        start = end
    yield line[start:]


def rows_in(data):
    """Return byte-exact, bounded rows, retaining the original line endings."""
    lines = data.splitlines(keepends=True)
    if b"\xe2\x80" in data:
        lines = [s for line in lines for s in SEPARATORS.split(line) if s]
    if max(map(len, lines), default=0) <= ROW_BYTES:
        return lines
    return [part for line in lines for part in fragments(line)]


def stream_rows(blocks):
    pending = b""
    for block in blocks:
        rows = rows_in(pending + block)
        if rows:
            # The last row may end inside UTF-8, CRLF or an unfinished line.
            pending = rows.pop()
            if rows and not rows[-1].endswith(BREAKS):
                pending = rows.pop() + pending
            yield from rows
    if pending:
        yield from rows_in(pending)


def spans(file_id, blocks):
    offset = size = count = 0
    first_row = first_line = last_line = next_line = 1

    def point():
        # Treat an empty legacy attachment as a single addressable empty row.
        return dict(
            file_id=file_id,
            first_row=first_row,
            last_row=first_row + max(count, 1) - 1,
            first_line=first_line,
            last_line=last_line,
            byte_offset=offset,
            byte_count=size,
        )

    for row in stream_rows(blocks):
        if size + len(row) > PAGE_BYTES or count == PAGE_ROWS:
            yield point()
            offset += size
            first_row += count
            first_line = next_line
            size = count = 0
        size += len(row)
        count += 1
        last_line = next_line
        next_line += row.endswith(BREAKS)
    yield point()


def index_file(conn, file_id, blocks):
    points = spans(file_id, blocks)
    while batch := list(islice(points, 256)):
        conn.execute(insert(RevisionFileSpan.__table__), batch)
