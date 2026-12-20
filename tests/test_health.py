"""The health file of the agent: the probe of the chart."""

from __future__ import annotations

import json
from pathlib import Path

from cloudpilot_cluster_agent.health import write_health


def test_the_health_file_carries_the_last_cycle(tmp_path: Path) -> None:
    path = tmp_path / "health"

    write_health(path, {"observed_at": "2026-02-01T10:00:00Z", "status": "ok"})

    assert json.loads(path.read_text(encoding="utf-8"))["status"] == "ok"
    assert path.exists()
