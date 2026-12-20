"""The heartbeat of the agent.

One heartbeat per cycle: it proves the agent is alive and says which
collector answered. The collectors are **independent**: the failure of
one is a ``ok=false`` of that kind, never the crash of the agent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

from cloudpilot_cluster_agent import contract


@dataclass(frozen=True)
class CollectorStatus:
    """The outcome of one collector of the cycle."""

    ok: bool
    error_code: str | None = None


def build_heartbeat(
    context: contract.PayloadContext,
    collectors: dict[str, CollectorStatus],
) -> dict[str, Any]:
    """The heartbeat, checked against the contract."""
    module = contract.wire()
    envelope = {
        "schema_version": module.SCHEMA_VERSION,
        "cluster_id": context.cluster_id,
        "observed_at": context.observed_at,
        "interval_seconds": context.interval_seconds,
        "agent_version": context.agent_version,
        "kube_system_uid": context.kube_system_uid,
        "collectors": {
            kind: {"ok": status.ok, "error_code": status.error_code}
            for kind, status in collectors.items()
        },
    }
    return cast(
        dict[str, Any], module.AgentHeartbeat.model_validate(envelope).model_dump(mode="json")
    )


__all__ = ["CollectorStatus", "build_heartbeat"]
