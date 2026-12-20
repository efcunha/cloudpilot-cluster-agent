"""The collectors: the reading of the cluster, one function per kind.

Every collector is a **pure** function over the dictionaries the reader
answers, so the tests feed it a fixed response of a real cloud (EKS, AKS,
GKE) and the same code runs on the three clouds.

The rules of the matrix:

* a CRD the cluster does not serve is an **empty list** - never an
  error. The payload carries only the objects: the state of the
  collector travels with the heartbeat (`collectors.<kind>.ok`);
* a cluster without the metrics API has **no usage**: "available": false
  and no item - the absence is never turned into a zero;
* the kinds are independent: the failure of one is reported by the
  heartbeat, not by the crash of the agent.
"""

from __future__ import annotations

from typing import Any

from cloudpilot_cluster_agent import karpenter as karpenter_rules
from cloudpilot_cluster_agent.cluster import ClusterReader, ResourceNotFoundError
from cloudpilot_cluster_agent.goldilocks import GOLDILOCKS_NAMESPACE_LABEL, detect_source
from cloudpilot_cluster_agent.governance import filter_governance_labels
from cloudpilot_cluster_agent.pools import resolve_capacity_type, resolve_node_pool
from cloudpilot_cluster_agent.quantities import cpu_millicores, is_memory_quantity, memory_bytes

#: The Karpenter resources the agent reads, with the group that serves
#: them and the kind the wire contract v2 names them with. The NodeClass
#: of every cloud has its own kind: the generic one belongs to the Auto
#: Mode of the EKS alone.
KARPENTER_RESOURCES: tuple[tuple[str, str, str], ...] = (
    ("karpenter.sh", "nodepools", "NodePool"),
    ("karpenter.sh", "nodeclaims", "NodeClaim"),
    ("karpenter.k8s.aws", "ec2nodeclasses", "EC2NodeClass"),
    ("karpenter.azure.com", "aksnodeclasses", "AKSNodeClass"),
    ("karpenter.k8s.gcp", "gcenodeclasses", "GCENodeClass"),
    ("eks.amazonaws.com", "nodeclasses", "NodeClass"),
)

#: The provider that owns each group of NodeClass.
KARPENTER_PROVIDERS: dict[str, str] = {
    "karpenter.k8s.aws": "aws",
    "karpenter.azure.com": "azure",
    "karpenter.k8s.gcp": "gcp",
    "eks.amazonaws.com": "eks_auto",
}

#: The provider that owns each kind of NodeClass.
NODE_CLASS_PROVIDERS: dict[str, str] = {
    "EC2NodeClass": "aws",
    "AKSNodeClass": "azure",
    "GCENodeClass": "gcp",
}

#: The kinds of the contract that are a NodeClass.
NODE_CLASS_KINDS: frozenset[str] = frozenset(
    {"NodeClass", "EC2NodeClass", "AKSNodeClass", "GCENodeClass"}
)

#: The group and the plural of the ComputeClass of GKE.
COMPUTE_CLASS_GROUP = "cloud.google.com"
COMPUTE_CLASS_PLURAL = "computeclasses"

#: The add-ons the agent detects, and the API group that proves each one.
DETECTED_ADDONS: tuple[tuple[str, str], ...] = (
    ("vpa", "autoscaling.k8s.io"),
    ("karpenter", "karpenter.sh"),
    ("metrics-server", "metrics.k8s.io"),
    ("eks-auto-mode", "eks.amazonaws.com"),
)

#: The kinds each detected add-on needs in its group. They are the kinds
#: the add-on detector of the product declares: the group proves that the
#: add-on is there, the kinds say what it serves.
ADDON_REQUIRED_KINDS: dict[str, tuple[str, ...]] = {
    "vpa": ("VerticalPodAutoscaler",),
    "karpenter": ("NodePool", "NodeClaim"),
    "metrics-server": ("PodMetrics", "NodeMetrics"),
    "eks-auto-mode": ("NodeClass",),
}

