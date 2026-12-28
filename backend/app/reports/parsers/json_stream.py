"""Read top-level metadata and yield one rules array element at a time."""

import json
from codecs import BOM_UTF8
from io import BytesIO

import ijson
from ijson.common import ObjectBuilder

from .base import ParseError


def value(events, first):
    builder = ObjectBuilder()
    event, token = first
    depth = 0
    while True:
        builder.event(event, token)
        if event in ("start_map", "start_array"):
            depth += 1
        elif event in ("end_map", "end_array"):
            depth -= 1
        if not depth:
            return builder.value
        event, token = next(events)


def syntax_error(stream):
    # Recover precise source coordinates for small malformed inputs only.
    stream.seek(0)
    raw = stream.read(1024 * 1024 + 1)
    if len(raw) <= 1024 * 1024:
        try:
            json.loads(raw.decode("utf-8-sig"))
        except UnicodeDecodeError as exc:
            return ParseError("請提供 UTF-8 編碼的 JSON", raw[: exc.start].count(b"\n") + 1)
        except json.JSONDecodeError as exc:
            return ParseError(f"JSON 語法錯誤，請檢查第 {exc.colno} 欄", exc.lineno)
        except (ValueError, RecursionError):
            pass
    return ParseError("JSON 語法或 UTF-8 編碼錯誤，請檢查檔案內容")


def stream_rules(raw, metadata):
    stream = BytesIO(raw) if isinstance(raw, bytes) else raw
    if stream.read(len(BOM_UTF8)) != BOM_UTF8:
        stream.seek(0)
    try:
        events = ijson.basic_parse(stream)
        if next(events)[0] != "start_map":
            raise ParseError("JSON 的根物件格式錯誤")
        for event, key in events:
            if event == "end_map":
                break
            if event != "map_key" or key in metadata:
                raise ParseError("JSON 根物件欄位重複或格式錯誤")
            first = next(events)
            if key == "rules":
                if first[0] != "start_array":
                    raise ParseError("JSON 的 rules 格式錯誤")
                metadata[key] = []
                for entry in events:
                    if entry[0] == "end_array":
                        break
                    yield value(events, entry)
            else:
                metadata[key] = value(events, first)
        if next(events, None) is not None:
            raise ParseError("JSON 結尾有多餘資料")
    except (ijson.JSONError, StopIteration, ValueError, OverflowError, RecursionError):
        raise syntax_error(stream) from None
