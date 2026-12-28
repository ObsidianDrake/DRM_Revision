import pytest
from app.reports.parsers.base import ParseError
from app.reports.parsers.changeset import parse_report

from ..resources import DIFF

RAW = DIFF.read_text()


def parse(source):
    return parse_report(source.encode())


def test_excerpt_and_auto_compared():
    report = parse("\ufeff" + RAW.replace("\n", "\r\n"))
    assert report.state == "incomplete"
    assert report.before == "revision-a.zip" and report.after == "revision-b.zip"
    rows = report.items
    assert [r.change for r in rows] == ["removed"] * 2 + ["new"] * 2 + ["modified"] * 2
    assert rows[0].old.body == "Minimum metal density    >=    20%"
    assert rows[1].name == "VIA.R.5.tDeleted"
    assert rows[3].new.body.startswith("Pad [INTERACT VIA]")
    assert rows[4].old.body.endswith("5.9") and rows[4].new.body.endswith("0.04")
    assert RAW.splitlines()[rows[4].new.line - 1].startswith("New: M3.L.0.T")
    assert parse(RAW.replace("`0.04`", "ignored")).items == rows


def test_optional_sections_and_repeated_rules():
    excerpt = RAW.partition("[Auto Compared]")[0]
    assert parse(excerpt).state == "changes"
    after = parse(excerpt.replace("[New]", "[New]\nTEST\t中文描述\n[New]"))
    assert len(after.items) == 7
    assert [row.new.body for row in after.items if row.name == "TEST"] == ["中文描述"] * 2


@pytest.mark.parametrize(
    "old,new",
    [
        ("RM[1]", "RM[bad]"),
        ("[Modified]", "[Auto Compared]"),
        ("New: M3.L.0.T", "New: different"),
        ("M2.R.19.t    Floating metal is not allowed", "M2.R.19.t"),
        ("[1-1]", "[2-3]"),
        ("## DRM2", "## DRM3"),
    ],
)
def test_invalid_blocks(old, new):
    with pytest.raises(ParseError) as caught:
        parse(RAW.replace(old, new, 1))
    assert caught.value.line


def test_truncated_pair():
    with pytest.raises(ParseError, match="缺少 New"):
        parse(RAW.partition("New: M3.L.0.T")[0])