#: The status of an add-on that is present.
STATUS_INSTALLED = "installed"


def _metadata(obj: dict[str, Any]) -> dict[str, Any]:
    """The metadata of an object."""
    metadata = obj.get("metadata")
    return metadata if isinstance(metadata, dict) else {}


def _name(obj: dict[str, Any]) -> str:
    """The name of an object."""
    return str(_metadata(obj).get("name") or "")


def collect_nodes(reader: ClusterReader) -> dict[str, Any]:
    """The nodes of the cluster, with their pool and their capacity."""
    items: list[dict[str, Any]] = []
    for node in reader.list_nodes():
        metadata = _metadata(node)
        labels = metadata.get("labels") or {}
        allocatable = (node.get("status") or {}).get("allocatable") or {}
        pool, pool_source = resolve_node_pool(labels)
        items.append(
            {
                "name": str(metadata.get("name") or ""),
                "provider_id": (node.get("spec") or {}).get("providerID"),
                "pool": pool,
                "pool_source": pool_source,
                "capacity_type": resolve_capacity_type(labels),
                "instance_type": labels.get("node.kubernetes.io/instance-type"),
                "zone": labels.get("topology.kubernetes.io/zone"),
                "arch": labels.get("kubernetes.io/arch"),
                "cpu_allocatable_m": cpu_millicores(allocatable.get("cpu")),
                "memory_allocatable_b": memory_bytes(allocatable.get("memory")),
                "created_at": metadata.get("creationTimestamp"),
            }
        )
    return {"items": items}


def collect_pods(reader: ClusterReader) -> dict[str, Any]:
    """The pods of the cluster, with their workload and their requests."""
    items: list[dict[str, Any]] = []
    for pod in reader.list_pods():
        metadata = _metadata(pod)
        spec = pod.get("spec") or {}
        status = pod.get("status") or {}
        owners = [
            owner
            for owner in metadata.get("ownerReferences") or []
            if isinstance(owner, dict)
        ]
        owner = owners[0] if owners else None
        containers: list[dict[str, Any]] = []
        for container in spec.get("containers") or []:
            resources = container.get("resources") or {}
            requests = resources.get("requests") or {}
            limits = resources.get("limits") or {}
            containers.append(
                {
                    "name": str(container.get("name") or ""),
                    "cpu_request_m": cpu_millicores(requests.get("cpu")),
                    "cpu_limit_m": cpu_millicores(limits.get("cpu")),
                    "memory_request_b": memory_bytes(requests.get("memory")),
                    "memory_limit_b": memory_bytes(limits.get("memory")),
                }
            )
        items.append(
            {
                "namespace": str(metadata.get("namespace") or ""),
                "name": str(metadata.get("name") or ""),
                "workload_kind": owner.get("kind") if owner else None,
                "workload_name": owner.get("name") if owner else None,
                "node": spec.get("nodeName"),
                "phase": status.get("phase"),
                "containers": containers,
                "labels": filter_governance_labels(metadata.get("labels")),
            }
        )
    return {"items": items}


def collect_namespaces(reader: ClusterReader) -> dict[str, Any]:
    """The namespaces of the cluster."""
    items: list[dict[str, Any]] = []
    for namespace in reader.list_namespaces():
        items.append(
            {
                "name": _name(namespace),
                "phase": (namespace.get("status") or {}).get("phase"),
            }
        )
    return {"items": items}


