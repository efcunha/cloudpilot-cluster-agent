"""Collection of the pods, the namespaces, the VPA and the add-ons."""

from __future__ import annotations

from cloudpilot_cluster_agent.collectors import (
    collect_addons,
    collect_namespaces,
    collect_pods,
    collect_vpa,
)


def test_the_pods_carry_their_workload_and_only_the_allowlisted_labels(eks_cluster) -> None:
    items = {item["name"]: item for item in collect_pods(eks_cluster)["items"]}

    api = items["api-7d9f-abc"]
    assert api["namespace"] == "prod"
    assert api["workload_kind"] == "ReplicaSet"
    assert api["workload_name"] == "api-7d9f"
    assert api["node"] == "ip-10-0-1-10"
    assert api["phase"] == "Running"
    assert api["labels"] == {"app.kubernetes.io/name": "api"}
    assert api["containers"] == [
        {
            "name": "api",
            "cpu_request_m": 250.0,
            "cpu_limit_m": 1000.0,
            "memory_request_b": 268435456,
            "memory_limit_b": 536870912,
        }
    ]

    worker = items["worker-0"]
    assert worker["workload_kind"] is None
    assert worker["node"] is None
    assert worker["labels"] == {}


def test_the_namespaces_are_collected(eks_cluster) -> None:
    items = {item["name"]: item for item in collect_namespaces(eks_cluster)["items"]}

    assert items["prod"]["phase"] == "Active"
    assert items["goldilocks"]["phase"] == "Active"


def test_the_vpa_recommendation_is_collected(eks_cluster) -> None:
    items = collect_vpa(eks_cluster)["items"]

    assert items[0]["namespace"] == "prod"
    assert items[0]["target_kind"] == "Deployment"
    assert items[0]["target_name"] == "api"
    assert items[0]["lower_recommendation"] == 200.0
    assert items[0]["upper_recommendation"] == 800.0
    assert items[0]["unit"] == "cpu"


def test_the_addons_are_detected(eks_cluster) -> None:
    items = {item["name"]: item for item in collect_addons(eks_cluster)["items"]}

    assert "vpa" in items
    assert "karpenter" in items
    assert "goldilocks" in items
    assert "metrics-server" in items
    assert items["vpa"]["status"] == "installed"
    assert items["vpa"]["api_versions"] == {"VerticalPodAutoscaler": "autoscaling.k8s.io/v1"}
    assert items["karpenter"]["api_versions"] == {
        "NodePool": "karpenter.sh/v1",
        "NodeClaim": "karpenter.sh/v1",
    }
    assert items["metrics-server"]["api_versions"] == {
        "NodeMetrics": "metrics.k8s.io/v1beta1",
        "PodMetrics": "metrics.k8s.io/v1beta1",
    }
    assert items["goldilocks"]["api_versions"] == {}


def test_an_addon_without_its_kinds_is_not_reported(eks_cluster, monkeypatch) -> None:
    """A group that does not serve the kinds of the add-on does not prove it."""
    monkeypatch.setattr(eks_cluster, "api_resource_kinds", lambda group, version: ())

    items = {item["name"]: item for item in collect_addons(eks_cluster)["items"]}

    assert "vpa" not in items
    assert "karpenter" not in items
    assert "metrics-server" not in items


def test_a_cluster_without_the_addons_reports_only_what_it_serves(bare_cluster) -> None:
    items = {item["name"]: item for item in collect_addons(bare_cluster)["items"]}

    assert "vpa" not in items
    assert "karpenter" not in items
    assert "metrics-server" not in items
    assert "goldilocks" in items
