"""Resolution of the node pool and the capacity type of a node.

The rule is **copied** from the CloudPilot backend, module
``pool_resolver`` (the reader of the cluster), so the agent does not
depend on the backend tree. The origin is cited here on purpose: the
precedence is a product decision (a wrong pool contaminates the cost
attribution of the whole cluster) and the parity is pinned by the test
suite (``tests/test_pools.py``).

Only **pure** logic was copied - no import, no I/O, no backend state.
"""

from __future__ import annotations

from collections.abc import Mapping

#: Label that identifies the node pool, in precedence order, with its source.
NODE_POOL_LABEL_PRECEDENCE: tuple[tuple[str, str], ...] = (
    ("karpenter.sh/nodepool", "karpenter"),
    ("eks.amazonaws.com/nodegroup", "eks_nodegroup"),
    ("cloud.google.com/gke-nodepool", "gke_nodepool"),
    ("kubernetes.azure.com/agentpool", "aks_agentpool"),
)

#: Label that marks a Fargate node.
FARGENT_COMPUTE_LABEL = "eks.amazonaws.com/compute-type"
FARGENT_COMPUTE_VALUE = "fargate"
FARGENT_POOL_NAME = "fargate"
FARGENT_POOL_SOURCE = "fargate"

#: Canonical capacity types.
CAPACITY_ON_DEMAND = "on_demand"
CAPACITY_SPOT = "spot"
CAPACITY_RESERVED = "reserved"

#: Label that identifies the capacity type, in precedence order.
CAPACITY_LABEL_PRECEDENCE: tuple[str, ...] = (
    "karpenter.sh/capacity-type",
    "eks.amazonaws.com/capacityType",
    "cloud.google.com/gke-spot",
    "cloud.google.com/gke-preemptible",
    "kubernetes.azure.com/scalesetpriority",
)


def _label_value(labels: Mapping[str, str] | None, key: str) -> str | None:
    """The value of a label, or ``None`` when it is absent or empty."""
    if not labels:
        return None
    value = labels.get(key)
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def resolve_node_pool(labels: Mapping[str, str] | None) -> tuple[str | None, str | None]:
    """Resolve ``(node_pool, pool_source)`` from the labels of a node.

    Returns ``(None, None)`` when no label of the precedence list matches:
    a synthetic "unknown" bucket is never produced, because a wrong bucket
    is worse than an absent one.
    """
    for label_key, source in NODE_POOL_LABEL_PRECEDENCE:
        value = _label_value(labels, label_key)
        if value:
            return value, source

    compute_type = _label_value(labels, FARGENT_COMPUTE_LABEL)
    if compute_type and compute_type.lower() == FARGENT_COMPUTE_VALUE:
        return FARGENT_POOL_NAME, FARGENT_POOL_SOURCE

    return None, None


def _capacity_from_karpenter(value: str) -> str | None:
    normalized = value.strip().lower().replace("_", "-")
    if normalized == "spot":
        return CAPACITY_SPOT
    if normalized in {"on-demand", "on-demand-capacity"}:
        return CAPACITY_ON_DEMAND
    return None


def _capacity_from_eks(value: str) -> str | None:
    normalized = value.strip().upper().replace("-", "_")
    if normalized == "SPOT":
        return CAPACITY_SPOT
    if normalized == "ON_DEMAND":
        return CAPACITY_ON_DEMAND
    return None


def _capacity_from_boolean(value: str) -> str | None:
    return CAPACITY_SPOT if value.strip().lower() == "true" else None


def _capacity_from_scalesetpriority(value: str) -> str | None:
    return CAPACITY_SPOT if value.strip().lower() == "spot" else None


def resolve_capacity_type(labels: Mapping[str, str] | None) -> str | None:
    """Resolve the canonical capacity type from the labels of a node.

    Returns ``None`` when no label of the precedence list matches.
    """
    karpenter = _label_value(labels, "karpenter.sh/capacity-type")
    if karpenter:
        resolved = _capacity_from_karpenter(karpenter)
        if resolved:
            return resolved

    eks = _label_value(labels, "eks.amazonaws.com/capacityType")
    if eks:
        resolved = _capacity_from_eks(eks)
        if resolved:
            return resolved

    for key in ("cloud.google.com/gke-spot", "cloud.google.com/gke-preemptible"):
        value = _label_value(labels, key)
        if value:
            resolved = _capacity_from_boolean(value)
            if resolved:
                return resolved

    priority = _label_value(labels, "kubernetes.azure.com/scalesetpriority")
    if priority:
        resolved = _capacity_from_scalesetpriority(priority)
        if resolved:
            return resolved

    return None


__all__ = [
    "CAPACITY_LABEL_PRECEDENCE",
    "CAPACITY_ON_DEMAND",
    "CAPACITY_RESERVED",
    "CAPACITY_SPOT",
    "FARGENT_COMPUTE_LABEL",
    "FARGENT_COMPUTE_VALUE",
    "FARGENT_POOL_NAME",
    "FARGENT_POOL_SOURCE",
    "NODE_POOL_LABEL_PRECEDENCE",
    "resolve_capacity_type",
    "resolve_node_pool",
]
