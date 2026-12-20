"""Collection of the nodes, per cloud.

The pool source is the acceptance criterion of the matrix: the same rule
runs on the three clouds and the labels of the provider decide.
"""

from __future__ import annotations

from cloudpilot_cluster_agent.collectors import collect_nodes


def kib(value: int) -> int:
    """The bytes of a quantity expressed in KiB."""
    return value * 1024


def test_the_eks_nodes_carry_their_pool_and_their_capacity(eks_cluster) -> None:
    items = {item["name"]: item for item in collect_nodes(eks_cluster)["items"]}

    karpenter = items["ip-10-0-1-10"]
    assert karpenter["pool"] == "default"
    assert karpenter["pool_source"] == "karpenter"
    assert karpenter["capacity_type"] == "spot"
    assert karpenter["instance_type"] == "m6i.large"
    assert karpenter["zone"] == "us-east-1a"
    assert karpenter["arch"] == "amd64"
    assert karpenter["cpu_allocatable_m"] == 3900.0
    assert karpenter["memory_allocatable_b"] == kib(16383816)
    assert karpenter["provider_id"] == "aws:///us-east-1a/i-0aaa"
    assert karpenter["created_at"] == "2026-02-01T10:00:00Z"

    nodegroup = items["ip-10-0-2-20"]
    assert nodegroup["pool"] == "ng-blue"
    assert nodegroup["pool_source"] == "eks_nodegroup"
    assert nodegroup["capacity_type"] == "on_demand"

    fargate = items["fargate-ip-192-168-1-1"]
    assert fargate["pool"] == "fargate"
    assert fargate["pool_source"] == "fargate"
    assert fargate["capacity_type"] is None
    assert fargate["instance_type"] is None


def test_the_aks_nodes_carry_their_pool_and_their_capacity(aks_cluster) -> None:
    items = {item["name"]: item for item in collect_nodes(aks_cluster)["items"]}

    agentpool = items["aks-systempool-1-vmss000000"]
    assert agentpool["pool"] == "systempool"
    assert agentpool["pool_source"] == "aks_agentpool"
    assert agentpool["instance_type"] == "Standard_D4s_v5"
    assert agentpool["zone"] == "eastus-1"

    nap = items["aks-nap-1"]
    assert nap["pool"] == "default"
    assert nap["pool_source"] == "karpenter"
    assert nap["capacity_type"] == "on_demand"


def test_the_gke_nodes_carry_their_pool_and_their_capacity(gke_cluster) -> None:
    items = {item["name"]: item for item in collect_nodes(gke_cluster)["items"]}

    nodepool = items["gke-pool-1-abc123"]
    assert nodepool["pool"] == "gke-pool-1"
    assert nodepool["pool_source"] == "gke_nodepool"
    assert nodepool["capacity_type"] == "spot"
    assert nodepool["instance_type"] == "e2-standard-4"
    assert nodepool["provider_id"] == "gce://my-project/us-central1-a/gke-pool-1-abc123"

    karpenter = items["gke-karpenter-xyz789"]
    assert karpenter["pool"] == "default"
    assert karpenter["pool_source"] == "karpenter"


def test_a_node_without_a_known_label_has_no_pool(bare_cluster) -> None:
    items = collect_nodes(bare_cluster)["items"]

    assert items[0]["pool"] is None
    assert items[0]["pool_source"] is None
