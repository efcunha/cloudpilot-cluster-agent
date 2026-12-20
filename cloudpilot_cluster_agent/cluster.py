"""The reader of the cluster.

The reader is **thin**: it talks to the API server of the cluster and
answers plain dictionaries, so the collectors stay pure and the tests can
feed them a fixed response.

Two ways to reach the API server:

* **in-cluster** (the default): the ServiceAccount mounted in the pod;
* **explicit**: --apiserver-url with --token-file and --ca-file, used by
  the homologation of the Simulador.

The token always comes from a file and the TLS is always verified.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import kubernetes.client
import kubernetes.config
from kubernetes.client.rest import ApiException

#: How many items the reader asks for in one page.
PAGE_LIMIT = 500

#: The group of the metrics API.
METRICS_GROUP = "metrics.k8s.io"

#: The version of the metrics API.
METRICS_VERSION = "v1beta1"


class ResourceNotFoundError(Exception):
    """The API server does not serve the resource that was asked for."""


@dataclass(frozen=True)
class ApiGroup:
    """One API group, as the discovery endpoint answers it."""

    name: str
    versions: tuple[str, ...]
    preferred: str


class ClusterReader(Protocol):
    """What the agent reads from the cluster."""

    def server_version(self) -> str:
        """The version of the API server."""

    def kube_system_uid(self) -> str:
        """The UID of the kube-system namespace."""

    def list_nodes(self) -> list[dict[str, Any]]:
        """The nodes of the cluster."""

    def list_pods(self) -> list[dict[str, Any]]:
        """The pods of the cluster."""

    def list_namespaces(self) -> list[dict[str, Any]]:
        """The namespaces of the cluster."""

    def list_vpa(self) -> list[dict[str, Any]]:
        """The vertical pod autoscalers of the cluster."""

    def api_groups(self) -> dict[str, ApiGroup]:
        """The API groups the server serves."""

    def api_resource_kinds(self, group: str, version: str) -> tuple[str, ...]:
        """The kinds the group serves in that version."""

    def list_custom(self, group: str, version: str, plural: str) -> list[dict[str, Any]]:
        """The objects of a custom resource."""

    def list_metrics(self, kind: str) -> list[dict[str, Any]] | None:
        """The metrics of the cluster, or None when there is no metrics API."""


def _build_api_client(
    *,
    apiserver_url: str | None,
    token_file: Path | None,
    ca_file: Path | None,
) -> kubernetes.client.ApiClient:
    """The API client of the cluster.

    The token is read from the file and is never logged; the TLS is always
    verified, with the CA of the cluster when there is one.
    """
    if apiserver_url is None:
        kubernetes.config.load_incluster_config()
        return kubernetes.client.ApiClient()

    if token_file is None:
        raise ValueError("--token-file is required with --apiserver-url")

    token = token_file.read_text(encoding="utf-8").strip()
    if not token:
        raise ValueError("the token file is empty")

    configuration = kubernetes.client.Configuration()
    configuration.host = apiserver_url
    configuration.api_key = {"authorization": f"Bearer {token}"}
    configuration.verify_ssl = True
    if ca_file is not None:
        configuration.ssl_ca_cert = str(ca_file)
    return kubernetes.client.ApiClient(configuration)


class KubernetesClusterReader:
    """The reader of a real cluster, over the Kubernetes client."""

    def __init__(
        self,
        *,
        apiserver_url: str | None = None,
        token_file: Path | None = None,
        ca_file: Path | None = None,
    ) -> None:
        self._api_client = _build_api_client(
            apiserver_url=apiserver_url,
            token_file=token_file,
            ca_file=ca_file,
        )
        self._core = kubernetes.client.CoreV1Api(self._api_client)
        self._custom = kubernetes.client.CustomObjectsApi(self._api_client)
        self._apis = kubernetes.client.ApisApi(self._api_client)
        self._version = kubernetes.client.VersionApi(self._api_client)

    def _to_dict(self, obj: Any) -> dict[str, Any]:
        """A model object as a plain dictionary."""
        return dict(self._api_client.sanitize_for_serialization(obj))

    def _paginate(self, call: Any, **kwargs: Any) -> list[dict[str, Any]]:
        """Every page of a list call."""
        items: list[dict[str, Any]] = []
        token: str | None = None
        while True:
            response = call(limit=PAGE_LIMIT, _continue=token, **kwargs)
            items.extend(self._to_dict(item) for item in response.items)
            metadata = getattr(response, "metadata", None)
            token = getattr(metadata, "continue", None) if metadata is not None else None
            if not token:
                return items

    def server_version(self) -> str:
        """The version of the API server."""
        version = self._version.get_code()
        return str(version.git_version)

    def kube_system_uid(self) -> str:
        """The UID of the kube-system namespace."""
        namespace = self._core.read_namespace(name="kube-system")
        return str(namespace.metadata.uid)

    def list_nodes(self) -> list[dict[str, Any]]:
        """The nodes of the cluster."""
        return self._paginate(self._core.list_node)

    def list_pods(self) -> list[dict[str, Any]]:
        """The pods of the cluster."""
        return self._paginate(self._core.list_pod_for_all_namespaces)

    def list_namespaces(self) -> list[dict[str, Any]]:
        """The namespaces of the cluster."""
        return self._paginate(self._core.list_namespace)

    def list_vpa(self) -> list[dict[str, Any]]:
        """The vertical pod autoscalers of the cluster."""
        try:
            response = self._custom.list_cluster_custom_object(
                group="autoscaling.k8s.io",
                version="v1",
                plural="verticalpodautoscalers",
            )
        except ApiException as error:
            if error.status == 404:
                raise ResourceNotFoundError("autoscaling.k8s.io/v1 is not served") from error
            raise
        return [dict(item) for item in response.get("items", [])]

    def api_groups(self) -> dict[str, ApiGroup]:
        """The API groups the server serves, as the discovery answers them."""
        discovery = self._apis.get_api_versions()
        groups: dict[str, ApiGroup] = {}
        for group in discovery.groups:
            versions = tuple(str(version.version) for version in group.versions)
            preferred = str(group.preferred_version.version)
            groups[group.name] = ApiGroup(
                name=group.name,
                versions=versions,
                preferred=preferred,
            )
        return groups

    def api_resource_kinds(self, group: str, version: str) -> tuple[str, ...]:
        """The kinds the group serves in that version.

        The resource list of the group is the only proof of which kinds the
        cluster serves: the group alone does not say that the add-on is
        there.
        """
        try:
            response = self._custom.get_api_resources(group, version)
        except ApiException as error:
            if error.status == 404:
                raise ResourceNotFoundError(f"{group}/{version} is not served") from error
            raise
        kinds: list[str] = []
        for resource in response.resources or []:
            kind = str(resource.kind or "")
            if kind and kind not in kinds:
                kinds.append(kind)
        return tuple(kinds)

    def list_custom(self, group: str, version: str, plural: str) -> list[dict[str, Any]]:
        """The objects of a custom resource."""
        try:
            response = self._custom.list_cluster_custom_object(
                group=group,
                version=version,
                plural=plural,
            )
        except ApiException as error:
            if error.status == 404:
                raise ResourceNotFoundError(f"{group}/{plural} is not served") from error
            raise
        return [dict(item) for item in response.get("items", [])]

    def list_metrics(self, kind: str) -> list[dict[str, Any]] | None:
        """The metrics of the cluster, or None when there is no metrics API."""
        try:
            response = self._custom.list_cluster_custom_object(
                group=METRICS_GROUP,
                version=METRICS_VERSION,
                plural=kind,
            )
        except ApiException as error:
            if error.status == 404:
                return None
            raise
        return [dict(item) for item in response.get("items", [])]


__all__ = [
    "METRICS_GROUP",
    "METRICS_VERSION",
    "PAGE_LIMIT",
    "ApiGroup",
    "ClusterReader",
    "KubernetesClusterReader",
    "ResourceNotFoundError",
]
