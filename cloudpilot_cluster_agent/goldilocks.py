"""Detection of the Goldilocks origin of a VPA.

The rule is **copied** from the CloudPilot backend, module
``goldilocks`` (the reader of the VPA recommendations), so the agent does
not depend on the backend tree. Only the **pure** part was copied: the
labels that mark an object as managed by Goldilocks.

Goldilocks is a manager: it creates one ``VerticalPodAutoscaler`` per
controller of a namespace and labels it with its own markers. The origin is
read from the labels of the object itself - the dashboard of Goldilocks is
a UI and not a source of truth.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

#: The label Goldilocks writes with its own name as the value.
GOLDILOCKS_CREATOR_LABEL = "creator"
#: The value of the creator label of a Goldilocks-managed object.
GOLDILOCKS_CREATOR_VALUE = "Fairwinds"
#: The label Goldilocks writes with the name of its source.
GOLDILOCKS_SOURCE_LABEL = "source"
#: The value of the source label of a Goldilocks-managed object.
GOLDILOCKS_SOURCE_VALUE = "goldilocks"
#: The label that marks a namespace as managed by Goldilocks.
GOLDILOCKS_NAMESPACE_LABEL = "goldilocks.fairwinds.com/enabled"

#: The prefix of the name of the VPA Goldilocks creates for a controller.
GOLDILOCKS_VPA_NAME_PREFIX = "goldilocks-"

#: The origin of a VPA managed by Goldilocks.
SOURCE_GOLDILOCKS = "goldilocks"
#: The origin of a VPA created by hand.
SOURCE_VPA = "vpa"


def is_goldilocks_managed(labels: Mapping[str, Any] | None) -> bool:
    """Whether the labels of a VPA say that Goldilocks manages it.

    Either marker is enough: a cluster may carry only one of them.
    """
    if not labels:
        return False
    if str(labels.get(GOLDILOCKS_CREATOR_LABEL, "")).strip() == GOLDILOCKS_CREATOR_VALUE:
        return True
    return str(labels.get(GOLDILOCKS_SOURCE_LABEL, "")).strip() == GOLDILOCKS_SOURCE_VALUE


def detect_source(labels: Mapping[str, Any] | None) -> str:
    """The origin of a VPA: ``goldilocks`` or ``vpa``."""
    return SOURCE_GOLDILOCKS if is_goldilocks_managed(labels) else SOURCE_VPA


__all__ = [
    "GOLDILOCKS_CREATOR_LABEL",
    "GOLDILOCKS_CREATOR_VALUE",
    "GOLDILOCKS_NAMESPACE_LABEL",
    "GOLDILOCKS_SOURCE_LABEL",
    "GOLDILOCKS_SOURCE_VALUE",
    "GOLDILOCKS_VPA_NAME_PREFIX",
    "SOURCE_GOLDILOCKS",
    "SOURCE_VPA",
    "detect_source",
    "is_goldilocks_managed",
]
