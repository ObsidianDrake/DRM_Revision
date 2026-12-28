import hashlib

import pytest
from app.database import models as m
from app.database.files import BLOCK_BYTES
from sqlalchemy import func, select

from .uploads import RAW, params, upload


def large_json():
    same = b'{"name":"S","rule_type":"SAME","description":{"old":"' + b"a" * 2048 + b'"}},'
    return (
        b'{"rules":['
        + same * 8500
        + b'{"name":"N","rule_type":"New","description":{"new":"first"}}],'
        + b'"schema_version":1,"report":"a_vs_b.CPreport"}'
    )


@pytest.mark.parametrize("kind", ["CPreport", "json"])
def test_large_original_round_trip(api, engine, tmp_path, kind):
    config = api.app.state.config
    config.storage_dir = tmp_path / "uploads"
    assert not config.upload_limit_bytes
    if kind == "json":
        raw = large_json()
        assert len(raw) > 16 * 1024 * 1024
    else:
        raw = RAW + (b"\n" + b"-" * 1024) * 5500
    assert len(raw) > 5 * 1024 * 1024
    result = upload(api, {**params(), "filename": "test." + kind}, raw)
    rid = result["revision_id"]
    info = api.get(f"revisions/{rid}").json()
    assert len(info["files"]) == 1
    file = info["files"][0]
    assert file["size"] == len(raw)
    response = api.get(f"revisions/{rid}/files/{file['id']}")
    assert int(response.headers["Content-Length"]) == len(raw)
    assert response.content == raw
    assert not list(config.storage_dir.iterdir())
    with engine.connect() as conn:
        assert conn.scalar(select(m.RevisionFile.sha256)) == hashlib.sha256(raw).digest()
        assert (
            conn.scalar(select(func.count()).select_from(m.RevisionFileChunk))
            == (len(raw) - 1) // BLOCK_BYTES
        )
    if kind == "json":
        page = api.get(f"revisions/{rid}/changes").json()
        assert page["total"] == 1 and page["items"][0]["name"] == "N"
        item = page["items"][0]["id"]
        assert api.get(f"revisions/{rid}/changes/{item}").json()["location"] == {"rule_index": 8500}


def test_direct_import_only_and_optional_operator_limit(api, tmp_path):
    api.app.state.config.storage_dir = tmp_path / "uploads"
    assert api.post("imports/preview", params=params(), content=RAW).status_code in (404, 405)
    assert api.post("imports", params=params(), content=b"").status_code == 422
    api.app.state.config.upload_limit_bytes = 128
    assert api.post("imports", params=params(), content=RAW).status_code == 413
    assert not list(api.app.state.config.storage_dir.iterdir())
    assert api.get("nodes").json()["nodes"][0]["projects"] == []
    api.app.state.config.upload_limit_bytes = 0
    assert not upload(api)["duplicate"]


def test_upgrade_preserves_inline_original(api, engine):
    from alembic import command
    from app.database.schema import configuration, upgrade

    rid = upload(api)["revision_id"]
    file_id = api.get(f"revisions/{rid}").json()["files"][0]["id"]
    with engine.begin() as conn:
        command.downgrade(configuration(conn), "rev_0001")
    upgrade(engine)
    assert api.get(f"revisions/{rid}/files/{file_id}").content == RAW
