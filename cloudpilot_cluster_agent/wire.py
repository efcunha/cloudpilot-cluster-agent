"""Wire contract of the CloudPilot K8s outbound agent (phase AG-1).

**VENDORING CONTRACT.** This module imports NOTHING from `app.*`: it is
pure Pydantic v2 so the agent package of the public repository
(`efcunha/cloudpilot-cluster-agent`, phase AG-2) can vendor this file
verbatim and produce byte-compatible payloads. A single `app.*` import
here would make the agent depend on the backend tree.

The envelope is deliberately flat and strict:

* every model forbids extra fields (`extra="forbid"`) — a typo in the
  agent is a 422, never a silently dropped field;
* every string has a maximum length and every list has a maximum size, so
  one malformed agent cannot exhaust the API;
* `observed_at` may not be more than 5 minutes in the future nor more
  than 24 hours in the past — a clock that drifted is rejected instead of
  poisoning the snapshot with a wrong timestamp.

Only the **allowlisted** label keys of a pod are accepted (see
`is_governance_label`): the raw label map of a customer cluster is
never persisted, and the allowlist is the vocabulary the product already
uses (the add-on detection label, the Karpenter topology labels and the
Goldilocks namespace label).
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

#: Version of the wire contract this module describes.
SCHEMA_VERSION = 2

#: The versions of the wire contract the backend accepts.
#:
#: The transition is open: the agents deployed with the v1 contract keep
#: sending their readings and the backend keeps accepting them. A version
#: outside this list is refused -- a reading nobody understands is a 422,
#: never a half-applied one.
SUPPORTED_SCHEMA_VERSIONS: tuple[int, ...] = (1, 2)

#: The kinds of collection the agent can deliver.
AgentKind = Literal[
    "nodes",
    "pods",
    "usage_nodes",
    "usage_pods",
    "namespaces",
    "karpenter",
    "vpa",
    "addons",
    "compute_classes",
]

#: The states an add-on may have. They are the vocabulary the product
#: already consumes (`AddonStatusValue` of the cluster management
#: surface): a free string here would break the reading of the add-ons
#: of the cluster.
AddonStatus = Literal["installed", "degraded", "absent", "unknown_rbac"]

#: How far in the future an `observed_at` may be. A clock that drifted
#: ahead would otherwise pin the snapshot in the future forever.
MAX_OBSERVED_AT_FUTURE = timedelta(minutes=5)

#: How far in the past an `observed_at` may be. Beyond this the reading
#: is not a reading anymore, it is history.
MAX_OBSERVED_AT_PAST = timedelta(hours=24)

#: The **only** label keys the backend accepts and persists.
#:
#: Every key here already exists in the product vocabulary: the add-on
#: detection label (`app.kubernetes.io/name`), the Karpenter topology and
#: capacity labels, the EKS nodegroup label and the Goldilocks namespace
#: label. A label outside this list is a 422, not a silent drop.
#:
#: The keys are written as patterns: the contract stays vendorizable (pure
#: standard library, no import of the application) and the whole allowlist
#: reads as one rule.
GOVERNANCE_LABEL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"^app[.]kubernetes[.]io/(name|instance|component|part-of|managed-by|version)$"
    ),
    re.compile(r"^karpenter[.]sh/(nodepool|capacity-type)$"),
    re.compile(r"^eks[.]amazonaws[.]com/nodegroup$"),
    re.compile(r"^node[.]kubernetes[.]io/instance-type$"),
    re.compile(r"^topology[.]kubernetes[.]io/zone$"),
    re.compile(r"^goldilocks[.]fairwinds[.]com/enabled$"),
)


def is_governance_label(key: str) -> bool:
    """Whether a label key belongs to the governance allowlist."""
    return any(pattern.match(key) for pattern in GOVERNANCE_LABEL_PATTERNS)


#: The origin of the pool of a node, in the vocabulary of the product.
#:
#: These are the values the pool resolver gives
#: (``app/services/k8s_finops/addons/nodes/pool_resolver.py``): the direct
#: path writes them in ``k8s_node_inventory.node_pool_source``, and the agent
#: writes the same one. A value the product does not know never reaches the
#: table -- an unknown origin contaminates the attribution of the cluster.
PoolSource = Literal[
    "karpenter",
    "eks_nodegroup",
    "gke_nodepool",
    "aks_agentpool",
    "fargate",
]

#: The origins of the v1 contract and the origin of the product they mean.
#:
#: ``agent_nodegroup`` is the node group of the cluster -- the source the
#: pool resolver calls ``eks_nodegroup``. ``agent_label`` says the pool came
#: from a label of the node, but the v1 wire does not carry the label: the
#: origin stays empty (the NAME of the pool is kept). An origin that is wrong
#: contaminates the attribution of the whole cluster; an absent one never does.
LEGACY_POOL_SOURCES: dict[str, str | None] = {
    "agent_nodegroup": "eks_nodegroup",
    "agent_label": None,
}

#: The origins of the v2 contract, as a set.
POOL_SOURCE_VALUES: frozenset[str] = frozenset(
    {"karpenter", "eks_nodegroup", "gke_nodepool", "aks_agentpool", "fargate"}
)


def resolve_pool_source(pool_source: str | None) -> str | None:
    """The origin of a pool in the vocabulary of the product.

    A source of the v2 contract is returned as it is; a source of the v1
    contract is translated into the origin it means; anything else is
    ``None`` -- never a value the product does not know.
    """
    if pool_source is None:
        return None
    if pool_source in POOL_SOURCE_VALUES:
        return pool_source
    return LEGACY_POOL_SOURCES.get(pool_source)

#: How many items each kind may carry. The numbers are ceilings, not
#: expectations: a cluster with more nodes than this is truncated by the
#: agent, never by a rejected request.
MAX_ITEMS: dict[str, int] = {
    "nodes": 5000,
    "pods": 20000,
    "usage_nodes": 5000,
    "usage_pods": 20000,
    "namespaces": 2000,
    "karpenter": 2000,
    "vpa": 5000,
    "addons": 200,
    "compute_classes": 200,
}


def _aware(value: datetime) -> datetime:
    """Return the timestamp as an aware UTC datetime."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class _Wire(BaseModel):
    """Base of every wire model: strict, no extra field."""

    model_config = ConfigDict(extra="forbid")


