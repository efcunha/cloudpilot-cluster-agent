"""The bounded queue of the agent.

The queue lives in memory and is bounded **per kind**: when a kind is
full, the oldest payload of that kind is dropped and the drop is counted,
so the heartbeat can report how much was lost instead of growing without
limit.
"""

from __future__ import annotations

from collections import deque
from typing import Any


class BoundedQueue:
    """A queue of payloads, bounded per kind."""

    def __init__(self, max_items: int = 100) -> None:
        self._max_items = max_items
        self._items: dict[str, deque[dict[str, Any]]] = {}
        self._dropped = 0
        self._dropped_by_kind: dict[str, int] = {}

    def put(self, kind: str, payload: dict[str, Any]) -> None:
        """Queue a payload, dropping the oldest one of the kind when full."""
        bucket = self._items.setdefault(kind, deque())
        if len(bucket) >= self._max_items:
            bucket.popleft()
            self._dropped += 1
            self._dropped_by_kind[kind] = self._dropped_by_kind.get(kind, 0) + 1
        bucket.append(payload)

    def drain(self) -> list[tuple[str, dict[str, Any]]]:
        """Every queued payload, and an empty queue afterwards."""
        drained: list[tuple[str, dict[str, Any]]] = []
        for kind, bucket in self._items.items():
            while bucket:
                drained.append((kind, bucket.popleft()))
        return drained

    def __len__(self) -> int:
        return sum(len(bucket) for bucket in self._items.values())

    @property
    def dropped(self) -> int:
        """How many payloads were dropped."""
        return self._dropped

    @property
    def dropped_by_kind(self) -> dict[str, int]:
        """How many payloads were dropped, per kind."""
        return dict(self._dropped_by_kind)


__all__ = ["BoundedQueue"]