def _collect_usage(reader: ClusterReader, kind: str) -> dict[str, Any]:
    """The usage of the nodes or of the pods."""
    metrics = reader.list_metrics(kind)
    if metrics is None:
        return {"available": False, "window_seconds": 0, "items": []}

    # The metrics API does not say which node a pod runs on: the node comes
    # from the pod itself.
    nodes_of_pods: dict[tuple[str, str], str | None] = {}
    if kind == "pods":
        for pod in reader.list_pods():
            metadata = _metadata(pod)
            key = (str(metadata.get("namespace") or ""), str(metadata.get("name") or ""))
            nodes_of_pods[key] = (pod.get("spec") or {}).get("nodeName")

    items: list[dict[str, Any]] = []
    window_seconds = 0
    for measurement in metrics:
        metadata = _metadata(measurement)
        window = measurement.get("windowSeconds")
        if isinstance(window, int):
            window_seconds = max(window_seconds, window)
        name = str(metadata.get("name") or "")
        namespace = metadata.get("namespace")
        cpu_usage, memory_usage = _usage_of(measurement, kind)
        items.append(
            {
                "name": name,
                "namespace": namespace,
                "node": name if kind == "nodes" else nodes_of_pods.get((str(namespace), name)),
                "cpu_usage_m": cpu_usage,
                "memory_usage_b": memory_usage,
            }
        )
    return {"available": True, "window_seconds": window_seconds, "items": items}


def _usage_of(measurement: dict[str, Any], kind: str) -> tuple[float | None, int | None]:
    """The usage of a measurement, in millicores and in bytes.

    The NodeMetrics of the metrics API carries its own usage; the
    PodMetrics does not - the usage of a pod lives in the usage of each
    of its containers. The item of a pod is therefore the sum of the
    containers, the only aggregation the API allows.

    An absent usage stays absent: it is never turned into a zero.
    """
    if kind == "pods":
        return _usage_of_the_containers(measurement)

    usage = measurement.get("usage") or {}
    return cpu_millicores(usage.get("cpu")), memory_bytes(usage.get("memory"))


def _usage_of_the_containers(measurement: dict[str, Any]) -> tuple[float | None, int | None]:
    """The usage of the containers of a pod, summed."""
    cpu_total: float | None = None
    memory_total: int | None = None
    for container in measurement.get("containers") or []:
        if not isinstance(container, dict):
            continue
        usage = container.get("usage") or {}
        cpu = cpu_millicores(usage.get("cpu"))
        if cpu is not None:
            cpu_total = cpu if cpu_total is None else cpu_total + cpu
        memory = memory_bytes(usage.get("memory"))
        if memory is not None:
            memory_total = memory if memory_total is None else memory_total + memory
    return cpu_total, memory_total


def collect_usage_nodes(reader: ClusterReader) -> dict[str, Any]:
    """The usage of the nodes of the cluster."""
    return _collect_usage(reader, "nodes")


def collect_usage_pods(reader: ClusterReader) -> dict[str, Any]:
    """The usage of the pods of the cluster."""
    return _collect_usage(reader, "pods")


def collect_vpa(reader: ClusterReader) -> dict[str, Any]:
    """The vertical pod autoscalers of the cluster and their recommendation."""
    items: list[dict[str, Any]] = []
    for vpa in reader.list_vpa():
        metadata = _metadata(vpa)
        spec = vpa.get("spec") or {}
        target = spec.get("targetRef") or {}
        recommendation = (vpa.get("status") or {}).get("recommendation") or {}
        lower: float | None = None
        upper: float | None = None
        unit: str | None = None
        for container in recommendation.get("containerRecommendations") or []:
            if not isinstance(container, dict):
                continue
            bound = container.get("upperBound") or container.get("lowerBound")
            if bound is None:
                continue
            resource = "memory" if is_memory_quantity(str(bound)) else "cpu"
            if unit is None:
                unit = resource
            if resource != unit:
                continue
            candidate_lower = container.get("lowerBound")
            candidate_upper = container.get("upperBound")
            if candidate_lower is not None:
                value = cpu_millicores(str(candidate_lower))
                if value is not None and (lower is None or value > lower):
                    lower = value
            if candidate_upper is not None:
                value = cpu_millicores(str(candidate_upper))
                if value is not None and (upper is None or value > upper):
                    upper = value
        items.append(
            {
                "namespace": str(metadata.get("namespace") or ""),
                "target_kind": str(target.get("kind") or ""),
                "target_name": str(target.get("name") or ""),
                "lower_recommendation": lower,
                "upper_recommendation": upper,
                "unit": unit,
            }
        )
    return {"items": items}


