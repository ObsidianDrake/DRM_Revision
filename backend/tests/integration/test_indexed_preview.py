from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from app.database import models as m
from app.database.files import BLOCK_BYTES
from app.database.preview_index import PAGE_BYTES, PAGE_ROWS
from app.database.schema import configuration, upgrade
from app.legacy.reconcile import fingerprint
from sqlalchemy import delete, event, func, select, update

from .test_file_preview import file_path
from .uploads import RAW, params, upload


def window(api, path, **position):
    response = api.get(path + "/preview", params=position)
    assert response.status_code == 200, response.text[:100]
    assert response.headers["cache-control"] == "no-store"
    page = response.json()
    assert len(page["rows"]) <= PAGE_ROWS
    assert len("".join(page["rows"]).encode()) <= PAGE_BYTES
    return page


def test_new_file_seek_round_trip_and_scope(api, engine):
    prefix = b'{"schema_version":1,"report":"demo","rules":[\r\n'
    raw = (
        prefix
        + b"\r\n" * 4500
        + b'{"name":"same","rule_type":"SAME","description":{"old":"'
        + ("𠀀測試" * 65000).encode()
        + b'"}}\n]}'
    )
    original = upload(api, {**params(), "filename": "large.json"}, raw)
    path = file_path(api, original)
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(m.RevisionFileSpan)) > 3
    head = window(api, path, row=1)
    assert head["total_lines"] == 4503
    assert head["total_rows"] > head["total_lines"]
    last = window(api, path, row=head["total_rows"])
    assert last["rows"][-1] == "]}"
    assert window(api, path, line=4503) == last
    start = window(api, path, line=4502)
    assert any(line.startswith('{"name"') for line in start["rows"])
    row = 1
    content = []
    while row <= head["total_rows"]:
        page = window(api, path, row=row)
        assert page["first_row"] == row
        content.extend(page["rows"])
        row += len(page["rows"])
    assert "".join(content).encode() == raw
    assert len(content) == head["total_rows"]
    for query in (
        {"row": 0},
        {"line": -1},
        {"line": 4504},
        {"row": row},
        {"offset": 0, "line": 1},
        {"line": 1, "row": 1},
    ):
        assert api.get(path + "/preview", params=query).status_code == 422
    other = upload(api, params(original["project_id"]), RAW)
    wrong = "revisions/" + other["revision_id"] + "/files/" + path.split("/")[-1]
    assert api.get(wrong + "/preview?row=1").status_code == 404


@pytest.mark.parametrize("inline", [True, False])
def test_upgrade_lazy_backfill_once_preserves_original_and_work(api, engine, inline):
    prefix = (b"-" * 127 + b"\n") * 5200
    raw = prefix + RAW
    result = upload(api, raw=raw)
    path = file_path(api, result)
    rid = "revisions/" + result["revision_id"]
    original = api.get(rid).json()
    work = api.get(rid + "/changes").json()
    with engine.begin() as conn:
        if inline:
            conn.execute(delete(m.RevisionFileChunk))
            conn.execute(update(m.RevisionFile).values(file_bytes=raw))
        command.downgrade(configuration(conn), "rev_0001" if inline else "rev_0002")
    upgrade(engine)
    count = select(func.count()).select_from(m.RevisionFileSpan)
    with engine.connect() as conn:
        assert not conn.scalar(count)
        before = fingerprint(conn)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pages = list(pool.map(lambda _: window(api, path, line=5201), range(2)))
    assert pages[0] == pages[1]
    assert "## DRM1" in pages[0]["rows"][5201 - pages[0]["first_line"]]
    with engine.connect() as conn:
        assert conn.scalar(count) > 1
        assert fingerprint(conn) == before

    def no_rebuild(conn, cursor, sql, parameters, context, many):
        assert "INSERT INTO revision_file_spans" not in sql

    event.listen(engine, "before_cursor_execute", no_rebuild)
    try:
        assert window(api, path, row=1)["rows"][0] == "-" * 127 + "\n"
    finally:
        event.remove(engine, "before_cursor_execute", no_rebuild)
    assert api.get(path).content == raw
    assert api.get(rid).json() == original
    assert api.get(rid + "/changes").json() == work


def test_failed_backfill_is_atomic_and_can_retry(api, engine):
    path = file_path(api, upload(api, raw=b"\n" * (BLOCK_BYTES + 20) + RAW))
    with engine.begin() as conn:
        conn.execute(delete(m.RevisionFileSpan))
    writes = 0

    def interrupt(conn, cursor, sql, parameters, context, many):
        nonlocal writes
        if sql.startswith("INSERT INTO revision_file_spans"):
            writes += 1
            if writes == 2:
                raise RuntimeError("failed index write")

    event.listen(engine, "before_cursor_execute", interrupt)
    try:
        assert api.get(path + "/preview?row=1").status_code == 500
    finally:
        event.remove(engine, "before_cursor_execute", interrupt)
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(m.RevisionFileSpan)) == 0
    assert "## DRM1" in "".join(window(api, path, line=BLOCK_BYTES + 21)["rows"])
