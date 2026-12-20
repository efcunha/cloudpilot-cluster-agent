"""The configuration of the agent.

The credential of the agent always comes from a **file** (a Secret mounted
in the pod): it is never an argument, never an environment variable and
never a log line.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

#: The default interval between two collections.
DEFAULT_INTERVAL_SECONDS = 120

#: The smallest interval the agent accepts.
MIN_INTERVAL_SECONDS = 60

#: The biggest interval the agent accepts.
MAX_INTERVAL_SECONDS = 300

#: Where the health file is written by default.
DEFAULT_HEALTH_FILE = Path("/tmp/cloudpilot-agent/health")  # noqa: S108 - the health file, never a socket

#: The timeout of one outbound request.
DEFAULT_TIMEOUT_SECONDS = 30.0

#: The biggest body the agent sends in one request.
MAX_BATCH_BYTES = 1_500_000

#: How many payloads the queue keeps, per kind.
QUEUE_MAX_ITEMS = 100

#: The hosts a plain HTTP URL is accepted for (the local homologation).
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


class ConfigError(Exception):
    """The configuration of the agent is not usable."""


@dataclass(frozen=True)
class AgentConfig:
    """Everything the agent needs to run."""

    cloudpilot_url: str
    credential_file: Path
    cluster_id: str
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS
    apiserver_url: str | None = None
    token_file: Path | None = None
    ca_file: Path | None = None
    ca_bundle: Path | None = None
    once: bool = False
    dry_run: bool = False
    health_file: Path = DEFAULT_HEALTH_FILE
    request_timeout: float = DEFAULT_TIMEOUT_SECONDS
    max_batch_bytes: int = MAX_BATCH_BYTES
    queue_max_items: int = QUEUE_MAX_ITEMS


def read_credential(path: Path) -> str:
    """The credential of the agent, read from its file.

    The value is returned and never logged.
    """
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise ConfigError(f"the credential file could not be read: {path}") from error
    if not value:
        raise ConfigError("the credential file is empty")
    return value


def _is_loopback(url: str) -> bool:
    """Whether the URL points at the local machine."""
    without_scheme = url.split("://", 1)[-1]
    host = without_scheme.split("/", 1)[0].split(":", 1)[0]
    return host in LOOPBACK_HOSTS


def validate(config: AgentConfig) -> None:
    """Check the configuration of the agent.

    Raises ``ConfigError`` with the reason of the refusal.
    """
    if not config.cloudpilot_url:
        raise ConfigError("--cloudpilot-url is required")
    if not config.cloudpilot_url.startswith("https://") and not _is_loopback(config.cloudpilot_url):
        raise ConfigError("--cloudpilot-url must be an https URL")
    if not config.cluster_id:
        raise ConfigError("--cluster-id is required")
    if not MIN_INTERVAL_SECONDS <= config.interval_seconds <= MAX_INTERVAL_SECONDS:
        raise ConfigError(
            f"--interval must be between {MIN_INTERVAL_SECONDS} and {MAX_INTERVAL_SECONDS} seconds"
        )
    if not config.credential_file.is_file():
        raise ConfigError(f"the credential file does not exist: {config.credential_file}")
    if config.apiserver_url:
        if not config.token_file:
            raise ConfigError("--token-file is required with --apiserver-url")
        if not config.ca_file:
            raise ConfigError("--ca-file is required with --apiserver-url")
    if config.ca_bundle is not None and not config.ca_bundle.is_file():
        raise ConfigError(f"the CA bundle does not exist: {config.ca_bundle}")


__all__ = [
    "DEFAULT_HEALTH_FILE",
    "DEFAULT_INTERVAL_SECONDS",
    "DEFAULT_TIMEOUT_SECONDS",
    "LOOPBACK_HOSTS",
    "MAX_BATCH_BYTES",
    "MAX_INTERVAL_SECONDS",
    "MIN_INTERVAL_SECONDS",
    "QUEUE_MAX_ITEMS",
    "AgentConfig",
    "ConfigError",
    "read_credential",
    "validate",
]
