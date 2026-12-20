"""The configuration of the agent."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from cloudpilot_cluster_agent.config import AgentConfig, ConfigError, read_credential, validate


@pytest.fixture
def credential_file(tmp_path: Path) -> Path:
    """A mounted credential file."""
    path = tmp_path / "credential"
    path.write_text("cpat_secret_value\n", encoding="utf-8")
    return path


def _config(credential_file: Path) -> AgentConfig:
    return AgentConfig(
        cloudpilot_url="https://cloudpilot.example",
        credential_file=credential_file,
        cluster_id="arn:aws:eks:us-east-1:1234:cluster/demo",
    )


def test_the_default_interval_is_the_documented_one(credential_file: Path) -> None:
    assert _config(credential_file).interval_seconds == 120


def test_the_interval_is_bounded(credential_file: Path) -> None:
    config = _config(credential_file)

    with pytest.raises(ConfigError):
        validate(replace(config, interval_seconds=59))
    with pytest.raises(ConfigError):
        validate(replace(config, interval_seconds=301))


def test_the_cluster_id_is_required(credential_file: Path) -> None:
    with pytest.raises(ConfigError):
        validate(replace(_config(credential_file), cluster_id=""))


def test_the_credential_must_come_from_a_file_that_exists(tmp_path: Path) -> None:
    config = replace(
        _config(tmp_path / "missing"),
        credential_file=tmp_path / "missing",
    )

    with pytest.raises(ConfigError):
        validate(config)


def test_the_url_must_be_https(credential_file: Path) -> None:
    with pytest.raises(ConfigError):
        validate(replace(_config(credential_file), cloudpilot_url="http://cloudpilot.example"))


def test_the_explicit_api_server_needs_a_token_and_a_ca(credential_file: Path) -> None:
    config = replace(_config(credential_file), apiserver_url="https://kube.example")

    with pytest.raises(ConfigError):
        validate(config)

    with pytest.raises(ConfigError):
        validate(replace(config, token_file=credential_file))

    with pytest.raises(ConfigError):
        validate(replace(config, token_file=credential_file))

    # The complete trio is the documented way to reach an explicit API server.
    validate(replace(config, token_file=credential_file, ca_file=credential_file))


def test_the_credential_is_read_from_the_file(credential_file: Path) -> None:
    assert read_credential(credential_file) == "cpat_secret_value"


def test_an_empty_credential_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "empty"
    path.write_text("  \n", encoding="utf-8")

    with pytest.raises(ConfigError):
        read_credential(path)
