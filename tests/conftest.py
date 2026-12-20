"""Fixtures of the test suite: a cluster read from a fixed response file.

Every cloud of the matrix has its own file, so the collector tests read the
same shapes the API server answers - no cluster, no network, no clock.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cloudpilot_cluster_agent.cluster import ApiGroup, ResourceNotFoundError

FIXTURES = Path(__file__).parent / "fixtures"

#: Which fixture key answers which custom resource plural.
CUSTOM_RESOURCES: dict[str, str] = {
    "nodepools": "karpenter.nodepools",
    "nodeclaims": "karpenter.nodeclaims",
    "ec2nodeclasses": "karpenter.ec2nodeclasses",
    "aksnodeclasses": "karpenter.aksnodeclasses",
    "gcenodeclasses": "karpenter.gcenodeclasses",
    "nodeclasses": "karpenter.eksnodeclasses",
    "computeclasses": "compute_classes",
}


class FixtureCluster:
    """A cluster reader that answers from a fixture file."""

    def __init__(self, data: dict[str, Any]) -> None:
        self._data = data
        self._groups = {
            group["name"]: ApiGroup(
                name=group["name"],
                versions=tuple(group["versions"]),
                preferred=group["preferred"],
            )
            for group in data["api_groups"]
        }

    def server_version(self) -> str:
        """The version of the API server."""
        return "v1.31.0"

    def kube_system_uid(self) -> str:
        """The UID of the ``kube-system`` namespace."""
        return "11111111-2222-3333-4444-555555555555"

    def list_nodes(self) -> list[dict[str, Any]]:
        """The nodes of the cluster."""
        return list(self._data["nodes"])

    def list_pods(self) -> list[dict[str, Any]]:
        """The pods of the cluster."""
        return list(self._data["pods"])

    def list_namespaces(self) -> list[dict[str, Any]]:
        """The namespaces of the cluster."""
        return list(self._data["namespaces"])

    def list_vpa(self) -> list[dict[str, Any]]:
        """The vertical pod autoscalers of the cluster."""
        return list(self._data["vpa"])

    def api_groups(self) -> dict[str, ApiGroup]:
        """The API groups the server serves, as ``/apis`` answers."""
        return dict(self._groups)

    def api_resource_kinds(self, group: str, version: str) -> tuple[str, ...]:
        """The kinds the group serves in that version, as the discovery answers."""
        if group not in self._groups:
            raise ResourceNotFoundError(f"{group}/{version} is not served")
        kinds = (self._data.get("api_resources") or {}).get(f"{group}/{version}", [])
        return tuple(str(kind) for kind in kinds)

    def list_custom(self, group: str, version: str, plural: str) -> list[dict[str, Any]]:
        """The objects of a custom resource, by group and plural."""
        key = CUSTOM_RESOURCES.get(plural)
        if key is None or group not in self._groups:
            raise ResourceNotFoundError(f"{group}/{plural} is not served")
        value: Any = self._data
        for part in key.split("."):
            value = value[part]
        return list(value)

    def list_metrics(self, kind: str) -> list[dict[str, Any]] | None:
        """The metrics of the cluster, or ``None`` when there is no metrics API."""
        metrics = self._data.get("metrics")
        if metrics is None:
            return None
        return list(metrics[kind])


def load_fixture(name: str) -> FixtureCluster:
    """Load a cluster fixture by name."""
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return FixtureCluster(data)


@pytest.fixture
def eks_cluster() -> FixtureCluster:
    """A cluster of Amazon EKS."""
    return load_fixture("eks")


@pytest.fixture
def aks_cluster() -> FixtureCluster:
    """A cluster of Azure AKS."""
    return load_fixture("aks")


@pytest.fixture
def gke_cluster() -> FixtureCluster:
    """A cluster of Google GKE."""
    return load_fixture("gke")


@pytest.fixture
def bare_cluster() -> FixtureCluster:
    """A cluster without CRD and without metrics API."""
    return load_fixture("bare")
