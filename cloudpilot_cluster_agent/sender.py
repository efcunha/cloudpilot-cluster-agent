"""The sender: the only outbound connection of the agent.

The agent never listens and never accepts an inbound connection: it
**pushes** the inventory to CloudPilot over HTTPS, with the credential of
the cluster in the X-API-Key header.

The rules:

* the TLS is always verified (the CA bundle is optional, the
  verification is never disabled);
* the body is gzipped and never bigger than the batch limit;
* a backoff with jitter, which respects the Retry-After of the server;
* a 401 and a 403 of cluster mismatch **stop** the agent: retrying them
  would be a storm against a credential that will not work.
"""

from __future__ import annotations

import gzip
import json
import logging
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

#: The route that receives one collection.
INGEST_PATH = "/api/v1/k8s/agent/ingest"

#: The route that receives the heartbeat.
HEARTBEAT_PATH = "/api/v1/k8s/agent/heartbeat"

#: The header that carries the credential of the agent.
API_KEY_HEADER = "X-API-Key"

#: The code the server answers when the payload is of another cluster.
CLUSTER_MISMATCH_CODE = "agent_cluster_mismatch"

#: The biggest delay the backoff reaches.
MAX_BACKOFF_SECONDS = 60.0

#: The ratio of the delay that the jitter adds.
JITTER_RATIO = 0.5

logger = logging.getLogger(__name__)


class CredentialRejectedError(Exception):
    """The credential of the agent was refused: the agent must stop."""


class ClusterMismatchError(Exception):
    """The payload does not belong to the cluster of the credential."""


class RetryableError(Exception):
    """The server asked the agent to try again."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class PermanentError(Exception):
    """The server refused the payload and the agent must not try again."""


@dataclass(frozen=True)
class SendResult:
    """The outcome of one delivery."""

    ok: bool
    status_code: int


def backoff_delay(
    attempt: int,
    retry_after: float | None = None,
    *,
    cap: float = MAX_BACKOFF_SECONDS,
    jitter: float = JITTER_RATIO,
) -> float:
    """The delay before the next try.

    The delay grows exponentially and is capped; the jitter spreads the
    tries of the agents that failed at the same moment. A Retry-After of
    the server wins over the exponential part.
    """
    base = retry_after if retry_after is not None else min(cap, float(2**attempt))
    # The jitter spreads the retries of the agents that failed at the same moment;
    # it is not a cryptographic decision.
    return base + random.uniform(0.0, base * jitter)  # noqa: S311


def _error_code(response: httpx.Response) -> str | None:
    """The machine-readable code of an error body, when there is one."""
    try:
        body = response.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    data = body.get("data")
    if not isinstance(data, dict):
        return None
    code = data.get("code")
    return str(code) if code is not None else None


def _retry_after(response: httpx.Response) -> float | None:
    """The Retry-After of the server, in seconds."""
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


class AgentSender:
    """The sender of the agent."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        ca_bundle: Path | None = None,
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        #: How the TLS is verified: True (the trust store of the system) or
        #: the path of a CA bundle. It is never False.
        self.verify: bool | str = str(ca_bundle) if ca_bundle is not None else True
        self.client = client or httpx.Client(
            verify=self.verify,
            timeout=timeout,
            trust_env=True,
        )

    def send(self, kind: str, payload: dict[str, Any]) -> SendResult:
        """Send one collection to CloudPilot."""
        return self._post(INGEST_PATH, kind, payload)

    def send_heartbeat(self, payload: dict[str, Any]) -> SendResult:
        """Send the heartbeat of the agent to CloudPilot."""
        return self._post(HEARTBEAT_PATH, "heartbeat", payload)

    def _post(self, path: str, kind: str, payload: dict[str, Any]) -> SendResult:
        body = gzip.compress(
            json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8")
        )
        headers = {
            API_KEY_HEADER: self._api_key,
            "Content-Type": "application/json",
            "Content-Encoding": "gzip",
        }
        url = f"{self._base_url}{path}"
        logger.info("sending the collection %s", kind)
        response = self.client.post(url, content=body, headers=headers)
        return self._handle(response, kind)

    def _handle(self, response: httpx.Response, kind: str) -> SendResult:
        status_code = response.status_code
        if 200 <= status_code < 300:
            return SendResult(ok=True, status_code=status_code)

        if status_code == 401:
            raise CredentialRejectedError("the credential of the agent was refused")

        code = _error_code(response)
        if status_code == 403 and code == CLUSTER_MISMATCH_CODE:
            raise ClusterMismatchError(
                "the payload does not belong to the cluster of the credential"
            )

        if status_code in {408, 425, 429} or status_code >= 500:
            raise RetryableError(
                f"the server answered {status_code} for the collection {kind}",
                retry_after=_retry_after(response),
            )

        raise PermanentError(f"the server answered {status_code} for the collection {kind}: {code}")


__all__ = [
    "API_KEY_HEADER",
    "CLUSTER_MISMATCH_CODE",
    "HEARTBEAT_PATH",
    "INGEST_PATH",
    "JITTER_RATIO",
    "MAX_BACKOFF_SECONDS",
    "AgentSender",
    "ClusterMismatchError",
    "CredentialRejectedError",
    "PermanentError",
    "RetryableError",
    "SendResult",
    "backoff_delay",
]
