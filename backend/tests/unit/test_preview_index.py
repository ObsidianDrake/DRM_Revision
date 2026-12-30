import pytest
from app.database.preview_index import PAGE_BYTES, ROW_BYTES, rows_in, spans, stream_rows


@pytest.mark.parametrize("separator", ["\r\n", "\r", "\n", "\u2028", "\u2029"])
def test_byte_boundaries_preserve_unicode_and_line_numbers(separator):
    raw = separator.join(
        ["a" * ROW_BYTES, "b" * (ROW_BYTES - 1), "", "𠀀中" * 12000, "tail"]
    ).encode()
    rows = rows_in(raw)
    assert b"".join(rows) == raw
    assert all(r.decode() for r in rows)
    for size in (103, ROW_BYTES - 1, ROW_BYTES + 1, PAGE_BYTES):
        blocks = [raw[i : i + size] for i in range(0, len(raw), size)]
        assert list(stream_rows(blocks)) == rows
        points = list(spans(8, blocks))
        assert points[-1]["last_line"] == 5
        assert points[-1]["last_row"] == len(rows)
        for point in points:
            start = point["byte_offset"]
            assert (
                rows_in(raw[start : start + point["byte_count"]])
                == rows[point["first_row"] - 1 : point["last_row"]]
            )
