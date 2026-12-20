"""The bounded queue of the agent."""

from __future__ import annotations

from cloudpilot_cluster_agent.queue import BoundedQueue


def test_the_queue_keeps_the_items_of_every_kind() -> None:
    queue = BoundedQueue(max_items=2)

    queue.put("nodes", {"n": 1})
    queue.put("pods", {"n": 2})

    assert len(queue) == 2
    assert queue.dropped == 0


def test_the_queue_drops_the_oldest_item_of_the_kind() -> None:
    queue = BoundedQueue(max_items=2)

    queue.put("nodes", {"n": 1})
    queue.put("nodes", {"n": 2})
    queue.put("nodes", {"n": 3})

    assert queue.dropped == 1
    assert [payload["n"] for _, payload in queue.drain()] == [2, 3]


def test_the_drop_is_reported_per_kind() -> None:
    queue = BoundedQueue(max_items=1)

    queue.put("nodes", {"n": 1})
    queue.put("nodes", {"n": 2})
    queue.put("pods", {"n": 3})

    assert queue.dropped == 1
    assert queue.dropped_by_kind == {"nodes": 1}


def test_draining_empties_the_queue() -> None:
    queue = BoundedQueue(max_items=2)

    queue.put("nodes", {"n": 1})

    assert len(queue.drain()) == 1
    assert len(queue) == 0
