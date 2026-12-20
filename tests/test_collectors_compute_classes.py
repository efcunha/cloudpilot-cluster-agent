"""Collection of the ComputeClass objects of GKE."""

from __future__ import annotations

from cloudpilot_cluster_agent.collectors import collect_compute_classes


def test_the_gke_cluster_counts_the_compute_class_objects(gke_cluster) -> None:
    data = collect_compute_classes(gke_cluster)

    assert data["installed"] is True
    assert data["count"] == 2
    assert [item["name"] for item in data["items"]] == ["spot", "ondemand"]


def test_a_cluster_without_the_group_is_empty_and_not_installed(eks_cluster, bare_cluster) -> None:
    for cluster in (eks_cluster, bare_cluster):
        data = collect_compute_classes(cluster)
        assert data["installed"] is False
        assert data["count"] == 0
        assert data["items"] == []
