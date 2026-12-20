"""The wire contract of the agent.

The contract is a **vendored file**: ``cloudpilot_cluster_agent/wire.py``
is a byte-for-byte copy of the contract of the CloudPilot backend, and
``CONTRACT.sha256`` is the hash of that copy. The agent never imports
the backend and no CI reaches the other repository.

While the contract is not vendored, the agent refuses to run: a payload
that was not checked against the contract is a payload the API will
reject.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from datetime import datetime
from types import ModuleType
from typing import Any, cast


class ContractNotVendoredError(Exception):
    """The wire contract is not vendored in this repository."""


@dataclass(frozen=True)
class PayloadContext:
    """The fields every envelope carries."""

    cluster_id: str
    observed_at: datetime
    interval_seconds: int
    agent_version: str
    kube_system_uid: str


def wire() -> ModuleType:
    """The vendored contract."""
    try:
        module = importlib.import_module("cloudpilot_cluster_agent.wire")
    except ImportError as error:
        raise ContractNotVendoredError(
            "the wire contract is not vendored in this repository "
            "(cloudpilot_cluster_agent/wire.py)"
        ) from error
    return module


def is_vendored() -> bool:
    """Whether the wire contract is vendored in this repository."""
    try:
        wire()
    except ContractNotVendoredError:
        return False
    return True


def declared_kinds() -> tuple[str, ...]:
    """The kinds the contract declares."""
    return tuple(wire().AGENT_KINDS)


def build_payload(
    kind: str,
    data: dict[str, Any],
    context: PayloadContext,
) -> dict[str, Any]:
    """The envelope of one collection, checked against the contract."""
    module = wire()
    model = module.PAYLOAD_MODELS.get(kind)
    if model is None:
        raise ContractNotVendoredError(f"the contract does not declare the kind {kind}")
    envelope = {
        "kind": kind,
        "schema_version": module.SCHEMA_VERSION,
        "cluster_id": context.cluster_id,
        "observed_at": context.observed_at,
        "interval_seconds": context.interval_seconds,
        "agent_version": context.agent_version,
        "kube_system_uid": context.kube_system_uid,
        "data": data,
    }
    return cast(dict[str, Any], model.model_validate(envelope).model_dump(mode="json"))


__all__ = [
    "ContractNotVendoredError",
    "PayloadContext",
    "build_payload",
    "declared_kinds",
    "is_vendored",
    "wire",
]
