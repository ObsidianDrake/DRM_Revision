"""Page through stored report text without parsing or changing the original."""

from codecs import utf_8_decode

from app.core.errors import Problem
from app.database.files import read_window

from .catalog import get_revision

PAGE_BYTES = 64 * 1024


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
    try:
        text, consumed = utf_8_decode(raw, "strict", final)
    except UnicodeDecodeError:
        raise Problem(422, "preview_unavailable", "無法以 UTF-8 預覽，請下載原檔檢視。") from None
    if "\x00" in text:
        raise Problem(422, "preview_unavailable", "此檔案不支援文字預覽，請下載原檔檢視。")
    return dict(text=text, next_offset=None if final else offset + consumed)
