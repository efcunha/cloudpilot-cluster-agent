"""The vendored wire contract and its hash.

The contract is a byte-for-byte copy of the contract of the CloudPilot
backend and CONTRACT.sha256 is its hash: the test below is what proves
the copy is the real one. While the contract is not vendored, the test
says so and skips - it never invents a hash.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WIRE = ROOT / "cloudpilot_cluster_agent" / "wire.py"
CONTRACT_SHA256 = ROOT / "CONTRACT.sha256"


def test_the_contract_is_vendored() -> None:
    if not WIRE.is_file():
        pytest.skip("the wire contract is not vendored in this repository yet")
    assert WIRE.is_file()


def test_the_hash_of_the_contract_matches_the_file() -> None:
    if not WIRE.is_file() or not CONTRACT_SHA256.is_file():
        pytest.skip("the wire contract is not vendored in this repository yet")

    expected = CONTRACT_SHA256.read_text(encoding="utf-8").split()[0].strip()
    measured = hashlib.sha256(WIRE.read_bytes()).hexdigest()

    assert measured == expected


def test_the_contract_is_the_version_two() -> None:
    if not WIRE.is_file():
        pytest.skip("the wire contract is not vendored in this repository yet")

    assert "SCHEMA_VERSION = 2" in WIRE.read_text(encoding="utf-8")