class AgentPayloadBase(_Wire):
    """The fields every collection envelope carries."""

    schema_version: int = Field(ge=1, le=1000)
    cluster_id: str = Field(min_length=1, max_length=255)
    observed_at: datetime
    interval_seconds: int = Field(ge=1, le=86400)
    agent_version: str = Field(min_length=1, max_length=64)
    kube_system_uid: str = Field(min_length=1, max_length=255)

    @field_validator("observed_at")
    @classmethod
    def _observed_at_within_window(cls, value: datetime) -> datetime:
        """Reject a timestamp that is too far ahead or too far behind."""
        observed = _aware(value)
        now = datetime.now(UTC)
        if observed > now + MAX_OBSERVED_AT_FUTURE:
            raise ValueError("observed_at is too far in the future")
        if observed < now - MAX_OBSERVED_AT_PAST:
            raise ValueError("observed_at is too old")
        return observed

    @model_validator(mode="before")
    @classmethod
    def _translate_the_origins_of_the_v1(cls, data: Any) -> Any:
        """Translate the origins of the v1 contract into the vocabulary of the product.

        A v1 reading carries ``agent_label``/``agent_nodegroup`` -- values
        the product does not know. They are translated into the origin the
        pool resolver gives, and never into a value of the wire: the mapper
        then writes the same ``node_pool_source`` the direct path writes.
        """
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            return data
        payload = data.get("data")
        if not isinstance(payload, dict):
            return data
        items = payload.get("items")
        if not isinstance(items, list):
            return data
        translated = []
        for item in items:
            if isinstance(item, dict) and "pool_source" in item:
                item = {**item, "pool_source": resolve_pool_source(item["pool_source"])}
            translated.append(item)
        return {**data, "data": {**payload, "items": translated}}


# ── items ────────────────────────────────────────────────────────────────────


