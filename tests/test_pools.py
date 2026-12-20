"""Parity of the node pool and capacity type resolution.

The rule is copied from the CloudPilot backend (the ``pool_resolver``
module) so the agent does not depend on the backend tree; the parity test
below pins the copied rule against the same fixtures.
"""

from __future__ import annotations

from cloudpilot_cluster_agent.pools import (
    CAPACITY_ON_DEMAND,
    CAPACITY_SPOT,
    resolve_capacity_type,
    resolve_node_pool,
)


def test_karpenter_label_wins_over_the_other_providers() -> None:
    labels = {
        "karpenter.sh/nodepool": "default",
        "eks.amazonaws.com/nodegroup": "ng-1",
        "cloud.google.com/gke-nodepool": "gke-pool",
        "kubernetes.azure.com/agentpool": "aks-pool",
    }

    assert resolve_node_pool(labels) == ("default", "karpenter")


def test_eks_nodegroup_is_the_pool_of_an_eks_node() -> None:
    assert resolve_node_pool({"eks.amazonaws.com/nodegroup": "ng-1"}) == (
        "ng-1",
        "eks_nodegroup",
    )


def test_gke_nodepool_is_the_pool_of_a_gke_node() -> None:
    assert resolve_node_pool({"cloud.google.com/gke-nodepool": "gke-pool"}) == (
        "gke-pool",
        "gke_nodepool",
    )


def test_aks_agentpool_is_the_pool_of_an_aks_node() -> None:
    assert resolve_node_pool({"kubernetes.azure.com/agentpool": "aks-pool"}) == (
        "aks-pool",
        "aks_agentpool",
    )


def test_fargate_is_a_pool_of_its_own() -> None:
    assert resolve_node_pool({"eks.amazonaws.com/compute-type": "fargate"}) == (
        "fargate",
        "fargate",
    )


def test_a_node_without_a_known_label_has_no_pool() -> None:
    assert resolve_node_pool({"kubernetes.io/arch": "amd64"}) == (None, None)
    assert resolve_node_pool(None) == (None, None)


def test_capacity_type_of_the_karpenter_label() -> None:
    assert resolve_capacity_type({"karpenter.sh/capacity-type": "spot"}) == CAPACITY_SPOT
    assert (
        resolve_capacity_type({"karpenter.sh/capacity-type": "on-demand"})
        == CAPACITY_ON_DEMAND
    )


def test_capacity_type_of_the_eks_label() -> None:
    assert resolve_capacity_type({"eks.amazonaws.com/capacityType": "SPOT"}) == CAPACITY_SPOT
    assert (
        resolve_capacity_type({"eks.amazonaws.com/capacityType": "ON_DEMAND"})
        == CAPACITY_ON_DEMAND
    )


def test_capacity_type_of_the_gke_and_aks_labels() -> None:
    assert resolve_capacity_type({"cloud.google.com/gke-spot": "true"}) == CAPACITY_SPOT
    assert (
        resolve_capacity_type({"kubernetes.azure.com/scalesetpriority": "spot"})
        == CAPACITY_SPOT
    )


def test_an_unknown_label_never_produces_a_capacity_type() -> None:
    assert resolve_capacity_type({"cloud.google.com/gke-spot": "false"}) is None
    assert resolve_capacity_type(None) is None
