"""Collection of the ComputeClass objects of GKE."""

from __future__ import annotations

from cloudpilot_cluster_agent.collectors import collect_compute_classes


def test_the_gke_cluster_reports_the_compute_class_objects(gke_cluster) -> None:
    data = collect_compute_classes(gke_cluster)

    assert [item["name"] for item in data["items"]] == ["spot", "ondemand"]
    for item in data["items"]:
        # The GKE publishes no field that says which one is the default.
        assert item["default"] is None


def test_a_cluster_without_the_group_is_empty(eks_cluster, bare_cluster) -> None:
    for cluster in (eks_cluster, bare_cluster):
        assert collect_compute_classes(cluster) == {"items": []}
