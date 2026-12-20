"""The loop of the agent.

One cycle collects every kind, sends what was collected and says which
collector answered. The kinds are independent: a collector that fails is
reported as such in the heartbeat and the cycle goes on.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from typing import Any

from cloudpilot_cluster_agent import contract
from cloudpilot_cluster_agent.cluster import ClusterReader
from cloudpilot_cluster_agent.collectors import COLLECTORS
from cloudpilot_cluster_agent.config import AgentConfig
from cloudpilot_cluster_agent.health import write_health
from cloudpilot_cluster_agent.heartbeat import CollectorStatus, build_heartbeat
from cloudpilot_cluster_agent.queue import BoundedQueue
from cloudpilot_cluster_agent.sender import AgentSender, RetryableError, backoff_delay

logger = logging.getLogger(__name__)

#: The agent finished the cycle.
EXIT_OK = 0

#: The agent could not read the cluster.
EXIT_CLUSTER = 1

#: The configuration of the agent is not usable.
EXIT_CONFIG = 2

#: The wire contract is not vendored.
EXIT_CONTRACT = 3

#: The credential of the agent was refused.
EXIT_CREDENTIAL = 4

#: The payload does not belong to the cluster of the credential.
EXIT_CLUSTER_MISMATCH = 5


class Agent:
    """The agent: the collector, the queue and the sender."""

    def __init__(
        self,
        config: AgentConfig,
        reader: ClusterReader,
        sender: AgentSender,
    ) -> None:
        self._config = config
        self._reader = reader
        self._sender = sender
        self._queue = BoundedQueue(max_items=config.queue_max_items)

    def context(self) -> contract.PayloadContext:
        """The fields every envelope of this cycle carries."""
        return contract.PayloadContext(
            cluster_id=self._config.cluster_id,
            observed_at=datetime.now(UTC),
            interval_seconds=self._config.interval_seconds,
            agent_version=self._agent_version(),
            kube_system_uid=self._reader.kube_system_uid(),
        )

    @staticmethod
    def _agent_version() -> str:
        from cloudpilot_cluster_agent import __version__

        return __version__

    def collect(self) -> tuple[dict[str, dict[str, Any]], dict[str, CollectorStatus]]:
        """Collect every kind the contract declares."""
        payloads: dict[str, dict[str, Any]] = {}
        statuses: dict[str, CollectorStatus] = {}
        for kind in contract.declared_kinds():
            collector = COLLECTORS.get(kind)
            if collector is None:
                statuses[kind] = CollectorStatus(ok=False, error_code="collector_missing")
                continue
            try:
                payloads[kind] = collector(self._reader)
            except Exception as error:
                logger.warning("the collector %s failed: %s", kind, type(error).__name__)
                statuses[kind] = CollectorStatus(ok=False, error_code=type(error).__name__)
                continue
            statuses[kind] = CollectorStatus(ok=True)
        return payloads, statuses

    def run_once(self) -> int:
        """One cycle: collect, send, heartbeat."""
        context = self.context()
        payloads, statuses = self.collect()
        envelopes = {
            kind: contract.build_payload(kind, data, context)
            for kind, data in payloads.items()
        }

        if self._config.dry_run:
            print(json.dumps([envelopes[kind] for kind in sorted(envelopes)], indent=2))
            return EXIT_OK

        for kind, envelope in envelopes.items():
            self._queue.put(kind, envelope)
        for kind, envelope in self._queue.drain():
            self._deliver(kind, envelope)

        heartbeat = build_heartbeat(context, statuses)
        self._sender.send_heartbeat(heartbeat)

        write_health(
            self._config.health_file,
            {
                "observed_at": context.observed_at.isoformat(),
                "status": "ok",
                "collectors": {kind: status.ok for kind, status in statuses.items()},
                "dropped": self._queue.dropped,
            },
        )
        return EXIT_OK

    def _deliver(self, kind: str, envelope: dict[str, Any]) -> None:
        """Send one collection, retrying what the server asks to retry."""
        attempt = 0
        while True:
            try:
                self._sender.send(kind, envelope)
                return
            except RetryableError as error:
                delay = backoff_delay(attempt, error.retry_after)
                attempt += 1
                logger.warning(
                    "the delivery of %s failed, the next try is in %.1f seconds",
                    kind,
                    delay,
                )
                time.sleep(delay)

    def run_forever(self) -> int:
        """The loop of the agent."""
        while True:
            code = self.run_once()
            if code != EXIT_OK:
                return code
            time.sleep(self._config.interval_seconds)


__all__ = [
    "EXIT_CLUSTER",
    "EXIT_CLUSTER_MISMATCH",
    "EXIT_CONFIG",
    "EXIT_CONTRACT",
    "EXIT_CREDENTIAL",
    "EXIT_OK",
    "Agent",
]