class NodeItem(_Wire):
    """One node of the cluster."""

    name: str = Field(min_length=1, max_length=255)
    provider_id: str | None = Field(default=None, max_length=512)
    pool: str | None = Field(default=None, max_length=255)
    pool_source: PoolSource | None = None
    capacity_type: str | None = Field(default=None, max_length=20)
    instance_type: str | None = Field(default=None, max_length=100)
    zone: str | None = Field(default=None, max_length=50)
    arch: str | None = Field(default=None, max_length=20)
    cpu_allocatable_m: float | None = Field(default=None, ge=0)
    memory_allocatable_b: int | None = Field(default=None, ge=0)
    created_at: datetime | None = None


class ContainerResources(_Wire):
    """The resources of one container of a pod."""

    name: str = Field(min_length=1, max_length=255)
    cpu_request_m: float | None = Field(default=None, ge=0)
    cpu_limit_m: float | None = Field(default=None, ge=0)
    memory_request_b: int | None = Field(default=None, ge=0)
    memory_limit_b: int | None = Field(default=None, ge=0)


class PodItem(_Wire):
    """One pod of the cluster."""

    namespace: str = Field(min_length=1, max_length=255)
    name: str = Field(min_length=1, max_length=255)
    workload_kind: str | None = Field(default=None, max_length=64)
    workload_name: str | None = Field(default=None, max_length=255)
    node: str | None = Field(default=None, max_length=255)
    phase: str | None = Field(default=None, max_length=32)
    containers: list[ContainerResources] = Field(default_factory=list, max_length=64)
    labels: dict[str, str] = Field(default_factory=dict)

    @field_validator("labels")
    @classmethod
    def _only_allowlisted_labels(cls, value: dict[str, str]) -> dict[str, str]:
        """Keep only the governance allowlist — the full map is never stored."""
        forbidden = sorted(key for key in value if not is_governance_label(key))
        if forbidden:
            raise ValueError(
                "labels outside the governance allowlist are not accepted: "
                + ", ".join(forbidden[:10])
            )
        return value


class UsageItem(_Wire):
    """One usage measurement (a node or a pod)."""

    name: str = Field(min_length=1, max_length=255)
    namespace: str | None = Field(default=None, max_length=255)
    node: str | None = Field(default=None, max_length=255)
    cpu_usage_m: float | None = Field(default=None, ge=0)
    memory_usage_b: int | None = Field(default=None, ge=0)


class NamespaceItem(_Wire):
    """One namespace of the cluster."""

    name: str = Field(min_length=1, max_length=255)
    phase: str | None = Field(default=None, max_length=32)


#: The API groups that publish a Karpenter object, in every cloud.
KarpenterApiGroup = Literal[
    "karpenter.sh",
    "karpenter.k8s.aws",
    "karpenter.azure.com",
    "karpenter.k8s.gcp",
    "eks.amazonaws.com",
]

#: The provider that owns the Karpenter object.
KarpenterProvider = Literal["aws", "azure", "gcp", "eks_auto"]


class KarpenterItem(_Wire):
    """One Karpenter object (NodePool, NodeClaim or NodeClass).

    The NodeClass is published by a different API group in every cloud: the
    core (``karpenter.sh``), the AWS (``karpenter.k8s.aws``), the Azure
    (``karpenter.azure.com``) and the GCP (``karpenter.k8s.gcp``); the EKS
    Auto publishes its own (``eks.amazonaws.com``). The group and the provider
    travel with the object, so the backend never guesses which cloud owns it.
    """

    name: str = Field(min_length=1, max_length=255)
    kind: Literal[
        "NodePool",
        "NodeClaim",
        "NodeClass",
        "EC2NodeClass",
        "AKSNodeClass",
        "GCENodeClass",
    ] = "NodePool"
    api_group: KarpenterApiGroup | None = None
    provider: KarpenterProvider | None = None
    capacity_type: str | None = Field(default=None, max_length=20)
    instance_types: list[str] = Field(default_factory=list, max_length=64)
    zones: list[str] = Field(default_factory=list, max_length=32)
    min_size: int | None = Field(default=None, ge=0)
    max_size: int | None = Field(default=None, ge=0)
    ready: int | None = Field(default=None, ge=0)


