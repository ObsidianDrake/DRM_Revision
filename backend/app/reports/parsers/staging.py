"""Replay validated items in batches without holding a full report in memory."""

from collections import Counter
from typing import BinaryIO, Iterable

from .base import Item


class StagedItems:
    def __init__(self, stream: BinaryIO):
        self.stream = stream
        self.counts = Counter()

    def append(self, item: Item):
        self.stream.write(item.model_dump_json(exclude_none=True).encode() + b"\n")
        self.counts[item.change] += 1

    def extend(self, items: Iterable[Item]):
        for item in items:
            self.append(item)

    def __len__(self):
        return sum(self.counts.values())

    def __iter__(self):
        self.stream.seek(0)
        for row in self.stream:
            yield Item.model_validate_json(row)
