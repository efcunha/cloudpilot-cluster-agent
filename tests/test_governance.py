"""The governance allowlist of the labels the agent is allowed to send.

The allowlist is the vocabulary of the wire contract; a label outside it is
never sent, so the raw label map of a customer cluster never leaves the
cluster.
"""

from __future__ import annotations

from cloudpilot_cluster_agent.governance import filter_governance_labels, is_governance_label


def test_the_allowlisted_labels_are_accepted() -> None:
    for key in (
        "app.kubernetes.io/name",
        "app.kubernetes.io/instance",
        "app.kubernetes.io/component",
        "app.kubernetes.io/part-of",
        "app.kubernetes.io/managed-by",
        "app.kubernetes.io/version",
        "karpenter.sh/nodepool",
        "karpenter.sh/capacity-type",
        "eks.amazonaws.com/nodegroup",
        "node.kubernetes.io/instance-type",
        "topology.kubernetes.io/zone",
        "goldilocks.fairwinds.com/enabled",
    ):
        assert is_governance_label(key) is True, key


def test_a_label_outside_the_allowlist_is_refused() -> None:
    for key in ("team", "owner", "example.com/secret", "app.kubernetes.io/other"):
        assert is_governance_label(key) is False, key


def test_filtering_keeps_only_the_allowlisted_labels() -> None:
    labels = {"karpenter.sh/nodepool": "default", "team": "platform"}

    assert filter_governance_labels(labels) == {"karpenter.sh/nodepool": "default"}
