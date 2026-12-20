"""The command line of the agent.

The credential is read from a file and never from an argument; the cluster
id is the one the CloudPilot registered and the agent never rebuilds it
from the cluster.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from cloudpilot_cluster_agent import contract
from cloudpilot_cluster_agent.agent import (
    EXIT_CLUSTER,
    EXIT_CLUSTER_MISMATCH,
    EXIT_CONFIG,
    EXIT_CONTRACT,
    EXIT_CREDENTIAL,
    Agent,
)
from cloudpilot_cluster_agent.cluster import KubernetesClusterReader
from cloudpilot_cluster_agent.config import AgentConfig, ConfigError, read_credential, validate
from cloudpilot_cluster_agent.sender import (
    AgentSender,
    ClusterMismatchError,
    CredentialRejectedError,
    PermanentError,
)

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    """The parser of the command line."""
    parser = argparse.ArgumentParser(
        prog="cloudpilot-cluster-agent",
        description="Reads a Kubernetes cluster and sends its inventory to CloudPilot.",
    )
    parser.add_argument("--cloudpilot-url", help="The base URL of the CloudPilot API.")
    parser.add_argument(
        "--credential-file",
        help="The file that carries the credential of the agent (a mounted Secret).",
    )
    parser.add_argument(
        "--cluster-id",
        help="The id of the cluster as CloudPilot registered it. The agent never rebuilds it.",
    )
    parser.add_argument("--interval", type=int, default=None, help="Seconds between two cycles.")
    parser.add_argument("--apiserver-url", help="The URL of the API server, instead of in-cluster.")
    parser.add_argument("--token-file", help="The file that carries the bearer token.")
    parser.add_argument("--ca-file", help="The CA of the API server.")
    parser.add_argument("--ca-bundle", help="The CA bundle used to verify CloudPilot.")
    parser.add_argument("--once", action="store_true", help="Run one cycle and stop.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Collect once and print the JSON of the contract, without sending anything.",
    )
    parser.add_argument("--health-file", default=None, help="The file that carries the health.")
    parser.add_argument("--log-level", default="INFO", help="The level of the log.")
    return parser


def build_config(args: argparse.Namespace) -> AgentConfig:
    """The configuration of the agent, from the command line."""
    from cloudpilot_cluster_agent.config import (
        DEFAULT_HEALTH_FILE,
        DEFAULT_INTERVAL_SECONDS,
    )

    config = AgentConfig(
        cloudpilot_url=args.cloudpilot_url or "",
        credential_file=Path(args.credential_file) if args.credential_file else Path(""),
        cluster_id=args.cluster_id or "",
        interval_seconds=args.interval if args.interval is not None else DEFAULT_INTERVAL_SECONDS,
        apiserver_url=args.apiserver_url,
        token_file=Path(args.token_file) if args.token_file else None,
        ca_file=Path(args.ca_file) if args.ca_file else None,
        ca_bundle=Path(args.ca_bundle) if args.ca_bundle else None,
        once=args.once,
        dry_run=args.dry_run,
        health_file=Path(args.health_file) if args.health_file else DEFAULT_HEALTH_FILE,
    )
    return config


def main(argv: list[str] | None = None) -> int:
    """The entry point of the agent."""
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=str(args.log_level).upper())

    try:
        config = build_config(args)
        validate(config)
    except ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return EXIT_CONFIG

    if not contract.is_vendored():
        print(
            "the wire contract is not vendored in this repository; the agent refuses to "
            "produce a payload it cannot check",
            file=sys.stderr,
        )
        return EXIT_CONTRACT

    try:
        reader = KubernetesClusterReader(
            apiserver_url=config.apiserver_url,
            token_file=config.token_file,
            ca_file=config.ca_file,
        )
    except Exception as error:
        print(f"the cluster could not be reached: {error}", file=sys.stderr)
        return EXIT_CLUSTER

    try:
        sender = AgentSender(
            base_url=config.cloudpilot_url,
            api_key=read_credential(config.credential_file),
            ca_bundle=config.ca_bundle,
            timeout=config.request_timeout,
        )
    except ConfigError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return EXIT_CONFIG

    agent = Agent(config, reader, sender)
    try:
        if config.once:
            return agent.run_once()
        return agent.run_forever()
    except contract.ContractNotVendoredError as error:
        print(str(error), file=sys.stderr)
        return EXIT_CONTRACT
    except CredentialRejectedError as error:
        print(f"the agent stops: {error}", file=sys.stderr)
        return EXIT_CREDENTIAL
    except ClusterMismatchError as error:
        print(f"the agent stops: {error}", file=sys.stderr)
        return EXIT_CLUSTER_MISMATCH
    except PermanentError as error:
        print(f"the agent stops: {error}", file=sys.stderr)
        return EXIT_CLUSTER


if __name__ == "__main__":
    raise SystemExit(main())