class VpaItem(_Wire):
    """One VPA recommendation."""

    namespace: str = Field(min_length=1, max_length=255)
    target_kind: str = Field(min_length=1, max_length=64)
    target_name: str = Field(min_length=1, max_length=255)
    lower_recommendation: float | None = Field(default=None, ge=0)
    upper_recommendation: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=16)


class AddonItem(_Wire):
    """One add-on detected in the cluster.

    The status is the vocabulary the product already consumes and the API
    versions are a map (`{kind: "group/version"}`) — the same shape the
    add-on detector writes. A free string or a list here would break the
    reading of the add-ons of the cluster.
    """

    name: str = Field(min_length=1, max_length=50)
    version: str | None = Field(default=None, max_length=100)
    status: AddonStatus
    api_versions: dict[str, str] = Field(default_factory=dict, max_length=32)


class ComputeClassItem(_Wire):
    """One ComputeClass of a GKE cluster.

    The ComputeClass is a cluster-scoped object of the GKE
    (``cloud.google.com/v1``). The agent lists the OBJECTS that exist --
    the presence of the CRD proves nothing (every recent GKE serves it), so
    the count is the count of the objects, never the count of the CRDs.
    """

    name: str = Field(min_length=1, max_length=255)
    default: bool | None = None


# ── data per kind ────────────────────────────────────────────────────────────


class NodesData(_Wire):
    """The nodes of the cluster."""

    items: list[NodeItem] = Field(default_factory=list, max_length=MAX_ITEMS["nodes"])


class PodsData(_Wire):
    """The pods of the cluster."""

    items: list[PodItem] = Field(default_factory=list, max_length=MAX_ITEMS["pods"])


class UsageNodesData(_Wire):
    """The usage of the nodes of the cluster.

    `available=False` means the cluster has no `metrics-server`: the
    backend records `NOT_EVALUATED` and **never** turns the absence into
    a zero.

    The ceiling is the one of `MAX_ITEMS["usage_nodes"]` (5000): a node
    is heavier than a pod, and the limit of the pods (20000) does not fit
    it.
    """

    available: bool = False
    window_seconds: int = Field(ge=0, le=86400)
    items: list[UsageItem] = Field(default_factory=list, max_length=MAX_ITEMS["usage_nodes"])


class UsagePodsData(_Wire):
    """The usage of the pods of the cluster.

    `available=False` means the cluster has no `metrics-server`: the
    backend records `NOT_EVALUATED` and **never** turns the absence into
    a zero.
    """

    available: bool = False
    window_seconds: int = Field(ge=0, le=86400)
    items: list[UsageItem] = Field(default_factory=list, max_length=MAX_ITEMS["usage_pods"])


class NamespacesData(_Wire):
    """The namespaces of the cluster."""

    items: list[NamespaceItem] = Field(default_factory=list, max_length=MAX_ITEMS["namespaces"])


class KarpenterData(_Wire):
    """The Karpenter objects of the cluster."""

    items: list[KarpenterItem] = Field(default_factory=list, max_length=MAX_ITEMS["karpenter"])


class VpaData(_Wire):
    """The VPA recommendations of the cluster."""

    items: list[VpaItem] = Field(default_factory=list, max_length=MAX_ITEMS["vpa"])


class AddonsData(_Wire):
    """The add-ons detected in the cluster."""

    items: list[AddonItem] = Field(default_factory=list, max_length=MAX_ITEMS["addons"])


class ComputeClassesData(_Wire):
    """The ComputeClasses of the cluster."""

    items: list[ComputeClassItem] = Field(
        default_factory=list, max_length=MAX_ITEMS["compute_classes"]
    )


# ── envelopes ────────────────────────────────────────────────────────────────


class NodesPayload(AgentPayloadBase):
    """Envelope of the `nodes` collection."""

    kind: Literal["nodes"]
    data: NodesData


class PodsPayload(AgentPayloadBase):
    """Envelope of the `pods` collection."""

    kind: Literal["pods"]
    data: PodsData


class UsageNodesPayload(AgentPayloadBase):
    """Envelope of the `usage_nodes` collection."""

    kind: Literal["usage_nodes"]
    data: UsageNodesData


class UsagePodsPayload(AgentPayloadBase):
    """Envelope of the `usage_pods` collection."""

    kind: Literal["usage_pods"]
    data: UsagePodsData


