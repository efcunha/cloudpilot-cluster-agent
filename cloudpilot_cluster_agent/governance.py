"""The governance allowlist of the labels the agent is allowed to send.

The allowlist is the vocabulary of the wire contract: every key below
already exists in the product vocabulary (the add-on detection label, the
Karpenter topology and capacity labels, the EKS nodegroup label and the
Goldilocks namespace label).

A label outside the list is **never sent**: the raw label map of a
customer cluster does not leave the cluster. The patterns are the ones of
the wire contract; the test suite pins the parity with the vendored
contract when it is present.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

#: The only label keys the agent is allowed to send.
GOVERNANCE_LABEL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^app[.]kubernetes[.]io/(name|instance|component|part-of|managed-by|version)$"),
    re.compile(r"^karpenter[.]sh/(nodepool|capacity-type)$"),
    re.compile(r"^eks[.]amazonaws[.]com/nodegroup$"),
    re.compile(r"^node[.]kubernetes[.]io/instance-type$"),
    re.compile(r"^topology[.]kubernetes[.]io/zone$"),
    re.compile(r"^goldilocks[.]fairwinds[.]com/enabled$"),
)


def is_governance_label(key: str) -> bool:
    """Whether a label key belongs to the governance allowlist."""
    return any(pattern.match(key) for pattern in GOVERNANCE_LABEL_PATTERNS)


def filter_governance_labels(labels: Mapping[str, str] | None) -> dict[str, str]:
    """Keep only the allowlisted labels of a label map."""
    if not labels:
        return {}
    return {key: value for key, value in labels.items() if is_governance_label(key)}


__all__ = [
    "GOVERNANCE_LABEL_PATTERNS",
    "filter_governance_labels",
    "is_governance_label",
]
