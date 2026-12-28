"""Validate the uploaded source before creating a revision."""

from .base import ParseError
from .drm import parse_report
from .json_report import parse_exchange


def parse(filename, raw, items=None):
    if (
        not raw
        or not filename.strip()
        or len(filename) > 255
        or any(c in filename for c in ("/", chr(92), "\x00", "\n", "\r"))
    ):
        raise ParseError("請選擇一份有效的非空白檔案")
    if filename.lower().endswith(".cpreport"):
        result = parse_report(raw, items)
    elif filename.lower().endswith(".json"):
        result = parse_exchange(raw, items)
    else:
        raise ParseError("僅支援 .CPreport 或 JSON 異動檔")
    if not result.items:
        result.warnings.append("本次沒有異動項目，保留版本及原檔，不建立待辦。")
    if result.before and result.before == result.after:
        result.warnings.append("前後版本名稱相同，請確認輸入來源。")
    return result
