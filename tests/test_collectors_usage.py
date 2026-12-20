"""Collection of the usage.

A cluster without the metrics API has no usage: ``available=false`` and
no item. The absence is never turned into a zero.
"""

from __future__ import annotations

from cloudpilot_cluster_agent.collectors import collect_usage_nodes, collect_usage_pods


def kib(value: int) -> int:
    """The bytes of a quantity expressed in KiB."""
    return value * 1024


def test_the_usage_of_the_nodes_is_collected(eks_cluster) -> None:
    data = collect_usage_nodes(eks_cluster)

    assert data["available"] is True
    assert data["items"] == [
        {
            "name": "ip-10-0-1-10",
            "namespace": None,
            "node": "ip-10-0-1-10",
            "cpu_usage_m": 1200.0,
            "memory_usage_b": kib(2147483648),
        }
    ]


def test_the_usage_of_the_pods_is_collected(eks_cluster) -> None:
    data = collect_usage_pods(eks_cluster)

    assert data["available"] is True
    assert data["items"][0]["namespace"] == "prod"
    assert data["items"][0]["node"] == "ip-10-0-1-10"
    assert data["items"][0]["cpu_usage_m"] == 50.0
    assert data["items"][0]["memory_usage_b"] == kib(104857600)


def test_the_usage_of_a_pod_is_the_sum_of_the_usage_of_its_containers(eks_cluster) -> None:
    data = collect_usage_pods(eks_cluster)

    worker = next(item for item in data["items"] if item["name"] == "worker-0")
    assert worker["namespace"] == "batch"
    assert worker["cpu_usage_m"] == 150.0
    assert worker["memory_usage_b"] == 80 * 1024 * 1024


def test_a_cluster_without_the_metrics_api_has_no_usage(bare_cluster) -> None:
    for data in (collect_usage_nodes(bare_cluster), collect_usage_pods(bare_cluster)):
        assert data["available"] is False
        assert data["items"] == []
