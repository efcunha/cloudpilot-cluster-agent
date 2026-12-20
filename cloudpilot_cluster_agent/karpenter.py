"""The schemes of the Karpenter objects.

The rules are **copied** from the CloudPilot backend, module "karpenter"
(the reader of the Karpenter surface), so the agent does not depend on the
backend tree. Only the **pure** part was copied: how a requirement becomes
a capacity type, an instance type or a zone, and how each flavour of
NodeClass carries its instance types.

The version of a CRD is never fixed here: it is discovered from the API
server.
"""

from __future__ import annotations

from typing import Any

#: The requirement that carries the capacity type.
CAPACITY_TYPE_REQUIREMENT = "karpenter.sh/capacity-type"

#: The requirement that carries the instance types.
INSTANCE_TYPE_REQUIREMENT = "node.kubernetes.io/instance-type"

#: The requirement that carries the zones.
ZONE_REQUIREMENT = "topology.kubernetes.io/zone"

#: The canonical capacity types.
CAPACITY_SPOT = "spot"
CAPACITY_ON_DEMAND = "on_demand"


def requirements(obj: dict[str, Any]) -> list[dict[str, Any]]:
    """The requirements of a NodePool or of a NodeClaim."""
    spec = obj.get("spec") or {}
    template = spec.get("template") or {}
    template_spec = template.get("spec") or {}
    found = template_spec.get("requirements") or spec.get("requirements") or []
    return [item for item in found if isinstance(item, dict)]


def values_for(requirements_found: list[dict[str, Any]], key: str) -> list[str]:
    """The values a requirement accepts, in the order of the requirement."""
    values: list[str] = []
    for requirement in requirements_found:
        if requirement.get("key") != key:
            continue
        operator = str(requirement.get("operator") or "In")
        if operator not in {"In", "Equals"}:
            continue
        for value in requirement.get("values") or []:
            values.append(str(value))
    return values


def capacity_type(requirements_found: list[dict[str, Any]]) -> str | None:
    """The capacity type of a NodePool or of a NodeClaim."""
    for value in values_for(requirements_found, CAPACITY_TYPE_REQUIREMENT):
        normalized = value.strip().lower().replace("_", "-")
        if normalized == CAPACITY_SPOT:
            return CAPACITY_SPOT
        if normalized in {"on-demand", "on-demand-capacity"}:
            return CAPACITY_ON_DEMAND
    return None


def instance_types(requirements_found: list[dict[str, Any]]) -> list[str]:
    """The instance types a NodePool or a NodeClaim accepts."""
    return values_for(requirements_found, INSTANCE_TYPE_REQUIREMENT)


def zones(requirements_found: list[dict[str, Any]]) -> list[str]:
    """The zones a NodePool or a NodeClaim accepts."""
    return values_for(requirements_found, ZONE_REQUIREMENT)


def nodeclass_instance_types(obj: dict[str, Any]) -> list[str]:
    """The instance types of a NodeClass, whatever the flavour is.

    The AWS flavour (EC2NodeClass) and the EKS Auto Mode flavour carry a
    list of objects ({"instanceType": ...} and {"type": ...}); the Azure
    and the GCP flavours carry a list of strings.
    """
    spec = obj.get("spec") or {}
    found: list[str] = []
    for item in spec.get("instanceTypes") or []:
        if isinstance(item, str):
            found.append(item)
            continue
        if not isinstance(item, dict):
            continue
        for field in ("instanceType", "type"):
            if field in item:
                found.append(str(item[field]))
                break
    return found


def nodeclaim_ready(obj: dict[str, Any]) -> int | None:
    """Whether a NodeClaim is ready, as 1, 0 or None when unknown."""
    status = obj.get("status") or {}
    for condition in status.get("conditions") or []:
        if not isinstance(condition, dict):
            continue
        if condition.get("type") == "Ready":
            return 1 if str(condition.get("status")) == "True" else 0
    return None


__all__ = [
    "CAPACITY_ON_DEMAND",
    "CAPACITY_SPOT",
    "CAPACITY_TYPE_REQUIREMENT",
    "INSTANCE_TYPE_REQUIREMENT",
    "ZONE_REQUIREMENT",
    "capacity_type",
    "instance_types",
    "nodeclass_instance_types",
    "nodeclaim_ready",
    "requirements",
    "values_for",
    "zones",
]
