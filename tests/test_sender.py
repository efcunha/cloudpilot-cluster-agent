"""The sender: the only outbound connection of the agent."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import httpx
import pytest

from cloudpilot_cluster_agent.sender import (
    AgentSender,
    ClusterMismatchError,
    CredentialRejectedError,
    RetryableError,
    backoff_delay,
)


def _sender(handler, api_key: str = "cpat_secret") -> AgentSender:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return AgentSender(base_url="https://cloudpilot.example", api_key=api_key, client=client)


def test_the_body_is_gzipped_and_the_credential_travels_in_the_header() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["headers"] = request.headers
        seen["body"] = request.content
        seen["url"] = str(request.url)
        return httpx.Response(202)

    result = _sender(handler).send("nodes", {"kind": "nodes", "data": {}})

    assert result.ok is True
    headers = seen["headers"]
    assert headers["x-api-key"] == "cpat_secret"
    assert headers["content-encoding"] == "gzip"
    assert seen["url"] == "https://cloudpilot.example/api/v1/k8s/agent/ingest"
    assert json.loads(gzip.decompress(seen["body"]))["kind"] == "nodes"


def test_the_tls_is_never_disabled() -> None:
    sender = AgentSender(base_url="https://cloudpilot.example", api_key="cpat_secret")

    assert sender.verify is not False
    assert sender.verify is True


def test_the_source_of_the_agent_never_disables_the_tls() -> None:
    package = Path(__file__).resolve().parent.parent / "cloudpilot_cluster_agent"

    for source in package.glob("*.py"):
        assert "verify=False" not in source.read_text(encoding="utf-8"), source.name


def test_a_credential_rejected_stops_the_agent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={"status": "error", "data": {"code": "agent_credential_invalid"}},
        )

    with pytest.raises(CredentialRejectedError):
        _sender(handler).send("nodes", {"kind": "nodes", "data": {}})


def test_a_cluster_mismatch_stops_the_agent() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"status": "error", "data": {"code": "agent_cluster_mismatch"}},
        )

    with pytest.raises(ClusterMismatchError):
        _sender(handler).send("nodes", {"kind": "nodes", "data": {}})


def test_a_server_error_is_retryable_and_carries_the_retry_after() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, headers={"Retry-After": "30"})

    with pytest.raises(RetryableError) as error:
        _sender(handler).send("nodes", {"kind": "nodes", "data": {}})

    assert error.value.retry_after == 30.0


def test_a_malformed_body_is_not_retried() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={"status": "error", "data": {"code": "agent_schema_invalid"}},
        )

    with pytest.raises(Exception) as error:
        _sender(handler).send("nodes", {"kind": "nodes", "data": {}})

    assert not isinstance(error.value, RetryableError)


def test_the_backoff_grows_and_is_capped() -> None:
    assert 1.0 <= backoff_delay(0) <= 1.5
    assert 2.0 <= backoff_delay(1) <= 3.0
    assert 32.0 <= backoff_delay(5) <= 48.0
    assert 60.0 <= backoff_delay(10) <= 90.0


def test_the_retry_after_wins_over_the_backoff() -> None:
    assert 30.0 <= backoff_delay(0, retry_after=30.0) <= 45.0
