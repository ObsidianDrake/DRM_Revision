import json

import pytest
from app.reports.parsers.base import ParseError
from app.reports.parsers.changeset import parse

from ..resources import ROOT

SAMPLE = (ROOT / "samples/DRM.Reports.json").read_bytes()


def read(data):
    return parse("report.json", json.dumps(data, ensure_ascii=False).encode())


def test_rule_types_and_versions():
    parsed = parse("report.JSON", b"\xef\xbb\xbf" + SAMPLE)
    assert (parsed.before, parsed.after) == ("DR_001_0426", "DR_001_0503")
    assert parsed.counts == {"new": 1, "modified": 2, "removed": 1}
    assert [r.change for r in parsed.items] == ["modified", "new", "removed", "modified"]
    modified, new, removed, mask = parsed.items
    assert modified.old.body == "M1 minimum space 0.1"
    assert modified.new.body == "M1 minimum space 0.2"
    assert new.old is None and new.new.body == "M2 minimum space 0.2"
    assert removed.new is None and removed.old.body == "M3 minimum width 0.1"
    assert mask.kind == "mtsk" and mask.name == "[MTSK]M4.S.1"
    assert "rules" not in parsed.metadata


def test_paths_are_opaque_and_names_do_not_collapse():
    data = json.loads(SAMPLE)
    data["report"] = r"Z:\reports\A_vs_B.CPreport_2"
    data["reports"] = {"der": "/path/not/mounted/蝕刻.CPreport_2", "extra": "../local.CPreport"}
    data["rules"] = [data["rules"][4], data["rules"][0], data["rules"][0]]
    data["rules"][1]["description"]["new"] = "中文\n  0.1 <= 0.2\n"
    parsed = read(data)
    assert parsed.metadata["report"] == data["report"]
    assert parsed.metadata["reports"] == data["reports"]
    assert (parsed.before, parsed.after) == ("A", "B")
    assert [r.rule_index for r in parsed.items] == [1, 2]
    assert all(r.new.body == "中文\n  0.1 <= 0.2\n" for r in parsed.items)


def test_primary_report_only_and_no_invented_versions():
    parsed = read({"schema_version": 1, "report": "/offline/file.CPreport", "rules": []})
    assert parsed.metadata["reports"] == {}
    assert parsed.document == "file.CPreport"
    assert parsed.before is parsed.after is None
    assert parsed.state == "empty" and len(parsed.warnings) == 1


def test_rule_prefixes_are_preserved_and_independent_of_report_paths():
    names = ["[DER]A", "[IMPLICIT_DER]B", "[Implicit Rule]C", "D"]
    data = json.loads(SAMPLE)
    data["rules"] = [dict(data["rules"][1], name=name) for name in names]
    changes = read(data).items
    assert [r.name for r in changes] == names
    assert [r.kind for r in changes] == ["der", "der", "rule", "rule"]
    assert [r.implicit for r in changes] == [False, True, True, False]


@pytest.mark.parametrize(
    "field, value",
    [
        ("schema_version", 2),
        ("schema_version", True),
        ("schema_version", "1"),
        ("report", " "),
        ("reports", {"der": 100}),
        ("reports", ["file"]),
        ("rules", {}),
    ],
)
def test_invalid_schema(field, value):
    data = json.loads(SAMPLE)
    data[field] = value
    with pytest.raises(ParseError, match=field):
        read(data)


@pytest.mark.parametrize(
    "index, field, value",
    [
        (0, "rule_type", "unrecognized"),
        (0, "name", " "),
        (0, "description", {"old": "a", "new": None}),
        (0, "description", {"old": 5, "new": "b"}),
        (1, "description", {"old": "a", "new": "b"}),
        (2, "description", {"old": None, "new": "b"}),
    ],
)
def test_invalid_rule_is_located(index, field, value):
    data = json.loads(SAMPLE)
    data["rules"][index][field] = value
    with pytest.raises(ParseError) as error:
        read(data)
    assert f"rules[{index}]" in str(error.value)
    assert field in str(error.value)


def test_syntax_error_includes_line():
    with pytest.raises(ParseError) as error:
        parse("rules.json", b'{\n "schema_version":1,\n}')
    assert error.value.line == 3
