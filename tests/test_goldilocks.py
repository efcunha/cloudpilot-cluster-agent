"""Parity of the Goldilocks origin detection.

The rule is copied from the CloudPilot backend (the ``goldilocks``
module) so the agent does not depend on the backend tree.
"""

from __future__ import annotations

from cloudpilot_cluster_agent.goldilocks import (
    SOURCE_GOLDILOCKS,
    SOURCE_VPA,
    detect_source,
    is_goldilocks_managed,
)


def test_the_creator_marker_is_the_goldilocks_origin() -> None:
    assert detect_source({"creator": "Fairwinds"}) == SOURCE_GOLDILOCKS


def test_the_source_marker_is_the_goldilocks_origin() -> None:
    assert detect_source({"source": "goldilocks"}) == SOURCE_GOLDILOCKS


def test_a_vpa_without_the_markers_is_a_plain_vpa() -> None:
    assert detect_source({}) == SOURCE_VPA
    assert detect_source(None) == SOURCE_VPA
    assert detect_source({"creator": "someone-else"}) == SOURCE_VPA


def test_is_goldilocks_managed_is_the_predicate_of_detect_source() -> None:
    assert is_goldilocks_managed({"creator": "Fairwinds"}) is True
    assert is_goldilocks_managed({"creator": "someone-else"}) is False
    assert is_goldilocks_managed(None) is False
