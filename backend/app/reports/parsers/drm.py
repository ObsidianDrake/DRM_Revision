import re
from contextlib import closing
from io import BytesIO, TextIOWrapper
from itertools import groupby
from pathlib import PurePosixPath

from .base import ChangeSet, Item, ParseError, Side

HEADER = re.compile(r"##\s*DRM_?([12])\s*:\s*(.+?)\s*\(\s*MD5\s*:\s*([^()]+)\)\s*")
HEADING = re.compile(r"\|?\s*\[(\d+-\d+)\].*")
BORDER = re.compile(r"\+?-{3,}\+?")
REMOVED = re.compile(r"RM\[(\d+)\]\s*(.+)")
SECTIONS = ("1-1", "1-2", "2-1", "2-2")


def report_lines(raw, sources):
    stream = BytesIO(raw) if isinstance(raw, bytes) else raw
    lines = TextIOWrapper(stream, encoding="utf-8-sig", errors="surrogateescape")
    try:
        yield from section_lines(lines, sources)
    finally:
        lines.detach()


def section_lines(lines, sources):
    sections = set()
    current = None
    for line, raw_line in enumerate(lines, 1):
        if re.search(r"[\udc80-\udcff]", raw_line):
            raise ParseError("請提供 UTF-8 編碼的 CPreport", line)
        text = raw_line.strip()
        if not text or BORDER.fullmatch(text):
            continue
        if "\x00" in text:
            raise ParseError("文件含有無效字元", line)
        heading = HEADING.fullmatch(text)
        if heading:
            key = heading[1]
            if key not in SECTIONS or key in sections or (current and key < current):
                raise ParseError("未知、重複或順序錯誤的區段", line)
            current = key
            sections.add(key)
        elif current:
            yield current, line, text
        else:
            match = HEADER.fullmatch(text)
            if not match or match[1] in sources or not match[2].strip() or not match[3].strip():
                raise ParseError("無法辨識 DRM1 / DRM2 路徑與 MD5 標頭", line)
            sources[match[1]] = (match[2].strip(), match[3].strip())
    if len(sources) != 2:
        raise ParseError("缺少 DRM1 或 DRM2 標頭", 1)
    for key in SECTIONS[:2]:
        if key not in sections:
            raise ParseError(f"缺少 [{key}] 規則區段")


def rule_side(line, text):
    # Prefer explicit column spacing to preserve spaces within a rule name.
    parts = re.split(r"(?:\t+| {2,})", text.strip(), maxsplit=1)
    if len(parts) != 2:
        parts = text.strip().split(None, 1)
    if (
        len(parts) != 2
        or parts[0] in ("Old:", "New:")
        or (parts[0].startswith("[") and not parts[0].startswith("[Implicit"))
    ):
        raise ParseError("規則須包含名稱及描述", line)
    if len(parts[0]) > 8192:
        raise ParseError("規則名稱過長", line)
    return Side(name=parts[0], body=parts[1].lstrip(), raw=text, line=line)


def read_changes(lines):
    auto_compared = False
    after_modified = False
    for _, marker, tag in lines:
        if after_modified and tag == "[Auto Compared]":
            auto_compared = True
        after_modified = False
        if tag not in ("[New]", "[Modified]"):
            if auto_compared:
                continue
            raise ParseError("預期 [New] 或 [Modified]", marker)
        auto_compared = False
        if tag == "[New]":
            row = next(lines, None)
            if row is None:
                raise ParseError("缺少規則內容", marker)
            side = rule_side(row[1], row[2])
            yield Item(
                kind="rule", change="new", new=side, implicit=side.name.startswith("[Implicit")
            )
            continue
        pair = []
        for prefix in ("Old:", "New:"):
            row = next(lines, None)
            if row is None or not row[2].startswith(prefix):
                raise ParseError(f"缺少 {prefix} 原文", row[1] if row else marker)
            pair.append(rule_side(row[1], row[2][len(prefix) :].strip()))
        if pair[0].name != pair[1].name:
            raise ParseError("Old 與 New 規則名稱不同", pair[1].line)
        yield Item(
            kind="rule",
            change="modified",
            old=pair[0],
            new=pair[1],
            implicit=pair[1].name.startswith("[Implicit"),
        )
        after_modified = True


def parse_report(raw, items=None):
    if items is None:
        items = []
    sources = {}
    declared = {}
    with closing(report_lines(raw, sources)) as rows:
        for section, lines in groupby(rows, key=lambda row: row[0]):
            if section == "1-1":
                for _, line, text in lines:
                    match = REMOVED.fullmatch(text)
                    if not match:
                        raise ParseError("移除規則須以 RM[編號] 開頭", line)
                    side = rule_side(line, match[2])
                    items.append(
                        Item(
                            kind="rule",
                            change="removed",
                            old=side,
                            implicit=side.name.startswith("[Implicit"),
                        )
                    )
            elif section == "1-2":
                items.extend(read_changes(lines))
            elif section == "2-2":
                read_summary(lines, declared)
    inputs = []
    for path, checksum in (sources["1"], sources["2"]):
        inputs.append(dict(file=PurePosixPath(path.replace(chr(92), "/")).name, md5=checksum))
    result = ChangeSet(
        "cpreport-1",
        inputs[0]["file"],
        inputs[1]["file"],
        items,
        {"inputs": inputs, "declared": declared},
    )
    if any(declared[k] != result.counts[k] for k in declared):
        result.incomplete = True
        result.warnings.append("節錄報告的摘要與實際異動筆數不同，僅計入檔案中列出的項目。")
    return result


def read_summary(lines, declared):
    for _, line, text in lines:
        match = re.match(
            r"Total\s+([0-9,]{1,16})\s+rules?\s+(?:are\s+)?(newly added|removed|modified)\b",
            text,
            re.I,
        )
        if match:
            category = match[2].lower().split()[0]
            category = "new" if category == "newly" else category
            if category in declared or not match[1].replace(",", "").isdigit():
                raise ParseError("摘要數量重複或無效", line)
            declared[category] = int(match[1].replace(",", ""))