def collect_karpenter(reader: ClusterReader) -> dict[str, Any]:
    """The Karpenter objects of the cluster.

    A CRD the cluster does not serve is an empty list: the rule of the
    chart leaves the absent group inert, and the same happens here. The
    payload carries only the objects - the state of the collector
    travels with the heartbeat.
    """
    groups = reader.api_groups()
    items: list[dict[str, Any]] = []
    served = _served_node_class_groups(groups)

    for group, plural, kind in KARPENTER_RESOURCES:
        api_group = groups.get(group)
        if api_group is None:
            continue
        try:
            objects = reader.list_custom(group, api_group.preferred, plural)
        except ResourceNotFoundError:
            continue
        for obj in objects:
            items.append(
                _karpenter_item(obj, kind, group, _provider_of(obj, group, served))
            )

    return {"items": items}


def _served_node_class_groups(groups: dict[str, Any]) -> tuple[str, ...]:
    """The groups of NodeClass the cluster serves, in the declared order."""
    return tuple(
        group
        for group, _, kind in KARPENTER_RESOURCES
        if kind in NODE_CLASS_KINDS and group in groups
    )


def _provider_of(
    obj: dict[str, Any],
    api_group: str,
    served: tuple[str, ...],
) -> str | None:
    """The provider that owns a Karpenter object.

    A NodeClass belongs to the cloud of its own group. A NodePool or a
    NodeClaim belongs to the cloud of the NodeClass the cluster serves:
    the provider does not come from a label. The kind of NodeClass the
    object declares breaks the tie when the cluster serves more than
    one. When the cluster serves none, the provider stays None - the
    field is optional and a guess is worse than an absence.
    """
    provider = KARPENTER_PROVIDERS.get(api_group)
    if provider is not None:
        return provider

    declared = NODE_CLASS_PROVIDERS.get(_node_class_kind(obj) or "")
    if declared is not None:
        return declared

    for group in served:
        provider = KARPENTER_PROVIDERS.get(group)
        if provider is not None:
            return provider
    return None


def _node_class_kind(obj: dict[str, Any]) -> str | None:
    """The kind of NodeClass the object references, when it declares one."""
    spec = obj.get("spec") or {}
    template = spec.get("template") or {}
    template_spec = template.get("spec") or {}
    reference: dict[str, Any] = (
        template_spec.get("nodeClassRef") or spec.get("nodeClassRef") or {}
    )
    kind = reference.get("kind")
    return str(kind) if kind else None


def _karpenter_item(
    obj: dict[str, Any],
    kind: str,
    api_group: str,
    provider: str | None,
) -> dict[str, Any]:
    """One Karpenter object, in the shape of the wire contract.

    The group and the provider travel with the object: the backend never
    guesses which cloud owns it.
    """
    found = karpenter_rules.requirements(obj)
    item: dict[str, Any] = {
        "name": _name(obj),
        "kind": kind,
        "api_group": api_group,
        "provider": provider,
        "capacity_type": karpenter_rules.capacity_type(found),
        "instance_types": karpenter_rules.instance_types(found),
        "zones": karpenter_rules.zones(found),
        "min_size": None,
        "max_size": None,
        "ready": None,
    }
    if kind in NODE_CLASS_KINDS:
        item["instance_types"] = karpenter_rules.nodeclass_instance_types(obj)
    if kind == "NodeClaim":
        item["ready"] = karpenter_rules.nodeclaim_ready(obj)
    return item


