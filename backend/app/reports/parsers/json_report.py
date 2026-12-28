"""Read schema v1 rules directly. Report paths are opaque references, never file inputs."""

import re
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .base import ChangeSet, Item, ParseError, Side
from .exchange import parse_draft
from .json_stream import stream_rules

CHANGE_TYPES = {
    "New": ("new", {"new"}),
    "Modified": ("modified", {"old", "new"}),
    "Remove": ("removed", {"old"}),
}
REPORT_NAME = re.compile(r"(.+?)_vs_(.+)\.CPreport(?:_\d+)?", re.I)
KIND_PREFIX = re.compile(r"^\[(?:implicit[ _-]+)?(der|mtsk)\]", re.I)
Text = Annotated[str, Field(min_length=1, max_length=8192, pattern=r"\S")]


class Report(BaseModel):
    model_config = ConfigDict(strict=True)
    schema_version: int = Field(ge=1, le=1)
    report: Text
    reports: dict[Text, Text] = Field(default_factory=dict)
    rules: list


class Description(BaseModel):
    old: Optional[str] = None
    new: Optional[str] = None


class Rule(BaseModel):
    name: Text
    rule_type: Literal["New", "Modified", "Remove", "SAME"]
    description: Optional[Description] = None


def read_rules(rows):
    for index, row in enumerate(rows):
        try:
            rule = Rule.model_validate(row)
        except ValidationError as exc:
            field = ".".join(map(str, exc.errors(include_input=False)[0]["loc"]))
            raise ParseError(f"rules[{index}] 的 {field or 'Rule'} 格式錯誤") from None
        if rule.rule_type == "SAME":
            continue

        description = rule.description
        if description is None:
            raise ParseError(f"rules[{index}] 缺少 description")
        change, required = CHANGE_TYPES[rule.rule_type]
        sides = {}
        for key, body in (("old", description.old), ("new", description.new)):
            if key in required and body is None:
                raise ParseError(f"rules[{index}].description.{key} 必須是文字")
            if key not in required and body is not None:
                raise ParseError(f"rules[{index}].description.{key} 應為 null")
            if body is not None:
                sides[key] = Side(name=rule.name, body=body)

        prefix = KIND_PREFIX.match(rule.name)
        yield Item(
            kind=prefix[1].lower() if prefix else "rule",
            implicit=rule.name.lower().startswith("[implicit"),
            change=change,
            rule_index=index,
            **sides,
        )


def parse_exchange(raw, items=None) -> ChangeSet:
    payload = {}
    if items is None:
        items = []
    items.extend(read_rules(stream_rules(raw, payload)))

    if "schema_version" not in payload and payload.get("format") == "drm-change-set":
        return parse_draft(payload)
    try:
        data = Report.model_validate(payload)
    except ValidationError as exc:
        field = ".".join(map(str, exc.errors(include_input=False)[0]["loc"]))
        if field == "schema_version":
            raise ParseError("JSON 的 schema_version 必須是整數 1") from None
        raise ParseError(f"JSON 的 {field or '根物件'} 格式錯誤") from None

    filename = re.split(r"[/\\]", data.report)[-1]
    labels = REPORT_NAME.fullmatch(filename)
    return ChangeSet(
        parser="cpreport-json-1",
        before=labels[1] if labels else None,
        after=labels[2] if labels else None,
        items=items,
        metadata={
            "schema_version": data.schema_version,
            "report": data.report,
            "reports": data.reports,
        },
        document=filename,
    )
