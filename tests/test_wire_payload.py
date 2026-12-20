"""The payload of every kind, checked against the vendored wire contract.

The contract is strict (extra="forbid"): a field the agent invents is
a **422**, never a silently dropped field. These tests feed the
collectors the fixtures of the three clouds and the bare cluster, and
validate the payload that leaves the agent against the contract that the
backend really publishes.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from cloudpilot_cluster_agent import contract
from cloudpilot_cluster_agent.collectors import COLLECTORS
from cloudpilot_cluster_agent.heartbeat import CollectorStatus, build_heartbeat


def _context() -> contract.PayloadContext:
    """The context of one cycle, with a clock that is not drifted."""
    return contract.PayloadContext(
        cluster_id="cluster-demo",
        observed_at=datetime.now(UTC),
        interval_seconds=300,
        agent_version="0.1.0",
        kube_system_uid="11111111-2222-3333-4444-555555555555",
    )


def _assert_the_payloads_are_accepted(cluster: Any) -> dict[str, Any]:
    """Every kind of the cluster must be accepted by the contract."""
    context = _context()
    payloads: dict[str, Any] = {}
    for kind in contract.declared_kinds():
        data = COLLECTORS[kind](cluster)
        envelope = contract.build_payload(kind, data, context)
        assert envelope["schema_version"] == 2
        assert envelope["kind"] == kind
        parsed = contract.wire().parse_agent_payload(json.dumps(envelope))
        assert parsed.kind == kind
        payloads[kind] = envelope
    return payloads


def test_the_payload_of_the_eks_cluster_is_accepted(eks_cluster) -> None:
    payloads = _assert_the_payloads_are_accepted(eks_cluster)

    assert payloads["karpenter"]["data"]["items"]


def test_the_payload_of_the_aks_cluster_is_accepted(aks_cluster) -> None:
    payloads = _assert_the_payloads_are_accepted(aks_cluster)

    assert payloads["karpenter"]["data"]["items"]


def test_the_payload_of_the_gke_cluster_is_accepted(gke_cluster) -> None:
    payloads = _assert_the_payloads_are_accepted(gke_cluster)

    assert payloads["compute_classes"]["data"]["items"]


def test_the_payload_of_a_bare_cluster_is_accepted(bare_cluster) -> None:
    payloads = _assert_the_payloads_are_accepted(bare_cluster)

    assert payloads["karpenter"]["data"]["items"] == []
    assert payloads["compute_classes"]["data"]["items"] == []


def test_the_karpenter_items_carry_the_api_group_and_the_provider(eks_cluster) -> None:
    items = COLLECTORS["karpenter"](eks_cluster)["items"]
    by_name = {item["name"]: item for item in items}

    assert by_name["default"]["api_group"] == "karpenter.k8s.aws"
    assert by_name["default"]["provider"] == "aws"
    assert by_name["default"]["kind"] == "EC2NodeClass"
    assert by_name["default-abc12"]["api_group"] == "karpenter.sh"
    assert by_name["default-abc12"]["provider"] == "aws"


def test_the_node_class_of_the_eks_auto_mode_is_the_generic_one(eks_cluster) -> None:
    items = COLLECTORS["karpenter"](eks_cluster)["items"]
    auto = next(item for item in items if item["name"] == "auto-mode")

    assert auto["kind"] == "NodeClass"
    assert auto["api_group"] == "eks.amazonaws.com"
    assert auto["provider"] == "eks_auto"


def test_the_node_class_of_the_aks_cluster_is_the_azure_one(aks_cluster) -> None:
    items = COLLECTORS["karpenter"](aks_cluster)["items"]
    nodeclass = next(item for item in items if item["kind"] != "NodePool")

    assert nodeclass["kind"] == "AKSNodeClass"
    assert nodeclass["api_group"] == "karpenter.azure.com"
    assert nodeclass["provider"] == "azure"


def test_the_node_class_of_the_gke_cluster_is_the_gcp_one(gke_cluster) -> None:
    items = COLLECTORS["karpenter"](gke_cluster)["items"]
    nodeclass = next(item for item in items if item["kind"] != "NodePool")

    assert nodeclass["kind"] == "GCENodeClass"
    assert nodeclass["api_group"] == "karpenter.k8s.gcp"
    assert nodeclass["provider"] == "gcp"


def test_the_compute_classes_carry_the_name_and_the_default(gke_cluster) -> None:
    data = COLLECTORS["compute_classes"](gke_cluster)

    assert [item["name"] for item in data["items"]] == ["spot", "ondemand"]
    for item in data["items"]:
        assert set(item) <= {"name", "default"}


def test_the_heartbeat_says_which_collector_answered() -> None:
    heartbeat = build_heartbeat(
        _context(),
        {"karpenter": CollectorStatus(ok=True), "vpa": CollectorStatus(ok=False)},
    )

    assert heartbeat["collectors"]["karpenter"]["ok"] is True
    assert heartbeat["collectors"]["vpa"]["ok"] is False
