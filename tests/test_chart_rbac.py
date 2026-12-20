"""The chart of the agent: the RBAC is read-only and the image is by digest.

The test renders the chart with helm and reads the manifests: it is the
proof that the rule of each group of the matrix exists, that no rule has a
verb of writing, and that the chart never creates a Secret with a value.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

CHART = Path(__file__).resolve().parent.parent / "charts" / "cloudpilot-cluster-agent"

#: The groups the matrix of the phase asks for.
MATRIX_GROUPS = (
    "",
    "autoscaling.k8s.io",
    "metrics.k8s.io",
    "karpenter.sh",
    "karpenter.k8s.aws",
    "karpenter.azure.com",
    "karpenter.k8s.gcp",
    "eks.amazonaws.com",
    "cloud.google.com",
)

#: The verbs the chart may use.
READ_VERBS = {"get", "list", "watch"}

#: The resources the chart may never touch.
FORBIDDEN_RESOURCES = {"secrets", "nodes/proxy", "pods/exec", "pods/attach", "pods/portforward"}

BASE_VALUES = [
    "--set",
    "image.digest=sha256:1111111111111111111111111111111111111111111111111111111111111111",
    "--set",
    "cluster.id=arn:aws:eks:us-east-1:123456789012:cluster/demo",
    "--set",
    "cloudpilot.url=https://cloudpilot.example",
    "--set",
    "credential.existingSecret=cloudpilot-agent-credential",
]


def _helm() -> str:
    """The helm binary, or a skip when the machine does not have it."""
    binary = shutil.which("helm")
    if binary is None:
        pytest.skip("helm is not installed in this machine")
    return binary


def render(*extra: str) -> list[dict[str, Any]]:
    """Render the chart and return the manifests."""
    result = subprocess.run(
        [
            _helm(),
            "template",
            "cloudpilot-cluster-agent",
            str(CHART),
            "--namespace",
            "cloudpilot-system",
            *BASE_VALUES,
            *extra,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return [doc for doc in yaml.safe_load_all(result.stdout) if doc]


def _of_kind(documents: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    return [doc for doc in documents if doc.get("kind") == kind]


def test_the_chart_renders_without_a_proxy_and_without_a_ca() -> None:
    documents = render()

    assert len(_of_kind(documents, "Deployment")) == 1
    assert len(_of_kind(documents, "ServiceAccount")) == 1
    assert len(_of_kind(documents, "ClusterRole")) == 1


def test_the_chart_never_creates_a_service_an_ingress_or_a_secret() -> None:
    documents = render()

    assert _of_kind(documents, "Service") == []
    assert _of_kind(documents, "Ingress") == []
    assert _of_kind(documents, "Secret") == []


def test_the_cluster_role_has_a_rule_for_each_group_of_the_matrix() -> None:
    role = _of_kind(render(), "ClusterRole")[0]

    groups = {group for rule in role["rules"] for group in rule["apiGroups"]}

    for expected in MATRIX_GROUPS:
        assert expected in groups, expected


def test_no_rule_of_the_cluster_role_has_a_verb_of_writing() -> None:
    role = _of_kind(render(), "ClusterRole")[0]

    for rule in role["rules"]:
        assert set(rule["verbs"]) <= READ_VERBS, rule


def test_the_cluster_role_never_touches_the_forbidden_resources() -> None:
    role = _of_kind(render(), "ClusterRole")[0]

    resources = {resource for rule in role["rules"] for resource in rule["resources"]}

    for forbidden in FORBIDDEN_RESOURCES:
        assert forbidden not in resources, forbidden


def test_the_cluster_role_binding_binds_the_service_account_of_the_agent() -> None:
    documents = render()

    bindings = _of_kind(documents, "ClusterRoleBinding")
    assert len(bindings) == 1
    binding = bindings[0]
    service_account = _of_kind(documents, "ServiceAccount")[0]

    assert binding["roleRef"]["kind"] == "ClusterRole"
    assert binding["roleRef"]["name"] == _of_kind(documents, "ClusterRole")[0]["metadata"]["name"]
    assert binding["subjects"][0]["name"] == service_account["metadata"]["name"]


def test_the_deployment_runs_one_replica_without_host_network() -> None:
    deployment = _of_kind(render(), "Deployment")[0]
    pod = deployment["spec"]["template"]["spec"]

    assert deployment["spec"]["replicas"] == 1
    assert "hostNetwork" not in pod


def test_the_image_is_referenced_by_digest() -> None:
    deployment = _of_kind(render(), "Deployment")[0]
    containers = deployment["spec"]["template"]["spec"]["containers"]

    assert len(containers) == 1
    assert "@sha256:" in containers[0]["image"]


def test_the_security_context_is_locked_down() -> None:
    deployment = _of_kind(render(), "Deployment")[0]
    pod = deployment["spec"]["template"]["spec"]
    container = pod["containers"][0]

    assert pod["securityContext"]["runAsNonRoot"] is True
    assert pod["securityContext"]["seccompProfile"]["type"] == "RuntimeDefault"
    assert container["securityContext"]["allowPrivilegeEscalation"] is False
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert container["securityContext"]["capabilities"]["drop"] == ["ALL"]


def test_the_deployment_declares_the_limits_of_the_resources() -> None:
    deployment = _of_kind(render(), "Deployment")[0]
    resources = deployment["spec"]["template"]["spec"]["containers"][0]["resources"]

    assert resources["limits"]["cpu"]
    assert resources["limits"]["memory"]
    assert resources["requests"]["cpu"]
    assert resources["requests"]["memory"]


def test_the_credential_travels_as_a_mounted_file_and_never_as_an_argument() -> None:
    deployment = _of_kind(render(), "Deployment")[0]
    pod = deployment["spec"]["template"]["spec"]
    container = pod["containers"][0]
    args = " ".join(container["args"])
    volumes = {volume["name"]: volume for volume in pod["volumes"]}

    assert "--credential-file" in args
    assert "cloudpilot-agent-credential" in json.dumps(volumes)
    assert "secret" not in args.lower()


def test_the_cluster_id_and_the_interval_are_rendered() -> None:
    deployment = _of_kind(render(), "Deployment")[0]
    args = " ".join(deployment["spec"]["template"]["spec"]["containers"][0]["args"])

    assert "--cluster-id" in args
    assert "arn:aws:eks:us-east-1:123456789012:cluster/demo" in args
    assert "--interval" in args
    assert "120" in args


def test_the_proxy_and_the_ca_are_rendered_when_they_are_asked_for() -> None:
    documents = render(
        "--set",
        "proxy.enabled=true",
        "--set",
        "proxy.httpsProxy=http://proxy.internal:3128",
        "--set",
        "proxy.noProxy=10.0.0.0/8",
        "--set",
        "tls.caSecret=cloudpilot-ca",
    )
    deployment = _of_kind(documents, "Deployment")[0]
    pod = deployment["spec"]["template"]["spec"]
    container = pod["containers"][0]
    env = {item["name"]: item.get("value") for item in container.get("env") or []}
    args = " ".join(container["args"])
    volumes = {volume["name"]: volume for volume in pod["volumes"]}

    assert env["HTTPS_PROXY"] == "http://proxy.internal:3128"
    assert env["NO_PROXY"] == "10.0.0.0/8"
    assert "--ca-bundle" in args
    assert volumes["ca"]["secret"]["secretName"] == "cloudpilot-ca"


def test_the_network_policy_is_optional_and_allows_https_and_dns() -> None:
    assert _of_kind(render(), "NetworkPolicy") == []

    documents = render("--set", "networkPolicy.enabled=true")
    policies = _of_kind(documents, "NetworkPolicy")
    assert len(policies) == 1
    ports = {
        port.get("port")
        for rule in policies[0]["spec"]["egress"]
        for port in rule.get("ports") or []
    }

    assert 443 in ports
    assert 53 in ports
