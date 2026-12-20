"""Parsing of the Kubernetes quantities."""

from __future__ import annotations

from cloudpilot_cluster_agent.quantities import cpu_millicores, memory_bytes


def test_a_cpu_quantity_is_read_in_millicores() -> None:
    assert cpu_millicores("3900m") == 3900.0
    assert cpu_millicores("250m") == 250.0
    assert cpu_millicores("2") == 2000.0
    assert cpu_millicores("0.5") == 500.0
    assert cpu_millicores("1200000000n") == 1200.0


def test_a_memory_quantity_is_read_in_bytes() -> None:
    assert memory_bytes("1048576Ki") == 1073741824
    assert memory_bytes("1Gi") == 1073741824
    assert memory_bytes("1M") == 1000000
    assert memory_bytes("512") == 512


def test_an_absent_or_broken_quantity_is_none() -> None:
    assert cpu_millicores(None) is None
    assert cpu_millicores("") is None
    assert cpu_millicores("not-a-quantity") is None
    assert memory_bytes(None) is None
    assert memory_bytes("not-a-quantity") is None
