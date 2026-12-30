from app.database import models as m
from app.database.files import BLOCK_BYTES
from app.revisions.preview import PAGE_BYTES
from sqlalchemy import delete, update

from .uploads import RAW, params, upload


def file_path(api, result):
    revision = "revisions/" + result["revision_id"]
    file = api.get(revision).json()["files"][0]
    return revision + "/files/" + file["id"]


def test_preview_is_scoped_and_separate_from_download(api):
    first = upload(api)
    path = file_path(api, first)
    response = api.get(path + "/preview")
    assert response.json() == {"text": RAW.decode(), "next_offset": None}
    assert response.headers["cache-control"] == "no-store"
    assert "content-disposition" not in response.headers
    original = api.get(path)
    assert original.content == RAW
    assert original.headers["content-disposition"].startswith("attachment")
    other = upload(api, params(first["project_id"]), RAW + b"\n")
    wrong = "revisions/" + other["revision_id"] + "/files/" + path.split("/")[-1]
    assert api.get(wrong + "/preview").status_code == 404
    for offset in (-1, len(RAW) + 1):
        assert api.get(path + "/preview", params={"offset": offset}).status_code == 422


def test_preview_preserves_lines_and_utf8_across_page_and_storage_boundaries(api):
    prefix = b'{"schema_version":1,"report":"demo","rules":[\r\n'
    prefix += (
        b" " * (PAGE_BYTES // 2) + b'\r\n{"name":"same","rule_type":"SAME","description":{"old":"'
    )
    raw = prefix + ("測試文字" * (BLOCK_BYTES // 10)).encode() + b'"}}]}'
    path = file_path(api, upload(api, {**params(), "filename": "file.json"}, raw))
    offset = 0
    while offset is not None:
        page = api.get(path + "/preview", params={"offset": offset}).json()
        chunk = page["text"].encode()
        assert 0 < len(chunk) <= PAGE_BYTES
        assert raw[offset : offset + len(chunk)] == chunk
        if offset == 0:
            assert chunk.endswith(b"\r\n")
        end = offset + len(chunk)
        offset = page["next_offset"]
        assert offset == (end if end < len(raw) else None)


def test_old_inline_file_and_non_text_attachment(api, engine):
    path = file_path(api, upload(api))
    file_id = int(path.split("/")[-1])

    def replace_inline(raw):
        with engine.begin() as conn:
            conn.execute(delete(m.RevisionFileSpan).where(m.RevisionFileSpan.file_id == file_id))
            conn.execute(
                update(m.RevisionFile)
                .where(m.RevisionFile.id == file_id)
                .values(file_bytes=raw, byte_size=len(raw))
            )

    replace_inline(b" " * BLOCK_BYTES + RAW)
    assert api.get(path + "/preview", params={"offset": BLOCK_BYTES}).json()["text"] == RAW.decode()
    for raw in (b"\xff", b"\x00"):
        replace_inline(raw)
        response = api.get(path + "/preview")
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "preview_unavailable"
        assert api.get(path + "/preview?row=1").status_code == 422
        assert api.get(path).content == raw
