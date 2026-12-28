"""Shared intermediate data for report parsers and revision storage."""

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Optional, Union

from pydantic import BaseModel, Field, StrictBool

if TYPE_CHECKING:
    from .staging import StagedItems


class ParseError(Exception):
    def __init__(self, reason: str, line: Optional[int] = None):
        super().__init__(reason)
        self.line = line


class Side(BaseModel):
    name: str = Field(min_length=1, max_length=8192)
    body: Optional[str] = None
    des: Optional[str] = None
    op: Optional[str] = None
    value: Optional[str] = None
    raw: Optional[str] = None
    line: Optional[int] = None


class Item(BaseModel):
    kind: Literal["rule", "der", "mtsk"]
    change: Literal["new", "modified", "removed"]
    old: Optional[Side] = None
    new: Optional[Side] = None
    implicit: Optional[StrictBool] = None
    rule_index: Optional[int] = None

    @property
    def name(self):
        return (self.new or self.old).name


@dataclass
class ChangeSet:
    parser: str
    before: Optional[str]
    after: Optional[str]
    items: Union[list[Item], "StagedItems"]
    metadata: dict
    warnings: list[str] = field(default_factory=list)
    incomplete: bool = False
    document: Optional[str] = None

    @property
    def counts(self):
        counts = (
            Counter(i.change for i in self.items)
            if isinstance(self.items, list)
            else self.items.counts
        )
        return {name: counts[name] for name in ("new", "modified", "removed")}

    @property
    def state(self):
        if self.incomplete:
            return "incomplete"
        return "changes" if self.items else "empty"
