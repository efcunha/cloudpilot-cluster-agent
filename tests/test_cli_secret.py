"""The credential of the agent never reaches a log."""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pytest

from cloudpilot_cluster_agent.cli import main
from cloudpilot_cluster_agent.sender import AgentSender


def test_a_failure_never_writes_the_credential_in_the_log(caplog, tmp_path: Path) -> None:
    secret = "cpat_do_not_log_this_value"
    credential = tmp_path / "credential"
    credential.write_text(secret, encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    sender = AgentSender(
        base_url="https://cloudpilot.example",
        api_key=secret,
        client=client,
    )

    with caplog.at_level(logging.DEBUG), pytest.raises(httpx.ConnectError):
        sender.send("nodes", {"kind": "nodes", "data": {}})

    assert secret not in caplog.text


def test_the_cli_never_writes_the_credential_in_the_output(capsys, tmp_path: Path) -> None:
    secret = "cpat_do_not_print_this_value"
    credential = tmp_path / "credential"
    credential.write_text(secret, encoding="utf-8")

    main(
        [
            "--cloudpilot-url",
            "https://cloudpilot.example",
            "--credential-file",
            str(credential),
            "--cluster-id",
            "cluster-demo",
            "--once",
            "--dry-run",
        ]
    )

    captured = capsys.readouterr()
    assert secret not in captured.out
    assert secret not in captured.err
