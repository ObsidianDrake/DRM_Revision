"""Compatibility reader for the explicitly marked drm-change-set draft."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .base import ChangeSet, Item, ParseError


class Version(BaseModel):
    label: str = Field(min_length=1, max_length=1024)
    file: Optional[str] = None
    md5: Optional[str] = None


class Exchange(BaseModel):
    model_config = ConfigDict(strict=True)
    format: Literal["drm-change-set"]
    format_version: Literal[1]
    document: str = Field(min_length=1, max_length=1024)
    previous: Version = Field(alias="from")
    to: Version
    counts: dict[str, int]
    items: list[Item]


def parse_draft(payload):
    try:
        data = Exchange.model_validate(payload)
    except ValidationError as err:
        loc = err.errors(include_input=False)[0]["loc"]
        raise ParseError("異動檔格式錯誤，請檢查 " + ".".join(map(str, loc))) from None
    for number, item in enumerate(data.items, 1):
        if (item.old is None) != (item.change == "new") or (item.new is None) != (
            item.change == "removed"
        ):
            raise ParseError(f"第 {number} 筆異動缺少或多出原文")
        for side in (item.old, item.new):
            if side and (
                not side.name.strip() or all(v is None for v in (side.body, side.des, side.raw))
            ):
                raise ParseError(f"第 {number} 筆異動缺少名稱或描述")
        if item.old and item.new and item.old.name != item.new.name:
            raise ParseError(f"第 {number} 筆異動的名稱不同")
    result = ChangeSet(
        "drm-change-set-1",
        data.previous.label,
        data.to.label,
        data.items,
        data.model_dump(by_alias=True, exclude={"items"}),
        document=data.document,
    )
    if any(data.counts.get(k) != n for k, n in result.counts.items()):
        raise ParseError("異動檔宣告筆數與項目不符")
    return result
