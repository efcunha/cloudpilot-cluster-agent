"""Collection of the Karpenter objects, per cloud.

A CRD that the cluster does not serve is an empty list and
``installed=false`` - never an error.
"""

from __future__ import annotations

from cloudpilot_cluster_agent.collectors import collect_karpenter


def test_the_eks_cluster_reports_every_karpenter_object(eks_cluster) -> None:
    data = collect_karpenter(eks_cluster)
    items = {(item["kind"], item["name"]): item for item in data["items"]}

    assert data["installed"] is True
    assert ("NodePool", "default") in items
    assert ("NodeClaim", "default-abc12") in items
    assert ("NodeClass", "default") in items
    assert ("NodeClass", "auto-mode") in items

    nodepool = items[("NodePool", "default")]
    assert nodepool["capacity_type"] == "spot"
    assert nodepool["instance_types"] == ["m6i.large", "m6i.xlarge"]
    assert nodepool["zones"] == ["us-east-1a", "us-east-1b"]

    nodeclaim = items[("NodeClaim", "default-abc12")]
    assert nodeclaim["capacity_type"] == "spot"
    assert nodeclaim["ready"] == 1

    ec2 = items[("NodeClass", "default")]
    assert ec2["instance_types"] == ["m6i.large", "m6i.xlarge"]

    auto_mode = items[("NodeClass", "auto-mode")]
    assert auto_mode["instance_types"] == ["m7i.large"]


def test_the_aks_cluster_reports_the_aks_node_class(aks_cluster) -> None:
    data = collect_karpenter(aks_cluster)
    items = {(item["kind"], item["name"]): item for item in data["items"]}

    assert data["installed"] is True
    assert items[("NodeClass", "default")]["instance_types"] == [
        "Standard_D8s_v5",
        "Standard_D4s_v5",
    ]


def test_the_gke_cluster_reports_the_gce_node_class(gke_cluster) -> None:
    data = collect_karpenter(gke_cluster)
    items = {(item["kind"], item["name"]): item for item in data["items"]}

    assert data["installed"] is True
    assert items[("NodeClass", "default")]["instance_types"] == [
        "n2-standard-4",
        "n2-standard-8",
    ]


def test_a_cluster_without_karpenter_is_empty_and_not_installed(bare_cluster) -> None:
    data = collect_karpenter(bare_cluster)

    assert data["installed"] is False
    assert data["items"] == []