def collect_compute_classes(reader: ClusterReader) -> dict[str, Any]:
    """The ComputeClass objects of the cluster.

    The GKE publishes no field that says which ComputeClass is the default
    one, so the default stays unknown: it is never guessed.
    """
    groups = reader.api_groups()
    api_group = groups.get(COMPUTE_CLASS_GROUP)
    if api_group is None:
        return {"items": []}
    try:
        objects = reader.list_custom(
            COMPUTE_CLASS_GROUP, api_group.preferred, COMPUTE_CLASS_PLURAL
        )
    except ResourceNotFoundError:
        return {"items": []}
    items = [{"name": _name(obj), "default": None} for obj in objects]
    return {"items": items}


def collect_addons(reader: ClusterReader) -> dict[str, Any]:
    """The add-ons the agent detects in the cluster.

    The API versions are a map (`{kind: "group/version"}`) - the shape
    the add-on detector of the product writes. The keys are the kinds the
    cluster **serves** (the resource list of the group says so), never a
    list invented here: a group that is served but does not serve the kinds
    of the add-on does not prove that the add-on is there.
    """
    groups = reader.api_groups()
    items: list[dict[str, Any]] = []

    for name, group in DETECTED_ADDONS:
        api_group = groups.get(group)
        if api_group is None:
            continue
        kinds = _served_kinds(reader, group, api_group.preferred)
        present = [
            kind
            for kind in ADDON_REQUIRED_KINDS.get(name, ())
            if _serves_kind(kinds, kind)
        ]
        if not present:
            continue
        items.append(
            {
                "name": name,
                "version": api_group.preferred,
                "status": STATUS_INSTALLED,
                "api_versions": dict.fromkeys(
                    present, f"{group}/{api_group.preferred}"
                ),
            }
        )

    if _goldilocks_enabled(reader):
        items.append(
            {
                "name": "goldilocks",
                "version": None,
                "status": STATUS_INSTALLED,
                "api_versions": {},
            }
        )

    return {"items": items}


def _served_kinds(reader: ClusterReader, group: str, version: str) -> tuple[str, ...]:
    """The kinds the group serves in that version, or none when it is not served."""
    try:
        return reader.api_resource_kinds(group, version)
    except ResourceNotFoundError:
        return ()


def _serves_kind(kinds: tuple[str, ...], kind: str) -> bool:
    """Whether the cluster serves the kind."""
    target = kind.lower()
    return any(served.lower() == target for served in kinds)


def _goldilocks_enabled(reader: ClusterReader) -> bool:
    """Whether Goldilocks manages something in the cluster."""
    for namespace in reader.list_namespaces():
        labels = _metadata(namespace).get("labels") or {}
        if str(labels.get(GOLDILOCKS_NAMESPACE_LABEL, "")).strip().lower() == "true":
            return True
    for vpa in reader.list_vpa():
        if detect_source(_metadata(vpa).get("labels")) == "goldilocks":
            return True
    return False


#: The collector of each kind, in the order the agent collects them.
COLLECTORS = {
    "nodes": collect_nodes,
    "pods": collect_pods,
    "usage_nodes": collect_usage_nodes,
    "usage_pods": collect_usage_pods,
    "namespaces": collect_namespaces,
    "karpenter": collect_karpenter,
    "vpa": collect_vpa,
    "addons": collect_addons,
    "compute_classes": collect_compute_classes,
}


__all__ = [
    "ADDON_REQUIRED_KINDS",
    "COLLECTORS",
    "COMPUTE_CLASS_GROUP",
    "COMPUTE_CLASS_PLURAL",
    "DETECTED_ADDONS",
    "KARPENTER_PROVIDERS",
    "KARPENTER_RESOURCES",
    "NODE_CLASS_KINDS",
    "NODE_CLASS_PROVIDERS",
    "STATUS_INSTALLED",
    "collect_addons",
    "collect_compute_classes",
    "collect_karpenter",
    "collect_namespaces",
    "collect_nodes",
    "collect_pods",
    "collect_usage_nodes",
    "collect_usage_pods",
    "collect_vpa",
]