class NamespacesPayload(AgentPayloadBase):
    """Envelope of the `namespaces` collection."""

    kind: Literal["namespaces"]
    data: NamespacesData


class KarpenterPayload(AgentPayloadBase):
    """Envelope of the `karpenter` collection."""

    kind: Literal["karpenter"]
    data: KarpenterData


class VpaPayload(AgentPayloadBase):
    """Envelope of the `vpa` collection."""

    kind: Literal["vpa"]
    data: VpaData


class AddonsPayload(AgentPayloadBase):
    """Envelope of the `addons` collection."""

    kind: Literal["addons"]
    data: AddonsData


class ComputeClassesPayload(AgentPayloadBase):
    """Envelope of the `compute_classes` collection."""

    kind: Literal["compute_classes"]
    data: ComputeClassesData


#: Every envelope, discriminated by its `kind`.
AgentPayload = Annotated[
    NodesPayload
    | PodsPayload
    | UsageNodesPayload
    | UsagePodsPayload
    | NamespacesPayload
    | KarpenterPayload
    | VpaPayload
    | AddonsPayload
    | ComputeClassesPayload,
    Field(discriminator="kind"),
]

#: The kinds, as a plain tuple (the routers iterate over them).
AGENT_KINDS: tuple[str, ...] = (
    "nodes",
    "pods",
    "usage_nodes",
    "usage_pods",
    "namespaces",
    "karpenter",
    "vpa",
    "addons",
    "compute_classes",
)

#: The envelope model of each kind.
PAYLOAD_MODELS: dict[str, type[AgentPayloadBase]] = {
    "nodes": NodesPayload,
    "pods": PodsPayload,
    "usage_nodes": UsageNodesPayload,
    "usage_pods": UsagePodsPayload,
    "namespaces": NamespacesPayload,
    "karpenter": KarpenterPayload,
    "vpa": VpaPayload,
    "addons": AddonsPayload,
    "compute_classes": ComputeClassesPayload,
}


def parse_agent_payload(raw: str | bytes) -> AgentPayload:
    """Parse a raw agent body into the envelope of its `kind`.

    Raises `ValueError` when the body does not match the contract: the
    caller translates that into `422 agent_schema_invalid`.
    """
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    document: Any = json.loads(raw)
    return _validate_by_kind(document)


def _validate_by_kind(document: Any) -> AgentPayload:
    """Dispatch the document to the model of its `kind`."""
    if not isinstance(document, dict):
        raise ValueError("the agent body must be a JSON object")
    kind = document.get("kind")
    model = PAYLOAD_MODELS.get(str(kind))
    if model is None:
        raise ValueError(f"unknown kind: {kind!r}")
    version = document.get("schema_version")
    if version not in SUPPORTED_SCHEMA_VERSIONS:
        raise ValueError(f"unsupported schema_version: {version!r}")
    return model.model_validate(document)  # type: ignore[return-value]


class CollectorStatus(_Wire):
    """The outcome of one collector of the heartbeat."""

    ok: bool = True
    error_code: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _error_code_only_when_failed(self) -> CollectorStatus:
        """An error code without a failure is noise; a failure without one is a hole."""
        if self.error_code is not None and self.ok:
            raise ValueError("error_code is only accepted when ok is false")
        return self


class AgentHeartbeat(_Wire):
    """The heartbeat the agent sends to prove it is alive."""

    schema_version: int = Field(ge=1, le=1000)
    cluster_id: str = Field(min_length=1, max_length=255)
    observed_at: datetime
    interval_seconds: int = Field(ge=1, le=86400)
    agent_version: str = Field(min_length=1, max_length=64)
    kube_system_uid: str = Field(min_length=1, max_length=255)
    collectors: dict[str, CollectorStatus] = Field(default_factory=dict)


def parse_agent_heartbeat(raw: str | bytes) -> AgentHeartbeat:
    """Parse the raw body of a heartbeat."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    document = json.loads(raw)
    if not isinstance(document, dict):
        raise ValueError("the heartbeat body must be a JSON object")
    return AgentHeartbeat.model_validate(document)
